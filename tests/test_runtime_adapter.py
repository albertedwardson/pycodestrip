import functools
from collections.abc import Callable
from typing import Any

import pytest

from pycodestrip import StripOptions, pycodestrip
from pycodestrip._compat import override


@pycodestrip
def decorated(value: int, default: list[int] = []) -> list[int]:
    assert False
    default.append(value)
    return default


def test_function_is_transformed_and_keeps_defaults() -> None:
    assert decorated(1) == [1]
    assert decorated(2) == [1, 2]
    assert decorated.__name__ == "decorated"


def test_closure_is_preserved() -> None:
    value = 3

    @pycodestrip
    def increment() -> int:
        nonlocal value
        assert False
        value += 1
        return value

    assert increment() == 4
    assert increment() == 5


def test_options_and_stacked_decorator_do_not_run_twice() -> None:
    calls = []

    def marker(fn: Callable[[], None]) -> Callable[[], None]:
        calls.append("decorated")
        return fn

    @pycodestrip(options=StripOptions(asserts=False))
    @marker
    def example() -> None:
        assert False

    assert calls == ["decorated"]
    with pytest.raises(AssertionError):
        example()


def test_class_methods_properties_and_super() -> None:
    class Base:
        def method(self) -> str:
            return "base"

    calls = []

    @pycodestrip
    class Child(Base):
        calls.append("body")

        @override
        def method(self) -> str:
            assert False
            return super().method()

        @staticmethod
        def static() -> int:
            assert False
            return 1

        @classmethod
        def class_method(cls) -> type:
            assert False
            return cls

        @property
        def prop(self) -> int:
            assert False
            return 2

    assert calls == ["body"]
    assert Child().method() == "base"
    assert Child.static() == 1
    assert Child.class_method() is Child
    assert Child().prop == 2


def test_missing_source_and_unsupported_target_fail_clearly() -> None:
    namespace: dict[str, Any] = {}
    exec(compile("def f(): pass", "<dynamic>", "exec"), namespace)
    with pytest.raises(ValueError, match="readable source"):
        pycodestrip(namespace["f"])
    with pytest.raises(TypeError, match="functions or classes"):
        pycodestrip(functools.partial(int, "1"))


def test_class_body_has_already_run() -> None:
    with pytest.raises(AssertionError):

        @pycodestrip
        class AlreadyExecuted:
            assert False


def test_decorator_rejects_changed_closure_before_mutating_methods() -> None:
    value = int("1")

    class Original:
        def first(self) -> int:
            assert False
            return 1

        def second(self) -> int:
            assert value
            return 2

    original_code = Original.first.__code__
    with pytest.raises(ValueError, match="closure bindings"):
        pycodestrip(Original)
    assert Original.first.__code__ is original_code
