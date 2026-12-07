from typing import assert_type, cast

def callback(left, right):
    return left + right

cast_result = cast("Callable", callback)(2, 3)
assert_type_result = assert_type(callback, "Callable")(2, 3)
