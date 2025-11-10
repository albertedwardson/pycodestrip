from typing import Any

import pytest

from pycodestrip import StripOptions, strip_code


def test_removed_loop_statements_have_no_extra_bytecode_and_keep_traceback_line() -> (
    None
):
    source = """\
def calculate(n):
    total = 0
    for i in range(n):
        assert i >= 0
        debug(i)
        total += i
    return total / 0
"""
    baseline = """\
def calculate(n):
    total = 0
    for i in range(n):
        # removed assertion
        # removed debug call
        total += i
    return total / 0
"""
    transformed = strip_code(source, options=StripOptions(function_names=("debug",)))
    actual: dict[str, Any] = {}
    expected: dict[str, Any] = {}
    exec(compile(transformed, "example.py", "exec"), actual)
    exec(compile(baseline, "example.py", "exec"), expected)
    assert (
        actual["calculate"].__code__.co_code == expected["calculate"].__code__.co_code
    )
    with pytest.raises(ZeroDivisionError) as error:
        actual["calculate"](2)
    traceback = error.value.__traceback__
    assert traceback is not None and traceback.tb_next is not None
    assert traceback.tb_next.tb_lineno == 7
    assert len(transformed.splitlines()) == len(source.splitlines())
    assert (
        strip_code(transformed, options=StripOptions(function_names=("debug",)))
        == transformed
    )


def test_removing_statements_keeps_required_suites_and_does_not_create_docstrings() -> (
    None
):
    source = """\
assert True
"not a module docstring"
class Example:
    assert True
    "not a class docstring"
    def f(self):
        assert True
        "not a function docstring"
        if True:
            assert True
            assert True
"""
    result: dict[str, Any] = {}
    output = strip_code(source, options=StripOptions(conditions=False))
    exec(output, result)
    assert result.get("__doc__") is None
    assert result["Example"].__doc__ is None
    assert result["Example"].f.__doc__ is None
    assert result["Example"]().f() is None
    assert len(output.splitlines()) == len(source.splitlines())


def test_multiline_and_semicolon_removals_preserve_neighboring_code() -> None:
    source = """\
def f(events):
    assert (
        True
    )
    assert True; events.append('kept')
    return events
"""
    output = strip_code(source)
    result: dict[str, Any] = {}
    exec(output, result)
    assert result["f"]([]) == ["kept"]
    assert len(output.splitlines()) == len(source.splitlines())
    assert "pass  # pycodestrip:     assert (" not in output


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_removed_statements_keep_line_endings_without_final_newline(
    ending: str,
) -> None:
    source = ending.join(
        ("def f(value):", "    assert value > 0", "    return value * 2")
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["f"](3) == 6
    assert [line.endswith(ending) for line in output.splitlines(keepends=True)] == [
        True,
        True,
        False,
    ]
    assert len(output.splitlines()) == len(source.splitlines())
