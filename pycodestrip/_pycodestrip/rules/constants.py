"""Identify safe constant substitutions and unused local bindings."""

from __future__ import annotations

import ast

import libcst as cst
from libcst.metadata import (
    CodeRange,
    ExpressionContext,
    ExpressionContextProvider,
    MetadataWrapper,
    ParentNodeProvider,
    PositionProvider,
    ScopeProvider,
)
from libcst.metadata.scope_provider import Assignment, FunctionScope, GlobalScope

from pycodestrip._compat import override

from ...rules import Rule
from ..analysis.literals import is_immutable_literal, literal_truth
from ..analysis.metadata import position_of


def _numeric(node: ast.AST) -> bool:
    """Recognize numeric literal arithmetic without evaluating it."""
    if isinstance(node, ast.Constant):
        return type(node.value) in (int, float, complex)
    if isinstance(node, ast.UnaryOp) and isinstance(
        node.op, (ast.UAdd, ast.USub, ast.Invert)
    ):
        return _numeric(node.operand)
    if isinstance(node, ast.BinOp) and isinstance(
        node.op,
        (
            ast.Add,
            ast.Sub,
            ast.Mult,
            ast.Div,
            ast.FloorDiv,
            ast.Mod,
            ast.Pow,
            ast.LShift,
            ast.RShift,
            ast.BitOr,
            ast.BitXor,
            ast.BitAnd,
        ),
    ):
        return _numeric(node.left) and _numeric(node.right)
    return False


def _literal_or_numeric(tree: ast.AST) -> bool:
    try:
        return is_immutable_literal(ast.literal_eval(tree))
    except (ValueError, TypeError, SyntaxError):
        return _numeric(tree)


def _inert_return_expression(
    expression: cst.BaseExpression | None, module: cst.Module
) -> bool:
    """Accept literal returns and numeric arithmetic that cannot invoke user code."""
    if expression is None:
        return True
    try:
        tree = ast.parse(module.code_for_node(expression), mode="eval").body
        return _literal_or_numeric(tree)
    except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
        return False


def _inert_small_statement(
    statement: cst.BaseSmallStatement, module: cst.Module
) -> bool:
    if isinstance(statement, cst.Pass):
        return True
    if isinstance(statement, (cst.Return, cst.Expr)):
        return _inert_return_expression(statement.value, module)
    if (
        not isinstance(statement, cst.Assign)
        or len(statement.targets) != 1
        or not isinstance(statement.targets[0].target, cst.Name)
    ):
        return False
    try:
        return is_immutable_literal(
            ast.literal_eval(module.code_for_node(statement.value))
        )
    except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
        return False


def _inert_function_body(function: cst.FunctionDef, module: cst.Module) -> bool:
    """Limit unused-binding removal to straight-line, side-effect-free bodies."""
    if not isinstance(function.body, cst.IndentedBlock):
        return False
    for statement in function.body.body:
        if (
            not isinstance(statement, cst.SimpleStatementLine)
            or len(statement.body) != 1
            or not _inert_small_statement(statement.body[0], module)
        ):
            return False
    return True


class _FunctionBarrier(cst.CSTVisitor):
    """Detect constructs that make local constant propagation unsafe."""

    def __init__(self, function: cst.FunctionDef) -> None:
        self.function = function
        self.found = False

    @override
    def on_visit(self, node: cst.CSTNode) -> bool:
        """Flag calls, scope changes, and nested definitions as barriers."""
        if isinstance(
            node, (cst.Call, cst.Del, cst.Global, cst.Nonlocal, cst.Yield, cst.ClassDef)
        ) or (isinstance(node, cst.FunctionDef) and node is not self.function):
            self.found = True
            return False
        return True


class ConstantTransformer(cst.CSTTransformer):
    """Collect constant edits without changing the visited source tree."""

    METADATA_DEPENDENCIES = (
        PositionProvider,
        ParentNodeProvider,
        ExpressionContextProvider,
        ScopeProvider,
    )

    def __init__(self, module: cst.Module) -> None:
        self.module = module
        self.edits: list[tuple[CodeRange, str]] = []
        self.function_barriers: dict[cst.FunctionDef, bool] = {}
        self.inert_functions: dict[cst.FunctionDef, bool] = {}

    def _direct_function_assignment(
        self, assignment: cst.Assign, scope: FunctionScope
    ) -> cst.FunctionDef | None:
        """Identify assignments directly inside their function's body."""
        statement = self.get_metadata(ParentNodeProvider, assignment, None)
        if (
            not isinstance(statement, cst.SimpleStatementLine)
            or len(statement.body) != 1
        ):
            return None
        block = self.get_metadata(ParentNodeProvider, statement, None)
        if block is None:
            return None
        function = self.get_metadata(ParentNodeProvider, block, None)
        if (
            not isinstance(function, cst.FunctionDef)
            or function is not scope.node
            or block is not function.body
        ):
            return None
        return function

    def _inside_debug_fstring(self, node: cst.Name) -> bool:
        """Avoid changing the observable source text in debug f-strings."""
        ancestor = self.get_metadata(ParentNodeProvider, node, None)
        while ancestor is not None and not isinstance(ancestor, cst.FunctionDef):
            if (
                isinstance(ancestor, cst.FormattedStringExpression)
                and ancestor.equal is not None
            ):
                return True
            ancestor = self.get_metadata(ParentNodeProvider, ancestor, None)
        return False

    def _module_condition_branch(
        self, node: cst.Name
    ) -> tuple[cst.Module, cst.If] | None:
        parent = self.get_metadata(ParentNodeProvider, node, None)
        expression: cst.CSTNode = node
        while isinstance(parent, cst.UnaryOperation) and isinstance(
            parent.operator, cst.Not
        ):
            expression = parent
            parent = self.get_metadata(ParentNodeProvider, parent, None)
        if not isinstance(parent, cst.If) or parent.test is not expression:
            return None
        branch = parent
        ancestor = self.get_metadata(ParentNodeProvider, branch, None)
        while isinstance(ancestor, cst.If) and ancestor.orelse is branch:
            # Preceding dynamic conditions can run code and change the binding.
            if literal_truth(ancestor.test, self.module) is not False:
                return None
            branch = ancestor
            ancestor = self.get_metadata(ParentNodeProvider, branch, None)
        if isinstance(ancestor, cst.Module):
            return ancestor, branch
        return None

    def _preceding_literal(
        self, node: cst.Name, statements: tuple[cst.BaseStatement, ...]
    ) -> str | None:
        for statement in reversed(statements):
            if (
                not isinstance(statement, cst.SimpleStatementLine)
                or len(statement.body) != 1
            ):
                return None
            small = statement.body[0]
            if isinstance(small, cst.Pass):
                continue
            binding = self._literal_assignment(small)
            if binding is None:
                return None
            name, literal, value = binding
            if name == node.value:
                return literal if is_immutable_literal(value) else None
        return None

    def _literal_assignment(
        self, statement: cst.BaseSmallStatement
    ) -> tuple[str, str, object] | None:
        if not isinstance(statement, cst.Assign) or len(statement.targets) != 1:
            return None
        target = statement.targets[0].target
        if not isinstance(target, cst.Name):
            return None
        literal = self.module.code_for_node(statement.value)
        if "\n" in literal or "\r" in literal:
            return None
        try:
            value = ast.literal_eval(literal)
        except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
            return None
        return target.value, literal, value

    def _module_condition_literal(self, node: cst.Name) -> str | None:
        """Resolve a nearby module binding on a side-effect-free path to an if."""
        context = self._module_condition_branch(node)
        if context is None:
            return None
        module, branch = context
        index = next(
            (
                index
                for index, statement in enumerate(module.body)
                if statement is branch
            ),
            None,
        )
        if index is None:
            return None
        return self._preceding_literal(node, tuple(module.body[:index]))

    def _local_assignment(
        self, node: cst.Name, scope: FunctionScope
    ) -> tuple[cst.Name, cst.Assign, cst.FunctionDef] | None:
        assignments = [item for item in scope.assignments if item.name == node.value]
        if len(assignments) != 1 or not isinstance(assignments[0], Assignment):
            return None
        target = assignments[0].node
        if not isinstance(target, cst.Name):
            return None
        target_parent = self.get_metadata(ParentNodeProvider, target, None)
        if not isinstance(target_parent, cst.AssignTarget):
            return None
        assignment = self.get_metadata(ParentNodeProvider, target_parent, None)
        if not isinstance(assignment, cst.Assign) or len(assignment.targets) != 1:
            return None
        function = self._direct_function_assignment(assignment, scope)
        if function is None:
            return None
        return target, assignment, function

    def _local_literal(
        self, node: cst.Name, scope: FunctionScope
    ) -> tuple[str, object] | None:
        if self._inside_debug_fstring(node):
            return None
        binding = self._local_assignment(node, scope)
        if binding is None:
            return None
        target, assignment, function = binding
        if function not in self.function_barriers:
            barrier = _FunctionBarrier(function)
            function.visit(barrier)
            self.function_barriers[function] = barrier.found
        if self.function_barriers[function]:
            return None
        if position_of(self, target).end.line >= position_of(self, node).start.line:
            return None
        literal = self.module.code_for_node(assignment.value)
        if "\n" in literal or "\r" in literal:
            return None
        try:
            value = ast.literal_eval(literal)
        except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
            return None
        if not is_immutable_literal(value):
            return None
        return literal, value

    def _permitted_local_use(self, node: cst.Name, value: object) -> bool:
        parent = self.get_metadata(ParentNodeProvider, node, None)
        if isinstance(parent, (cst.If, cst.While, cst.IfExp)) and parent.test is node:
            return True
        if isinstance(parent, cst.UnaryOperation) and isinstance(
            parent.operator, cst.Not
        ):
            return True
        if type(value) is not int or not isinstance(parent, cst.BinaryOperation):
            return False
        other = parent.right if parent.left is node else parent.left
        return isinstance(other, cst.Integer) and isinstance(
            parent.operator,
            (
                cst.Add,
                cst.Subtract,
                cst.Multiply,
                cst.FloorDivide,
                cst.Modulo,
                cst.Power,
                cst.BitAnd,
                cst.BitOr,
                cst.BitXor,
                cst.LeftShift,
                cst.RightShift,
            ),
        )

    @override
    def leave_Name(self, original_node: cst.Name, updated_node: cst.Name) -> cst.Name:
        """Record safe substitutions for eligible constant name accesses."""
        if (
            self.get_metadata(ExpressionContextProvider, original_node, None)
            is not ExpressionContext.LOAD
        ):
            return updated_node
        scope = self.get_metadata(ScopeProvider, original_node, None)
        literal: str | None = None
        if isinstance(scope, GlobalScope):
            literal = self._module_condition_literal(original_node)
        elif isinstance(scope, FunctionScope) and original_node.value.isupper():
            local = self._local_literal(original_node, scope)
            if local is not None and self._permitted_local_use(original_node, local[1]):
                literal = local[0]
        if literal is not None:
            self.edits.append((position_of(self, original_node), f"({literal})"))
        return updated_node

    @override
    def leave_Assign(
        self, original_node: cst.Assign, updated_node: cst.Assign
    ) -> cst.Assign:
        """Record removable, unused local constants in eligible function bodies."""
        if len(original_node.targets) != 1:
            return updated_node
        target = original_node.targets[0].target
        if not isinstance(target, cst.Name) or not target.value.isupper():
            return updated_node
        scope = self.get_metadata(ScopeProvider, target, None)
        if not isinstance(scope, FunctionScope):
            return updated_node
        function = self._direct_function_assignment(original_node, scope)
        if function is None:
            return updated_node
        assignments = [item for item in scope.assignments if item.name == target.value]
        if (
            len(assignments) != 1
            or not isinstance(assignments[0], Assignment)
            or assignments[0].node is not target
        ):
            return updated_node
        # Assignment.references alone omits accesses that precede the assignment.
        if any(
            isinstance(access.node, cst.Name) and access.node.value == target.value
            for access in scope.accesses
        ):
            return updated_node
        if function not in self.inert_functions:
            self.inert_functions[function] = _inert_function_body(function, self.module)
        if self.inert_functions[function]:
            self.edits.append((position_of(self, original_node), "pass"))
        return updated_node


class ConstantRule(Rule):
    """Propagate eligible constants and clean up unused assignments."""

    @override
    def collect(
        self, module: cst.Module, wrapper: MetadataWrapper
    ) -> list[tuple[CodeRange, str]]:
        visitor = ConstantTransformer(module)
        wrapper.visit(visitor)
        return visitor.edits
