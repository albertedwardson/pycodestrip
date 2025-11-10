"""Compose the default source transformer and expose the source API."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ._pycodestrip.options import StripOptions
from ._pycodestrip.transformer import Transformer

if TYPE_CHECKING:
    from .rules import Rule


def default_rules(options: StripOptions | None = None) -> tuple[Rule, ...]:
    """Return the standard rules for composition with user-defined rules."""
    from ._pycodestrip import configuration  # noqa: PLC0415

    return configuration.default_rules(options or StripOptions())


def create_transformer() -> Transformer:
    """Build the default source transformer for an integration adapter."""
    return Transformer()


def strip_code(
    source: str,
    *,
    filename: str = "<unknown>",
    options: StripOptions | None = None,
    rules: Sequence[Rule] | None = None,
) -> str:
    """Transform source using default options or an explicit rule collection."""
    return create_transformer().transform(
        source, filename=filename, options=options, rules=rules
    )
