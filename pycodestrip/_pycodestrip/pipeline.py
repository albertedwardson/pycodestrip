"""Apply one pass of composable source transformation rules."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import libcst as cst
from libcst.metadata import MetadataWrapper

from .source_edits import apply_edits, remove_redundant_placeholders, split_lines

if TYPE_CHECKING:
    from ..rules import Rule


def run_pass(source: str, rules: Sequence[Rule]) -> str:
    """Collect edits, then apply each rule's line-preserving source rewrite."""
    module = cst.parse_module(source)
    wrapper = MetadataWrapper(module)
    edits = []
    for rule in rules:
        edits.extend(rule.collect(module, wrapper))
    updated = remove_redundant_placeholders(source, apply_edits(source, edits))
    for rule in rules:
        rewritten = rule.rewrite(updated)
        if len(split_lines(rewritten)) != len(split_lines(updated)):
            raise ValueError("rule changed the number of source lines")
        updated = rewritten
    return updated
