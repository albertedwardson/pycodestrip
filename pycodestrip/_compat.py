"""Compatibility imports for supported Python versions."""

import sys

if sys.version_info >= (3, 12):
    from typing import override as _override
else:
    from typing_extensions import override as _override

override = _override
