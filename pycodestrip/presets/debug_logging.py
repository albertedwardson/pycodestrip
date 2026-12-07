"""Public rules and preset for recognized debug logging."""

from __future__ import annotations

import libcst as cst
from libcst.metadata import (
    ParentNodeProvider,
    QualifiedName,
    QualifiedNameProvider,
    QualifiedNameSource,
    ScopeProvider,
)
from libcst.metadata.scope_provider import Assignment

from pycodestrip._compat import override

from .._pycodestrip.analysis.metadata import position_of
from .._pycodestrip.analysis.names import _dotted_name
from ..rules import ConditionRule, FunctionCallRule, Rule


class _ScopeEffect(cst.CSTVisitor):
    def __init__(self) -> None:
        super().__init__()
        self.found = False

    @override
    def on_visit(self, node: cst.CSTNode) -> bool:
        if isinstance(node, (cst.NamedExpr, cst.Yield)):
            self.found = True
            return False
        return True


class _LoggerRecognition(Rule):
    """Shared logging name and level recognition."""

    logger_names: tuple[str, ...]

    def _is_import(self, node: cst.CSTNode, name: str) -> bool:
        """Check that a node resolves uniquely to the specified imported name."""
        names = self.get_metadata(QualifiedNameProvider, node, set())
        return names == {QualifiedName(name, QualifiedNameSource.IMPORT)}

    def _is_logger(self, node: cst.BaseExpression) -> bool:
        """Recognize configured loggers or unambiguous getLogger results."""
        if _dotted_name(node) in self.logger_names:
            return True
        if isinstance(node, cst.Call):
            return self._is_import(node.func, "logging.getLogger")
        if not isinstance(node, cst.Name):
            return False
        return self._is_bound_logger(node)

    def _is_bound_logger(self, node: cst.Name) -> bool:
        """Check the unique earlier binding of a logger name."""
        scope = self.get_metadata(ScopeProvider, node, None)
        if scope is None:
            return False
        assignments = scope[node.value]
        if len(assignments) != 1:
            return False
        binding = next(iter(assignments))
        if not isinstance(binding, Assignment):
            return False
        target = binding.node
        target_parent = self.get_metadata(ParentNodeProvider, target, None)
        if not isinstance(target_parent, cst.AssignTarget):
            return False
        assignment = self.get_metadata(ParentNodeProvider, target_parent, None)
        if (
            not isinstance(assignment, cst.Assign)
            or len(assignment.targets) != 1
            or not isinstance(assignment.value, cst.Call)
        ):
            return False
        statement = self.get_metadata(ParentNodeProvider, assignment, None)
        if (
            not isinstance(statement, cst.SimpleStatementLine)
            or len(statement.body) != 1
        ):
            return False
        container = self.get_metadata(ParentNodeProvider, statement, None)
        if isinstance(container, cst.IndentedBlock):
            owner = self.get_metadata(ParentNodeProvider, container, None)
            if not isinstance(owner, cst.FunctionDef) or owner.body is not container:
                return False
        elif not isinstance(container, cst.Module):
            return False
        assigned = position_of(self, assignment).end
        used = position_of(self, node).start
        if (assigned.line, assigned.column) >= (used.line, used.column):
            return False
        return self._is_import(assignment.value.func, "logging.getLogger")

    def _is_debug_level(self, call: cst.Call) -> bool:
        """Identify an unambiguous positional or keyword DEBUG level."""
        if not call.args:
            return False
        first = call.args[0]
        if first.keyword is None:
            if first.star or any(
                arg.star == "**"
                or (arg.keyword is not None and arg.keyword.value == "level")
                for arg in call.args[1:]
            ):
                return False
            level = first.value
        else:
            if any(arg.star for arg in call.args):
                return False
            levels = [
                arg.value
                for arg in call.args
                if arg.keyword is not None and arg.keyword.value == "level"
            ]
            if len(levels) != 1:
                return False
            level = levels[0]
        return self._is_import(level, "logging.DEBUG") or (
            isinstance(level, cst.Integer) and level.evaluated_value == 10
        )

    def _is_debug_call(self, call: cst.Call) -> bool:
        """Recognize standalone debug calls from known logging APIs."""
        func = call.func
        if self._is_import(func, "logging.debug"):
            return True
        if self._is_import(func, "logging.log"):
            return self._is_debug_level(call)
        if not isinstance(func, cst.Attribute) or func.attr.value not in (
            "debug",
            "log",
        ):
            return False
        if not self._is_logger(func.value):
            return False
        return func.attr.value == "debug" or (
            func.attr.value == "log" and self._is_debug_level(call)
        )


class DebugGuardRule(_LoggerRecognition, ConditionRule):
    """Remove a recognized guard containing only debug logging."""

    def __init__(self, logger_names: tuple[str, ...] = ()) -> None:
        self.logger_names = logger_names

    @override
    def leave_If(  # noqa: N802
        self, original_node: cst.If, updated_node: cst.If
    ) -> cst.If:
        """Remove a debug-level guard when its whole body is stripped debug calls."""
        if original_node.orelse is not None:
            return updated_node
        condition = original_node.test
        if not isinstance(condition, cst.Call) or not isinstance(
            condition.func, cst.Attribute
        ):
            return updated_node
        if condition.func.attr.value != "isEnabledFor" or not self._is_logger(
            condition.func.value
        ):
            return updated_node
        if len(condition.args) != 1 or not self._is_debug_level(condition):
            return updated_node
        body = original_node.body
        statements: list[cst.CSTNode]
        if isinstance(body, cst.IndentedBlock):
            if not all(isinstance(line, cst.SimpleStatementLine) for line in body.body):
                return updated_node
            statements = [
                statement
                for line in body.body
                if isinstance(line, cst.SimpleStatementLine)
                for statement in line.body
            ]
        else:
            statements = list(body.body)
        if not statements or not all(
            isinstance(statement, cst.Expr)
            and isinstance(statement.value, cst.Call)
            and self._is_debug_call(statement.value)
            for statement in statements
        ):
            return updated_node
        # A removed yield or assignment expression can change the surrounding
        # function's generator status or name bindings at compile time.
        effects = _ScopeEffect()
        condition.visit(effects)
        body.visit(effects)
        if not effects.found:
            self.edits.append((position_of(self, original_node), "pass"))
        return updated_node


class DebugCallRule(_LoggerRecognition, FunctionCallRule):
    """Remove standalone recognized debug logging calls."""

    def __init__(self, logger_names: tuple[str, ...] = ()) -> None:
        self.logger_names = logger_names

    @override
    def leave_Expr(  # noqa: N802
        self, original_node: cst.Expr, updated_node: cst.Expr
    ) -> cst.Expr:
        if isinstance(original_node.value, cst.Call) and self._is_debug_call(
            original_node.value
        ):
            self.edits.append((position_of(self, original_node), "pass"))
        return updated_node


def debug_logging(*, logger_names: tuple[str, ...] = ()) -> tuple[Rule, ...]:
    """Return independently usable debug guard and call rules."""
    return (DebugGuardRule(logger_names), DebugCallRule(logger_names))
