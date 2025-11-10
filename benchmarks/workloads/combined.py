"""Readable development checks together in a small processing loop."""

import logging
from typing import assert_type, cast

logger = logging.getLogger("pycodestrip.benchmark.combined")
logger.setLevel(logging.WARNING)
payload = "x" * 4096


def run(iterations: int) -> int:
    total = 0
    for value in range(iterations):
        assert value >= 0  # noqa: S101
        logger.debug(f"Processing {value}: {payload}")  # noqa: G004
        total += assert_type(cast(int, value), int)  # type: ignore[redundant-cast]
    return total
