import typing_extensions as te
from typing_extensions import cast as c

qualified = te.cast(int, 1 + 2) * 3
aliased = c(int, te.cast(int, 4))


def no_docstring():
    c(str, "not a docstring")
    return "ok"


multiline = te.cast(
    int,
    5,
)
