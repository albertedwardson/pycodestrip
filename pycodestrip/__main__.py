"""Run the command-line adapter with ``python -m pycodestrip``."""

import sys

from .adapters.cli import main

sys.exit(main())
