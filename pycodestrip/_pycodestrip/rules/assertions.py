"""Assertion removal."""

import libcst as cst

from pycodestrip._compat import override

from ...rules import Rule
from ..analysis.metadata import position_of


class AssertionRule(Rule):
    """Remove assertions."""

    @override
    def leave_Assert(
        self, original_node: cst.Assert, updated_node: cst.Assert
    ) -> cst.Assert:
        """Record a pass replacement when assertion stripping is enabled."""
        self.edits.append((position_of(self, original_node), "pass"))
        return updated_node
