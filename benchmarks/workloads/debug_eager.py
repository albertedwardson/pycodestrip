"""Disabled DEBUG logging with an eagerly formatted message."""

import logging

logger = logging.getLogger("pycodestrip.benchmark.eager")
logger.setLevel(logging.WARNING)
payload = "x" * 4096


def run(iterations: int) -> int:
    total = 0
    for value in range(iterations):
        logger.debug(f"Processing {value}: {payload}")  # noqa: G004
        total += value
    return total
