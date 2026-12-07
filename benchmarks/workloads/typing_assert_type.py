"""Runtime cost of typing.assert_type inside a hot loop."""

from typing import assert_type


def run(iterations: int) -> int:
    total = 0
    for value in range(iterations):
        total += assert_type(value, int)
    return total
