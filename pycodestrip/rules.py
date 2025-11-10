"""Public extension points for source transformation rules.

Rules are LibCST transformers. A rule records edits using ``replace`` and may
return updated nodes to let parent callbacks see nested changes. Rules run on
fresh copies each pass; configuration on the original instance is retained.
"""

from __future__ import annotations

from copy import copy
from typing import TYPE_CHECKING

import libcst as cst
from libcst.metadata import (
    ParentNodeProvider,
    PositionProvider,
    QualifiedNameProvider,
    ScopeProvider,
)

from pycodestrip._compat import override

from ._pycodestrip.analysis.metadata import position_of
from ._pycodestrip.rules.conditions import simplify_conditions

if TYPE_CHECKING:
    from libcst.metadata import CodeRange, MetadataWrapper


class Rule(cst.CSTTransformer):
    """Collect source edits using LibCST callbacks and metadata.

    Original nodes identify source ranges. Updated nodes include changes from
    child callbacks in this rule. Use ``replace`` with an original node; return
    an updated node when a parent callback must observe the replacement.
    """

    METADATA_DEPENDENCIES = (
        QualifiedNameProvider,
        PositionProvider,
        ParentNodeProvider,
        ScopeProvider,
    )

    module: cst.Module
    edits: list[tuple[CodeRange, str]]

    def replace(self, node: cst.CSTNode, replacement: str) -> None:
        """Request a source replacement for an original syntax node."""
        if self.module.code_for_node(node) != replacement:
            self.edits.append((position_of(self, node), replacement))

    def collect(
        self, module: cst.Module, wrapper: MetadataWrapper
    ) -> list[tuple[CodeRange, str]]:
        """Visit one pass using a fresh copy of the rule."""
        visitor = copy(self)
        visitor.module = module
        visitor.edits = []
        wrapper.visit(visitor)
        return visitor.edits

    def rewrite(self, source: str) -> str:
        """Perform a source-level rewrite after collected edits are applied."""
        return source


class FunctionCallRule(Rule):
    """Rule for calls; implement LibCST call or expression callbacks."""


class ConditionRule(Rule):
    """Rule for conditions; implement LibCST if callbacks."""


class StaticConditionRule(ConditionRule):
    """Simplify conditions using a custom static truth classifier.

    Return True or False to select a branch, or None to leave it dynamic.
    The classifier declares the intended semantics of the condition.
    """

    def evaluate(self, node: cst.BaseExpression, module: cst.Module) -> bool | None:
        """Classify a condition, or return None if it is not recognized."""
        raise NotImplementedError

    @override
    def rewrite(self, source: str) -> str:
        """Apply line-preserving condition simplification."""
        return simplify_conditions(source, self.evaluate)
