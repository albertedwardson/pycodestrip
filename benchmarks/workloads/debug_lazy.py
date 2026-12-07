"""Disabled DEBUG logging using lazy logging formatting."""

import logging

logger = logging.getLogger("pycodestrip.benchmark.lazy")
logger.setLevel(logging.WARNING)
payload = "x" * 4096


def run(iterations: int) -> int:
    total = 0
    for value in range(iterations):
        logger.debug("Processing %s: %s", value, payload)
        total += value
    return total
