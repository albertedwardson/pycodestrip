import typing as t
import typing_extensions as te
from typing import assert_type as check
from typing_extensions import assert_type as ext_check
from typing import cast

qualified = t.assert_type(1 + 2, int) * 3
extension = te.assert_type(4, int)
aliased = check(5, int)
extension_alias = ext_check(6, int)
nested = check(cast(int, te.assert_type(1 + 2, int)), int) * 3


def no_docstring():
    ext_check("not a docstring", str)
    return "ok"


multiline = check(
    7,
    int,
)
