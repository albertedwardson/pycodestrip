from typing import cast


def calculate():
    # pycodestrip:     assert True
    return cast(
        int,
        1 / 0,
    )


calculate()
