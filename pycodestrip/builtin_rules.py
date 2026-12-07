"""Built-in rules available for independent use and composition."""

import libcst as cst

from pycodestrip._compat import override

from ._pycodestrip.analysis.literals import literal_truth
from ._pycodestrip.rules.assertions import AssertionRule
from ._pycodestrip.rules.constants import ConstantRule
from ._pycodestrip.rules.function_calls import StandaloneCallRule
from .presets.debug_logging import DebugCallRule, DebugGuardRule
from .presets.typing_calls import TypingCallRule
from .rules import StaticConditionRule


class LiteralConditionRule(StaticConditionRule):
    """Simplify supported literal conditions while retaining source lines."""

    @override
    def evaluate(self, node: cst.BaseExpression, module: cst.Module) -> bool | None:
        return literal_truth(node, module)


__all__ = [
    "AssertionRule",
    "ConstantRule",
    "DebugCallRule",
    "DebugGuardRule",
    "LiteralConditionRule",
    "StandaloneCallRule",
    "TypingCallRule",
]
