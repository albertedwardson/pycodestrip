from typing import cast


def calculate():
    assert True
    return cast(
        int,
        1 / 0,
    )


calculate()
