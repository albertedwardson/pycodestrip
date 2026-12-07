"""Rules for configured standalone calls."""

from fnmatch import fnmatchcase

import libcst as cst

from pycodestrip._compat import override

from ...rules import FunctionCallRule
from ..analysis.metadata import position_of
from ..analysis.names import _dotted_name


class StandaloneCallRule(FunctionCallRule):
    """Remove standalone calls whose names match configured patterns."""

    def __init__(self, *, function_names: tuple[str, ...] = ()) -> None:
        self.function_names = function_names

    @override
    def leave_Expr(self, original_node: cst.Expr, updated_node: cst.Expr) -> cst.Expr:
        if isinstance(original_node.value, cst.Call):
            name = _dotted_name(original_node.value.func)
            if name is not None and any(
                fnmatchcase(name, pattern) for pattern in self.function_names
            ):
                self.edits.append((position_of(self, original_node), "pass"))
        return updated_node
