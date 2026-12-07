"""Runtime cost of typing.cast inside a hot loop."""

from typing import cast


def run(iterations: int) -> int:
    total = 0
    for value in range(iterations):
        total += cast(int, value)  # type: ignore[redundant-cast]
    return total
