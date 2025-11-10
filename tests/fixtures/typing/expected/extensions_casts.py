import typing_extensions as te
from typing_extensions import cast as c

qualified = (1 + 2) * 3  # pycodestrip: qualified = te.cast(int, 1 + 2) * 3
aliased = ((4))  # pycodestrip: aliased = c(int, te.cast(int, 4))


def no_docstring():
    ("not a docstring",)  # pycodestrip:     c(str, "not a docstring")
    return "ok"


multiline = te.cast(
    int,
    5,
)
