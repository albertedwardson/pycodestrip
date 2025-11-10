"""Validate and transform Python source while preserving line numbers."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from .options import StripOptions

if TYPE_CHECKING:
    from ..rules import Rule


class Transformer:
    """Validate and transform source until further passes make no changes."""

    def transform(
        self,
        source: str,
        *,
        filename: str = "<unknown>",
        options: StripOptions | None = None,
        rules: Sequence[Rule] | None = None,
    ) -> str:
        """Transform source with default rules or an explicit rule collection.

        Explicit rules replace the defaults. Supply presets together with custom
        rules to compose the desired behavior. Options apply to defaults only.
        """
        if rules is not None and options is not None:
            raise ValueError("options and explicit rules cannot be combined")
        compile(source, filename, "exec", flags=0, dont_inherit=True)

        from .configuration import default_rules
        from .pipeline import run_pass

        active_rules = (
            tuple(rules)
            if rules is not None
            else default_rules(options or StripOptions())
        )
        result = source
        seen = {source}
        while True:
            updated = run_pass(result, active_rules)
            compile(updated, filename, "exec", flags=0, dont_inherit=True)
            if updated == result:
                return updated
            if updated in seen:
                raise ValueError("rules produced a transformation cycle")
            seen.add(updated)
            result = updated
