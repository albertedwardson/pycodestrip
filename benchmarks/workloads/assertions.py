"""Cost of a successful runtime assertion in a hot loop."""


def run(iterations: int) -> int:
    total = 0
    for value in range(iterations):
        assert value >= 0  # noqa: S101
        total += value
    return total
