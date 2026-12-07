"""Apply source transformations to already-created Python functions and classes."""

from __future__ import annotations

import tokenize
from collections.abc import Callable, Iterator, Sequence
from types import CodeType, FunctionType
from typing import TYPE_CHECKING, Any, TypeVar, overload

from .._pycodestrip.options import StripOptions
from .._pycodestrip.project_config import load_options
from ..bootstrap import strip_code

if TYPE_CHECKING:
    from ..rules import Rule

_Target = TypeVar("_Target")


def _code_objects(code: CodeType) -> Iterator[CodeType]:
    for value in code.co_consts:
        if isinstance(value, CodeType):
            yield value
            yield from _code_objects(value)


def _descriptor_functions(value: object) -> tuple[object, ...]:
    if isinstance(value, (staticmethod, classmethod)):
        return (value.__func__,)
    if isinstance(value, property):
        return (value.fget, value.fset, value.fdel)
    return (value,)


def _class_functions(cls: type) -> Iterator[FunctionType]:
    """Yield Python functions defined in the class, including common descriptors."""
    prefix = cls.__qualname__ + "."
    for value in vars(cls).values():
        if (
            isinstance(value, type)
            and value.__module__ == cls.__module__
            and value.__qualname__.startswith(prefix)
        ):
            yield from _class_functions(value)
            continue
        for function in _descriptor_functions(value):
            if isinstance(function, FunctionType) and function.__qualname__.startswith(
                prefix
            ):
                yield function


def _replace_bodies(
    functions: list[FunctionType],
    options: StripOptions | None,
    rules: Sequence[Rule] | None,
) -> None:
    # Compile the whole module to preserve lexical scopes, future imports, and
    # original line numbers. Never execute it: defaults and decorators have
    # already run, and class creation may have arbitrary side effects.
    compiled: dict[str, dict[tuple[str, int], CodeType]] = {}
    replacements: list[tuple[FunctionType, CodeType]] = []
    for function in functions:
        original = function.__code__
        filename = original.co_filename
        if filename not in compiled:
            try:
                with tokenize.open(filename) as source_file:
                    source = source_file.read()
            except (OSError, UnicodeError, SyntaxError) as exc:
                raise ValueError(
                    f"pycodestrip requires readable source for {filename!r}"
                ) from exc
            transformed = strip_code(
                source, filename=filename, options=options, rules=rules
            )
            module_code = compile(transformed, filename, "exec", dont_inherit=True)
            compiled[filename] = {
                (code.co_qualname, code.co_firstlineno): code
                for code in _code_objects(module_code)
            }
        replacement = compiled[filename].get(
            (original.co_qualname, original.co_firstlineno)
        )
        if replacement is None:
            raise ValueError(
                f"cannot locate source for {function.__qualname__!r} in {filename!r}"
            )
        if replacement.co_freevars != original.co_freevars:
            raise ValueError(
                f"transformation changes closure bindings for {function.__qualname__!r}"
            )
        replacements.append((function, replacement))
    # Validate all methods before changing any of them.
    for function, replacement in replacements:
        function.__code__ = replacement


@overload
def pycodestrip(
    target: _Target,
    /,
    *,
    options: StripOptions | None = None,
    rules: Sequence[Rule] | None = None,
) -> _Target: ...


@overload
def pycodestrip(
    target: None = None,
    /,
    *,
    options: StripOptions | None = None,
    rules: Sequence[Rule] | None = None,
) -> Callable[[_Target], _Target]: ...


def pycodestrip(
    target: object = None,
    /,
    *,
    options: StripOptions | None = None,
    rules: Sequence[Rule] | None = None,
) -> Any:
    """Transform a Python function or the methods of a class in place.

    Source must be readable from its original file. Class bodies have already
    executed; only functions and supported method descriptors are changed.
    """
    if target is None:

        def decorate(decorated: _Target) -> _Target:
            return pycodestrip(decorated, options=options, rules=rules)

        return decorate
    if isinstance(target, FunctionType):
        functions = [target]
    elif isinstance(target, type):
        functions = list(_class_functions(target))
    else:
        raise TypeError("pycodestrip can decorate Python functions or classes")
    if options is None and rules is None:
        options = load_options()
    _replace_bodies(functions, options, rules)
    return target
