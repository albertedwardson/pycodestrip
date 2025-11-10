"""Public rule composition and extension behavior."""

from __future__ import annotations

from typing import Any

import libcst as cst
import pytest

from pycodestrip import StripOptions, default_rules, pycodestrip, strip_code
from pycodestrip._compat import override
from pycodestrip.builtin_rules import DebugCallRule, DebugGuardRule
from pycodestrip.presets import debug_logging, typing_calls
from pycodestrip.rules import FunctionCallRule, Rule, StaticConditionRule


def trace(message: str) -> None:
    raise AssertionError(message)


class RemoveTrace(FunctionCallRule):
    @override
    def leave_Expr(  # noqa: N802
        self, original_node: cst.Expr, updated_node: cst.Expr
    ) -> cst.Expr:
        call = original_node.value
        if (
            isinstance(call, cst.Call)
            and isinstance(call.func, cst.Name)
            and call.func.value == "trace"
        ):
            self.replace(original_node, "pass")
        return updated_node


class DisabledFeature(StaticConditionRule):
    @override
    def evaluate(self, node: cst.BaseExpression, module: cst.Module) -> bool | None:
        if isinstance(node, cst.Name) and node.value == "FEATURE":
            return False
        return None


class ReplaceMarker(FunctionCallRule):
    def __init__(self, value: str) -> None:
        self.value = value

    @override
    def leave_Call(  # noqa: N802
        self, original_node: cst.Call, updated_node: cst.Call
    ) -> cst.BaseExpression:
        if (
            isinstance(original_node.func, cst.Name)
            and original_node.func.value == "marker"
        ):
            self.replace(original_node, self.value)
        return updated_node


class AddLineRule(Rule):
    @override
    def rewrite(self, source: str) -> str:
        return source + "\npass\n"


class ToggleRule(Rule):
    @override
    def rewrite(self, source: str) -> str:
        return (
            source.replace("value = 1", "value = 2")
            if "value = 1" in source
            else source.replace("value = 2", "value = 1")
        )


def test_user_rules_compose_with_defaults_and_keep_lines() -> None:
    source = (
        "from typing import cast\n"
        "def run():\n"
        "    trace('message')\n"
        "    if FEATURE:\n"
        "        trace('disabled')\n"
        "    else:\n"
        "        return cast(int, 7)\n"
    )
    rules = (*default_rules(), RemoveTrace(), DisabledFeature())
    output = strip_code(source, rules=rules)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["run"]() == 7
    assert len(output.splitlines()) == len(source.splitlines())
    assert strip_code(output, rules=rules) == output


def test_public_presets_and_individual_rules_can_be_composed() -> None:
    source = "import logging\nlogging.debug('hidden')\nassert False\n"
    output = strip_code(source, rules=(*debug_logging(), *typing_calls()))
    assert "logging.debug('hidden')" in output  # Original is retained as a comment.
    assert "assert False" in output and "# pycodestrip: assert False" not in output
    assert isinstance(debug_logging()[0], DebugGuardRule)
    assert isinstance(debug_logging()[1], DebugCallRule)
    assert strip_code(source, rules=()) == source


def test_rule_order_resolves_identical_ranges() -> None:
    source = "value = marker()\n"
    assert "value = 1" in strip_code(
        source, rules=(ReplaceMarker("1"), ReplaceMarker("2"))
    )
    assert "value = 2" in strip_code(
        source, rules=(ReplaceMarker("2"), ReplaceMarker("1"))
    )


def test_custom_rule_applies_to_runtime_decorator() -> None:
    @pycodestrip(rules=(RemoveTrace(),))
    def decorated() -> int:
        trace("not evaluated")
        return 3

    assert decorated() == 3


def test_rule_conflicts_and_cycles_are_reported() -> None:
    with pytest.raises(ValueError, match="options and explicit rules"):
        strip_code("pass\n", options=StripOptions(), rules=())
    with pytest.raises(ValueError, match="number of source lines"):
        strip_code("pass\n", rules=(AddLineRule(),))
    with pytest.raises(ValueError, match="transformation cycle"):
        strip_code("value = 1\n", rules=(ToggleRule(),))
