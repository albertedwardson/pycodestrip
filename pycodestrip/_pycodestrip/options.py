"""Configuration for source transformations."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StripOptions:
    """Select transformations and explicitly identify calls to strip.

    Each transformation is enabled by default: assertions, typing casts and
    type assertions, debug logging, constant conditions, and local constants.
    Rules skip layouts that cannot be rewritten while preserving source lines.

    Logger names are dotted expressions such as ``logger`` or ``self.logger``.
    Standalone debug calls and DEBUG-level log calls are stripped for those
    expressions and for recognized ``logging.getLogger`` results.
    Function patterns match the full dotted call expression using shell-style
    wildcards. They apply only to standalone calls, regardless of debug_logs.
    """

    asserts: bool = True
    """Remove assert statements, retaining placeholders where needed."""

    casts: bool = True
    """Replace supported ``typing`` and ``typing_extensions`` casts with their value."""

    debug_logs: bool = True
    """Strip recognized debug calls and guards with only debug calls."""

    logger_names: tuple[str, ...] = ()
    """Dotted logger expressions whose standalone debug calls are stripped."""

    conditions: bool = True
    """Simplify side-effect-free conditions whose truth value is known."""

    constants: bool = True
    """Inline eligible constants and remove eligible unused local assignments."""

    function_names: tuple[str, ...] = ()
    """Shell-style patterns matching full names of standalone calls to strip."""

    assert_types: bool = True
    """Replace supported typing ``assert_type`` calls with their value."""
