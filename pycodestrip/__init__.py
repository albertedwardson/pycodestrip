"""Source-to-source transformations for production Python builds."""

from ._pycodestrip.options import StripOptions
from ._pycodestrip.project_config import load_options
from .adapters.codec import register_codec
from .adapters.runtime import pycodestrip
from .bootstrap import create_transformer, default_rules, strip_code

__all__ = [
    "StripOptions",
    "create_transformer",
    "default_rules",
    "load_options",
    "pycodestrip",
    "register_codec",
    "strip_code",
]
