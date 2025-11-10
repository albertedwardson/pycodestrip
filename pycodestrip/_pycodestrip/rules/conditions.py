"""Simplify statically known if statements without moving source lines."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider, ScopeProvider
from libcst.metadata.scope_provider import GlobalScope

from pycodestrip._compat import override

from ..analysis.metadata import position_of
from ..source_edits import comments_by_line, split_lines, unsafe_lines


class _Bindings(cst.CSTVisitor):
    """Detect syntax whose removal can change Python's compile-time scope."""

    def __init__(self, module_scope: bool) -> None:
        self.module_scope = module_scope
        self.found = False

    @override
    def on_visit(self, node: cst.CSTNode) -> bool:
        """Stop at constructs whose removal could affect the enclosing scope."""
        if isinstance(node, (cst.Global, cst.Nonlocal, cst.Yield)):
            self.found = True
            return False
        if self.module_scope:
            # A nested definition creates its own scope and never executes here.
            return not isinstance(node, (cst.FunctionDef, cst.ClassDef, cst.Lambda))
        if isinstance(
            node,
            (
                cst.Assign,
                cst.AnnAssign,
                cst.AugAssign,
                cst.NamedExpr,
                cst.Del,
                cst.Import,
                cst.ImportFrom,
                cst.FunctionDef,
                cst.ClassDef,
                cst.For,
                cst.With,
                cst.ExceptHandler,
                cst.ExceptStarHandler,
                cst.Match,
                cst.TypeAlias,
            ),
        ):
            self.found = True
            return False
        return True


def _has_bindings(node: cst.CSTNode, module_scope: bool) -> bool:
    """Detect scope-sensitive constructs in a branch that may be removed."""
    visitor = _Bindings(module_scope)
    node.visit(visitor)
    return visitor.found


def _split(line: str) -> tuple[str, str]:
    """Separate a source line from its original newline, if any."""
    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith(("\r", "\n")):
        return line[:-1], line[-1:]
    return line, ""


@dataclass
class _BranchPlan:
    """The original chain and the branches that survive simplification."""

    first: int
    last: int
    base: str
    branches: list[cst.If]
    parts: list[cst.If | cst.Else]
    dead: list[cst.If | cst.Else]
    unknown: list[cst.If]
    selected: cst.If | cst.Else | None

    @property
    def changes(self) -> bool:
        return (
            bool(self.dead)
            or (not self.unknown and self.selected is not None)
            or (bool(self.unknown) and isinstance(self.selected, cst.If))
        )


class _Ifs(cst.CSTVisitor):
    """Collect line-preserving edits for safe, statically known branches."""

    METADATA_DEPENDENCIES = (PositionProvider, ScopeProvider)

    def __init__(
        self,
        module: cst.Module,
        lines: list[str],
        unsafe: set[int],
        evaluate: Callable[[cst.BaseExpression, cst.Module], bool | None],
    ) -> None:
        self.evaluate = evaluate
        self.module = module
        self.lines = lines
        source = "".join(lines)
        self.comments = comments_by_line(source) if "#" in source else {}
        self.unsafe = unsafe
        self.replacements: list[tuple[int, int, list[str]]] = []

    def _original_without_retained_comment(self, number: int, body: str) -> str:
        original, _ = _split(self.lines[number - 1])
        comment = self.comments.get(number)
        if comment is not None and body.endswith(comment.string):
            return original[: comment.start[1]].rstrip(" \t")
        return original

    def _plan(self, node: cst.If) -> _BranchPlan | None:
        position = position_of(self, node)
        first, last = position.start.line, position.end.line
        base = self.lines[first - 1][: position.start.column]
        if base.strip() or any(line in self.unsafe for line in range(first, last + 1)):
            return None

        branches: list[cst.If] = []
        current = node
        while True:
            branches.append(current)
            test_position = position_of(self, current.test)
            if test_position.end.line != position_of(self, current).start.line:
                return None
            if not isinstance(current.orelse, cst.If):
                break
            current = current.orelse
        otherwise = current.orelse if isinstance(current.orelse, cst.Else) else None
        parts: list[cst.If | cst.Else] = list(branches)
        if otherwise is not None:
            parts.append(otherwise)
        dead, unknown, selected = self._classify(branches, otherwise)
        return _BranchPlan(first, last, base, branches, parts, dead, unknown, selected)

    def _classify(
        self, branches: list[cst.If], otherwise: cst.Else | None
    ) -> tuple[list[cst.If | cst.Else], list[cst.If], cst.If | cst.Else | None]:
        dead: list[cst.If | cst.Else] = []
        unknown: list[cst.If] = []
        selected: cst.If | cst.Else | None = None
        for branch in branches:
            if selected is not None:
                dead.append(branch)
                continue
            truth = self.evaluate(branch.test, self.module)
            if truth is False:
                dead.append(branch)
            elif truth is True:
                selected = branch
            else:
                unknown.append(branch)
        if otherwise is not None:
            if selected is not None:
                dead.append(otherwise)
            else:
                selected = otherwise
        return dead, unknown, selected

    def _safe_to_remove(self, node: cst.If, plan: _BranchPlan) -> bool:
        module_scope = isinstance(self.get_metadata(ScopeProvider, node), GlobalScope)
        for part in plan.dead:
            if _has_bindings(part.body, module_scope):
                return False
            if isinstance(part, cst.If) and _has_bindings(part.test, module_scope):
                return False
        return True

    def _comment_dead(self, plan: _BranchPlan, output: list[str]) -> None:
        starts = [position_of(self, part).start.line for part in plan.parts]
        for index, part in enumerate(plan.parts):
            if part not in plan.dead:
                continue
            start = starts[index]
            end = starts[index + 1] - 1 if index + 1 < len(starts) else plan.last
            for number in range(start, end + 1):
                text, ending = _split(self.lines[number - 1])
                prefix = "pass  " if number == plan.first else ""
                output[number - plan.first] = (
                    f"{plan.base}{prefix}# pycodestrip: {text}{ending}"
                )

    def _rewrite_dynamic(self, plan: _BranchPlan, output: list[str]) -> bool:
        survivor = plan.unknown[0]
        if survivor is not plan.branches[0]:
            number = position_of(self, survivor).start.line
            text, ending = _split(self.lines[number - 1])
            column = position_of(self, survivor).start.column
            if text[column : column + 4] != "elif":
                return False
            rewritten = text[:column] + "if" + text[column + 4 :]
            original = self._original_without_retained_comment(number, rewritten)
            output[number - plan.first] = (
                f"{rewritten}  # pycodestrip: {original}{ending}"
            )
        if isinstance(plan.selected, cst.If):
            number = position_of(self, plan.selected).start.line
            test_end = position_of(self, plan.selected.test).end.column
            text, ending = _split(self.lines[number - 1])
            colon = text.find(":", test_end)
            if colon < 0:
                return False
            remainder = text[colon + 1 :]
            rewritten = f"{plan.base}else:{remainder}"
            original = self._original_without_retained_comment(number, rewritten)
            output[number - plan.first] = (
                f"{rewritten}  # pycodestrip: {original}{ending}"
            )
        return True

    def _unwrap_block(
        self, plan: _BranchPlan, output: list[str], live: cst.IndentedBlock, header: int
    ) -> bool:
        position = position_of(self, live)
        text, ending = _split(self.lines[header - 1])
        prefix = "pass  " if header == plan.first else ""
        output[header - plan.first] = (
            f"{plan.base}{prefix}# pycodestrip: {text}{ending}"
        )
        body_line = self.lines[position.start.line - 1]
        indentation = body_line[: position.start.column]
        if not indentation.startswith(plan.base) or indentation == plan.base:
            return False
        for number in range(header + 1, position.end.line + 1):
            text, ending = _split(self.lines[number - 1])
            if text.strip() and not text.startswith(indentation):
                if text.lstrip().startswith("#"):
                    continue
                return False
            unindented = (
                plan.base + text[len(indentation) :]
                if text.startswith(indentation)
                else text
            )
            original = self._original_without_retained_comment(number, unindented)
            output[number - plan.first] = (
                f"{unindented}  # pycodestrip: {original}{ending}"
            )
        return True

    def _unwrap(self, plan: _BranchPlan, output: list[str]) -> bool:
        selected = plan.selected
        if selected is None:
            return True
        live = selected.body
        position = position_of(self, live)
        if isinstance(live, cst.SimpleStatementSuite):
            if position.start.line != position.end.line:
                return False
            number = position.start.line
            text, ending = _split(self.lines[number - 1])
            body = text[position.start.column : position.end.column]
            output[number - plan.first] = (
                f"{plan.base}{body}  # pycodestrip: {text}{ending}"
            )
            return True
        if isinstance(live, cst.IndentedBlock):
            header = position_of(self, selected).start.line
            return self._unwrap_block(plan, output, live, header)
        return False

    @override
    def visit_If(self, node: cst.If) -> bool:
        """Plan one if/elif chain as a unit, retaining original lines in comments."""
        plan = self._plan(node)
        if plan is None:
            return False
        if not plan.changes:
            # An elif cannot be visited independently as a standalone statement.
            return not isinstance(node.orelse, cst.If)
        if not self._safe_to_remove(node, plan):
            return False
        output = self.lines[plan.first - 1 : plan.last]
        self._comment_dead(plan, output)
        if plan.unknown:
            valid = self._rewrite_dynamic(plan, output)
        else:
            valid = self._unwrap(plan, output)
        if valid:
            self.replacements.append((plan.first, plan.last, output))
        return False


def simplify_conditions(
    source: str,
    evaluate: Callable[[cst.BaseExpression, cst.Module], bool | None],
) -> str:
    """Simplify safe literal branches repeatedly while preserving line numbers."""
    # Repeat to handle nested literal if statements after their parent is unwrapped.
    while True:
        module = cst.parse_module(source)
        lines = split_lines(source)
        transformer = _Ifs(module, lines, unsafe_lines(source), evaluate)
        MetadataWrapper(module).visit(transformer)
        if not transformer.replacements:
            return source
        for first, last, replacement in reversed(transformer.replacements):
            lines[first - 1 : last] = replacement
        source = "".join(lines)
