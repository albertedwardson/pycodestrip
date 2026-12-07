import sys
import types
import typing
from pathlib import Path
from typing import Any

import pytest

from pycodestrip import StripOptions, strip_code


@pytest.fixture
def typing_extensions_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    module = types.ModuleType("typing_extensions")
    setattr(module, "cast", typing.cast)
    setattr(module, "assert_type", typing.assert_type)
    monkeypatch.setitem(sys.modules, "typing_extensions", module)


@pytest.mark.parametrize(
    "name,results",
    [
        ("extensions_casts", {"qualified": 9, "aliased": 4, "multiline": 5}),
        (
            "assert_types",
            {
                "qualified": 9,
                "extension": 4,
                "aliased": 5,
                "extension_alias": 6,
                "nested": 9,
                "multiline": 7,
            },
        ),
    ],
)
def test_typing_fixtures_preserve_results_and_docstrings(
    typing_extensions_stub: None, name: str, results: dict[str, int]
) -> None:
    source = (
        Path(__file__).parent / "fixtures" / "typing" / "input" / f"{name}.py"
    ).read_text()
    for code in (source, strip_code(source)):
        namespace: dict[str, Any] = {}
        exec(code, namespace)
        assert {key: namespace[key] for key in results} == results
        assert namespace["no_docstring"]() == "ok"
        assert namespace["no_docstring"].__doc__ is None


@pytest.mark.parametrize("module", ["typing", "typing_extensions"])
@pytest.mark.parametrize("import_style", ["module_alias", "function_alias"])
@pytest.mark.parametrize("operation", ["cast", "assert_type"])
def test_typing_identity_calls_preserve_value_and_evaluate_it_once(
    typing_extensions_stub: None,
    module: str,
    import_style: str,
    operation: str,
) -> None:
    if import_style == "module_alias":
        imports = f"import {module} as ty\n"
        function = f"ty.{operation}"
    else:
        imports = f"from {module} import {operation} as identity\n"
        function = "identity"
    arguments = "int, value()" if operation == "cast" else "value(), int"
    source = imports + (
        "events = []\n"
        "def value():\n"
        "    events.append('value')\n"
        "    return 3\n"
        f"result = {function}({arguments}) * 2\n"
    )
    output = strip_code(source)
    assert output != source
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 6
    assert namespace["events"] == ["value"]
    assert len(source.splitlines()) == len(output.splitlines())
    assert strip_code(output) == output


def test_nested_typing_calls_preserve_precedence(typing_extensions_stub: None) -> None:
    source = """\
from typing import assert_type
from typing_extensions import cast
result = assert_type(cast(int, 1 + 2), int) * 3
"""
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 9
    executable = output.split("# pycodestrip:")[0]
    assert "assert_type(" not in executable
    assert "cast(" not in executable
    assert strip_code(output) == output


@pytest.mark.parametrize("operation", ["cast", "assert_type"])
def test_typing_identity_callable_is_invoked_with_its_arguments(operation: str) -> None:
    arguments = (
        '"Callable", callback' if operation == "cast" else 'callback, "Callable"'
    )
    source = f"""\
from typing import {operation}
events = []
def callback(left, right):
    events.append((left, right))
    return left + right
result = {operation}({arguments})(2, 3)
"""
    output = strip_code(source)
    assert output != source
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 5
    assert namespace["events"] == [(2, 3)]
    assert len(source.splitlines()) == len(output.splitlines())
    assert strip_code(output) == output


def test_typing_call_removal_skips_type_argument_but_keeps_value_effect() -> None:
    source = """\
from typing import assert_type
events = []
def value():
    events.append('value')
    return 7
def type_expression():
    events.append('type')
    return int
result = assert_type(value(), type_expression())
"""
    namespace: dict[str, Any] = {}
    exec(strip_code(source), namespace)
    assert namespace["result"] == 7
    assert namespace["events"] == ["value"]


@pytest.mark.parametrize("operation", ["cast", "assert_type"])
def test_unsupported_shapes_and_multiline_are_not_rewritten(operation: str) -> None:
    source = f"""\
from typing import {operation}
a = {operation}(*args)
b = {operation}(value=1, typ=int)
c = {operation}(1)
d = {operation}(
    1,
    int,
)
"""
    assert strip_code(source) == source


@pytest.mark.parametrize("operation", ["cast", "assert_type"])
def test_unrelated_or_locally_shadowed_functions_are_not_rewritten(
    operation: str,
) -> None:
    source = f"""\
from typing import {operation}
def f({operation}):
    return {operation}(1, 2)
"""
    assert strip_code(source) == source


@pytest.mark.parametrize(
    "operation,arguments",
    [("cast", 'str, "not a docstring"'), ("assert_type", '"not a docstring", str')],
)
def test_standalone_typing_call_does_not_create_docstring(
    operation: str, arguments: str
) -> None:
    source = f"""\
from typing import {operation}
def f():
    {operation}({arguments})
    return 1
"""
    namespace: dict[str, Any] = {}
    exec(strip_code(source), namespace)
    assert namespace["f"].__doc__ is None
    assert namespace["f"]() == 1


def test_standalone_string_typing_call_does_not_create_class_docstring() -> None:
    source = (
        "from typing import assert_type\nclass C:\n"
        '    assert_type("not a docstring", str)\n'
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["C"].__doc__ is None


def test_value_exception_keeps_its_line() -> None:
    source = (
        "from typing import assert_type\ndef f():\n    return assert_type(1 / 0, int)\n"
    )
    namespace: dict[str, Any] = {}
    exec(compile(strip_code(source), "example.py", "exec"), namespace)
    with pytest.raises(ZeroDivisionError) as error:
        namespace["f"]()
    traceback = error.value.__traceback__
    assert traceback is not None and traceback.tb_next is not None
    assert traceback.tb_next.tb_lineno == 3


def test_cast_and_assert_type_options_are_independent() -> None:
    source = """\
from typing import cast, assert_type
a = cast(int, 1)
b = assert_type(2, int)
"""
    keep_cast = strip_code(source, options=StripOptions(casts=False))
    assert "a = cast(int, 1)\n" in keep_cast
    assert "b = (2)  # pycodestrip:" in keep_cast
    keep_assert_type = strip_code(source, options=StripOptions(assert_types=False))
    assert "a = (1)  # pycodestrip:" in keep_assert_type
    assert "b = assert_type(2, int)\n" in keep_assert_type


def test_cli_can_keep_assert_type_calls(tmp_path: Path) -> None:
    from pycodestrip.adapters.cli import main

    path = tmp_path / "example.py"
    source = "from typing import assert_type\nx = assert_type(1, int)\n"
    path.write_text(source)
    assert main(["--keep-assert-types", "--check", str(path)]) == 0
    assert path.read_text() == source
