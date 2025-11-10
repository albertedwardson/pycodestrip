"""Assemble rule collections from CLI and API options."""

from __future__ import annotations

from ..builtin_rules import (
    AssertionRule,
    ConstantRule,
    LiteralConditionRule,
    StandaloneCallRule,
)
from ..presets import debug_logging, typing_calls
from ..rules import Rule
from .options import StripOptions


def default_rules(options: StripOptions) -> tuple[Rule, ...]:
    """Build the standard rules selected by the given options."""
    rules: list[Rule] = []
    if options.asserts:
        rules.append(AssertionRule())
    if options.casts or options.assert_types:
        rules.extend(
            typing_calls(casts=options.casts, assert_types=options.assert_types)
        )
    if options.debug_logs:
        rules.extend(debug_logging(logger_names=options.logger_names))
    if options.function_names:
        rules.append(StandaloneCallRule(function_names=options.function_names))
    if options.constants:
        rules.append(ConstantRule())
    if options.conditions:
        rules.append(LiteralConditionRule())
    return tuple(rules)
