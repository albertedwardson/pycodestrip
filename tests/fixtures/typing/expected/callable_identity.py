from typing import assert_type, cast

def callback(left, right):
    return left + right

cast_result = (callback)(2, 3)  # pycodestrip: cast_result = cast("Callable", callback)(2, 3)
assert_type_result = (callback)(2, 3)  # pycodestrip: assert_type_result = assert_type(callback, "Callable")(2, 3)
