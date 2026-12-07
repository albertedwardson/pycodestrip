import ast
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from pycodestrip import StripOptions, strip_code

FIXTURES = Path(__file__).parent / "fixtures"


def read_fixture(category: str, name: str, *, expected: bool = False) -> str:
    directory = "expected" if expected else "input"
    return (FIXTURES / category / directory / f"{name}.py").read_text(encoding="utf-8")


def run_cli(*args: str | Path) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "pycodestrip", *map(str, args)], capture_output=True
    )


@pytest.mark.parametrize(
    "source_path",
    sorted(FIXTURES.glob("*/input/*.py")),
    ids=lambda path: f"{path.parent.parent.name}/{path.stem}",
)
def test_reference_files(source_path: Path) -> None:
    source = source_path.read_text(encoding="utf-8")
    expected = read_fixture(
        source_path.parent.parent.name, source_path.stem, expected=True
    )
    options = StripOptions(logger_names=("logger",))

    output = strip_code(source, filename=source_path.name, options=options)

    assert output == expected
    assert len(output.splitlines()) == len(source.splitlines())
    assert strip_code(output, options=options) == output
    compile(output, source_path.name, "exec")


def test_casts_are_recursive_and_preserve_precedence() -> None:
    output = strip_code(read_fixture("typing", "casts"))
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 9


def test_annotations_preserved_and_options_disable_transforms() -> None:
    source = read_fixture("typing", "annotations")
    assert (
        strip_code(source, options=StripOptions(asserts=False, casts=False)) == source
    )


def test_invalid_syntax_reports_filename() -> None:
    with pytest.raises(SyntaxError) as error:
        strip_code("def broken(:\n", filename="broken.py")
    assert error.value.filename == "broken.py"


def test_check_write_encoding_newlines_and_idempotence(tmp_path: Path) -> None:
    path = tmp_path / "example.py"
    original = b"# coding: latin-1\r\nname = 'caf\xe9'\r\nassert name\r\n"
    path.write_bytes(original)
    check = run_cli("--check", path)
    assert check.returncode == 1, check.stderr
    assert path.read_bytes() == original
    write = run_cli("--write", path)
    assert write.returncode == 0, write.stderr
    assert path.read_bytes() == (
        b"# coding: latin-1\r\nname = 'caf\xe9'\r\n# pycodestrip: assert name\r\n"
    )
    assert run_cli("--check", path).returncode == 0


def test_preflight_failure_does_not_write_any_files(tmp_path: Path) -> None:
    valid = tmp_path / "a.py"
    invalid = tmp_path / "b.py"
    valid.write_text("assert False\n")
    invalid.write_text("def bad(:\n")
    result = run_cli("--write", tmp_path)
    assert result.returncode == 2
    assert valid.read_text() == "assert False\n"


def test_skips_hidden_and_symlinked_files(tmp_path: Path) -> None:
    hidden = tmp_path / ".venv"
    hidden.mkdir()
    (hidden / "ignored.py").write_text("assert False\n")
    (tmp_path / "kept.py").write_text("value = 1\n")
    os.symlink(hidden / "ignored.py", tmp_path / "linked.py")
    assert run_cli("--check", tmp_path).returncode == 0


def test_preview_leaves_input_untouched(tmp_path: Path) -> None:
    path = tmp_path / "example.py"
    path.write_text("assert False\nvalue = 1\n")
    result = run_cli(path)
    assert result.returncode == 0, result.stderr
    assert result.stdout == b"# pycodestrip: assert False\nvalue = 1\n"
    assert path.read_text() == "assert False\nvalue = 1\n"


def test_multiline_assert_preserves_traceback() -> None:
    output = strip_code(
        read_fixture("assertions", "multiline_assert"), filename="example.py"
    )
    with pytest.raises(ValueError) as error:
        exec(compile(output, "example.py", "exec"), {})
    traceback = error.value.__traceback__
    assert traceback is not None
    while traceback.tb_next:
        traceback = traceback.tb_next
    assert traceback.tb_lineno == 5
    assert traceback.tb_frame.f_code.co_filename == "example.py"


def test_semicolon_statements_remain_executable() -> None:
    output = strip_code(read_fixture("syntax", "semicolons"))
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 42


def test_multiline_debug_call_does_not_run() -> None:
    output = strip_code(read_fixture("logging", "multiline_logging"))
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 42


def test_trailing_comments_are_not_duplicated_in_annotations() -> None:
    source = (
        "from typing import cast\r\n"
        "value = cast(str, '# existing')  # existing\r\n"
        "assert value  # noqa: S101"
    )
    expected = (
        "from typing import cast\r\n"
        "value = ('# existing')  # existing  # pycodestrip: "
        "value = cast(str, '# existing')\r\n"
        "pass  # noqa: S101  # pycodestrip: assert value"
    )

    output = strip_code(source)

    assert output == expected
    assert strip_code(output) == output
    compile(output, "example.py", "exec")


def test_condition_rewrites_do_not_duplicate_trailing_comments() -> None:
    source = "if flag:\n    pass\nelif True:  # branch\n    value = '# body'  # body\n"
    expected = (
        "if flag:\n"
        "    pass\n"
        "else:  # branch  # pycodestrip: elif True:\n"
        "    value = '# body'  # body\n"
    )
    assert strip_code(source) == expected

    source = "if True:\n    value = '# body'  # body\n"
    expected = (
        "pass  # pycodestrip: if True:\n"
        "value = '# body'  # body  # pycodestrip:     value = '# body'\n"
    )
    output = strip_code(source)
    assert output == expected
    assert strip_code(output) == output

    source = "if False:\n    pass\nelif flag:  # branch\n    pass\n"
    output = strip_code(source)
    assert "if flag:  # branch  # pycodestrip: elif flag:\n" in output
    assert strip_code(output) == output


def test_configured_function_patterns_strip_only_matching_standalone_calls() -> None:
    source = """\
events = []
def print_debug(value):
    events.append(value)
def print_info(value):
    events.append(value)
class Logger:
    def debug_trace(self, value):
        events.append(value)
logger = Logger()
print_debug(events.append("argument"))
logger.debug_trace(
    "trace",
)
print_info("kept")
result = print_debug("nested")
"""
    options = StripOptions(
        function_names=("print_debug", "logger.debug_*"), debug_logs=False
    )
    output = strip_code(source, options=options)
    namespace: dict[str, Any] = {}
    exec(output, namespace)

    assert namespace["events"] == ["kept", "nested"]
    assert len(output.splitlines()) == len(source.splitlines())
    assert strip_code(output, options=options) == output


def test_cli_configured_function_patterns_and_logger_compatibility(
    tmp_path: Path,
) -> None:
    path = tmp_path / "example.py"
    path.write_text('print_debug("one")\nlog.debug("two")\nprint_info("three")\n')
    result = run_cli("--function", "print_*", "--logger", "log", path)

    assert result.returncode == 0, result.stderr
    assert b'# pycodestrip: print_debug("one")' in result.stdout
    assert b'# pycodestrip: log.debug("two")' in result.stdout
    assert b'# pycodestrip: print_info("three")' in result.stdout


def test_literal_conditions_preserve_behavior_and_scope() -> None:
    source = read_fixture("conditions", "conditions")
    original: dict[str, Any] = {}
    transformed: dict[str, Any] = {}
    exec(source, original)
    exec(strip_code(source), transformed)
    assert (
        transformed["events"]
        == original["events"]
        == [
            "true",
            "false",
            "not zero",
            "inline",
            "elif stays",
        ]
    )


def test_local_constants_preserve_results_and_dynamic_access() -> None:
    source = read_fixture("constants", "constants")
    original: dict[str, Any] = {}
    transformed: dict[str, Any] = {}
    exec(source, original)
    exec(strip_code(source), transformed)
    for name in ("compute", "reassigned", "identity", "dynamic"):
        assert transformed[name]() == original[name]()


def test_dead_bindings_keep_local_scope_and_unbound_error() -> None:
    source = (
        "value = 42\ndef f():\n    if False:\n        value = 1\n    return value\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    with pytest.raises(UnboundLocalError):
        namespace["f"]()
    assert "if False:" in output


def test_condition_with_side_effect_is_not_simplified() -> None:
    source = (
        "events = []\n"
        "def touch():\n"
        "    events.append('called')\n"
        "if (touch(),):\n"
        "    events.append('body')\n"
    )
    result: dict[str, Any] = {}
    output = strip_code(source)
    exec(output, result)
    assert result["events"] == ["called", "body"]
    assert "if (touch(),):" in output


def test_rebinding_deletion_closures_and_module_globals_are_not_inlined() -> None:
    source = (
        "LIMIT = 8\n"
        "def global_value():\n"
        "    return LIMIT + 1\n"
        "def deleted():\n"
        "    LOCAL = 8\n"
        "    del LOCAL\n"
        "    return LOCAL + 1\n"
        "def closure():\n"
        "    LOCAL = 8\n"
        "    def change():\n"
        "        nonlocal LOCAL\n"
        "        LOCAL = 3\n"
        "    change()\n"
        "    return LOCAL + 1\n"
    )
    output = strip_code(source)
    assert output == source
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    namespace["LIMIT"] = 20
    assert namespace["global_value"]() == 21
    assert namespace["closure"]() == 4
    with pytest.raises(UnboundLocalError):
        namespace["deleted"]()


def test_new_transformations_can_be_disabled() -> None:
    source = "def f():\n    FLAG = True\n    if FLAG:\n        return 1\n"
    output = strip_code(source, options=StripOptions(conditions=False, constants=False))
    assert output == source


def test_cli_can_disable_condition_and_constant_transformations(tmp_path: Path) -> None:
    path = tmp_path / "example.py"
    source = "def f():\n    FLAG = True\n    if FLAG:\n        return 1\n"
    path.write_text(source)
    result = run_cli("--keep-conditions", "--keep-constants", path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.decode() == source


def test_cast_and_constant_inlining_complete_in_one_run() -> None:
    source = (
        "from typing import cast\ndef f():\n"
        "    LIMIT = 2000\n    return cast(int, LIMIT + 1)\n"
    )
    # A call in the function is a barrier for local constant inlining.
    # Once the cast is stripped, the remaining constant use can be inlined.
    output = strip_code(source)
    assert "return ((2000) + 1)" in output
    assert strip_code(output) == output
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["f"]() == 2001


def test_inlining_preserves_debug_fstring_source_text() -> None:
    source = 'def f():\n    FLAG = True\n    return f"{(1 if FLAG else 0)=}"\n'
    output = strip_code(source)
    original: dict[str, Any] = {}
    transformed: dict[str, Any] = {}
    exec(source, original)
    exec(output, transformed)
    assert transformed["f"]() == original["f"]()
    assert output == source


def test_multiline_fstring_retains_typing_call_and_value() -> None:
    source = (
        "from typing import cast\n"
        "value = 3\n"
        'result = f"""head\n'
        "{cast(int, value)}\n"
        'tail"""\n'
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == "head\n3\ntail"
    assert "{cast(int, value)}" in output


@pytest.mark.parametrize("condition", ["0", "[]", "None", "not 1", "False or 0"])
def test_falsy_literal_conditions_skip_dead_side_effects(condition: str) -> None:
    source = (
        f"events = []\nif {condition}:\n    events.append('dead')\n"
        "else:\n    events.append('live')\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["events"] == ["live"]
    assert "if " + condition not in output.split("# pycodestrip:")[0]
    assert len(output.splitlines()) == len(source.splitlines())


def test_unwrapping_preserves_traceback_line() -> None:
    source = (
        "def f():\n    if True:\n        value = 2\n    raise ValueError(value)\nf()\n"
    )
    output = strip_code(source, filename="branch.py")
    with pytest.raises(ValueError) as error:
        exec(compile(output, "branch.py", "exec"), {})
    traceback = error.value.__traceback__
    assert traceback is not None
    while traceback.tb_next:
        traceback = traceback.tb_next
    assert traceback.tb_lineno == 4
    assert traceback.tb_frame.f_code.co_filename == "branch.py"


def test_use_before_constant_assignment_keeps_unbound_error() -> None:
    source = "def f():\n    if FLAG:\n        return 1\n    FLAG = True\n"
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    with pytest.raises(UnboundLocalError):
        namespace["f"]()


def test_elif_chain_preserves_results_and_only_runs_reachable_conditions() -> None:
    source = read_fixture("conditions", "elif_chains")
    output = strip_code(source)
    original: dict[str, Any] = {}
    transformed: dict[str, Any] = {}
    exec(source, original)
    exec(output, transformed)
    assert transformed["events"] == original["events"] == ["fallback", "selected"]
    assert not any(isinstance(node, ast.If) for node in ast.walk(ast.parse(output)))
    assert "# pycodestrip: elif flag:" in output


def test_elif_dynamic_condition_runs_once_when_reached() -> None:
    source = (
        "events = []\n"
        "def check():\n"
        "    events.append('check')\n"
        "    return True\n"
        "if False:\n"
        "    events.append('dead')\n"
        "elif check():\n"
        "    events.append('live')\n"
        "elif True:\n"
        "    events.append('fallback')\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["events"] == ["check", "live"]
    assert "if check():" in output
    assert "else:  # pycodestrip: elif True:" in output


def test_elif_dead_assignments_preserve_function_local_scope() -> None:
    source = (
        "value = 42\n"
        "def f():\n"
        "    if False:\n"
        "        value = 1\n"
        "    elif True:\n"
        "        pass\n"
        "    return value\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    with pytest.raises(UnboundLocalError):
        namespace["f"]()
    assert "elif True:" in output


def test_elif_dead_condition_binding_preserves_function_scope() -> None:
    source = (
        "value = 42\n"
        "def f():\n"
        "    if True:\n"
        "        pass\n"
        "    elif (value := 1):\n"
        "        pass\n"
        "    return value\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    with pytest.raises(UnboundLocalError):
        namespace["f"]()
    assert "elif (value := 1):" in output


def test_elif_dead_yield_preserves_generator_function() -> None:
    source = "def f():\n    if True:\n        pass\n    elif (yield 1):\n        pass\n"
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert list(namespace["f"]()) == []
    assert "yield 1" in output


def test_module_global_directive_keeps_exec_binding_behavior() -> None:
    source = "if False:\n    global value\nelif True:\n    pass\nvalue = 5\n"
    output = strip_code(source)
    global_namespace: dict[str, Any] = {}
    local_namespace: dict[str, Any] = {}
    exec(output, global_namespace, local_namespace)
    assert global_namespace["value"] == 5
    assert "value" not in local_namespace


@pytest.mark.parametrize(
    "first,second", [(False, False), (False, True), (True, False), (True, True)]
)
def test_mixed_elif_chain_preserves_short_circuiting(first: bool, second: bool) -> None:
    source = (
        "def choose(first, second, events):\n"
        "    def check(name, value):\n"
        "        events.append(name)\n"
        "        return value\n"
        "    if False:\n"
        "        events.append('dead')\n"
        "    elif check('first', first):\n"
        "        events.append('first body')\n"
        "    elif False:\n"
        "        events.append('dead')\n"
        "    elif check('second', second):\n"
        "        events.append('second body')\n"
        "    elif True:\n"
        "        events.append('fallback')\n"
        "    else:\n"
        "        events.append('dead')\n"
    )
    original: dict[str, Any] = {}
    transformed: dict[str, Any] = {}
    exec(source, original)
    exec(strip_code(source), transformed)
    original_events: list[str] = []
    transformed_events: list[str] = []
    original["choose"](first, second, original_events)
    transformed["choose"](first, second, transformed_events)
    assert transformed_events == original_events


def test_unwrapped_elif_preserves_traceback_line() -> None:
    source = (
        "def f():\n"
        "    if False:\n"
        "        pass\n"
        "    elif True:\n"
        "        raise ValueError('failed')\n"
        "f()\n"
    )
    output = strip_code(source, filename="elif_example.py")
    with pytest.raises(ValueError) as error:
        exec(compile(output, "elif_example.py", "exec"), {})
    traceback = error.value.__traceback__
    assert traceback is not None
    while traceback.tb_next:
        traceback = traceback.tb_next
    assert traceback.tb_lineno == 5
    assert traceback.tb_frame.f_code.co_filename == "elif_example.py"


@pytest.mark.skipif(
    sys.version_info < (3, 12), reason="type aliases require Python 3.12"
)
def test_elif_dead_type_alias_keeps_function_local_binding() -> None:
    source = (
        "value = 42\n"
        "def f():\n"
        "    if False:\n"
        "        type value = int\n"
        "    elif True:\n"
        "        pass\n"
        "    return value\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    with pytest.raises(UnboundLocalError):
        namespace["f"]()


def test_module_reassignment_uses_latest_value() -> None:
    source = (
        "flag = False\nflag = True\nif flag:\n    result = 'true'\n"
        "else:\n    result = 'false'\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == "true"
    assert not any(isinstance(node, ast.If) for node in ast.walk(ast.parse(output)))


def test_module_call_blocks_inlining_after_flag_assignment() -> None:
    source = (
        "def enable():\n"
        "    global flag\n"
        "    flag = True\n"
        "flag = False\n"
        "enable()\n"
        "if flag:\n"
        "    result = 'true'\n"
        "else:\n"
        "    result = 'false'\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == "true"
    assert "if flag:" in output


def test_prior_dynamic_elif_condition_blocks_module_inlining() -> None:
    source = (
        "def enable():\n"
        "    global flag\n"
        "    flag = True\n"
        "    return False\n"
        "flag = False\n"
        "if enable():\n"
        "    result = 'first'\n"
        "elif flag:\n"
        "    result = 'enabled'\n"
        "else:\n"
        "    result = 'disabled'\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == "enabled"
    assert "elif flag:" in output


def test_deletion_and_dynamic_assignment_block_module_inlining() -> None:
    source = "flag = False\ndel flag\nif flag:\n    result = 1\n"
    namespace: dict[str, Any] = {}
    output = strip_code(source)
    with pytest.raises(NameError):
        exec(output, namespace)
    assert "if flag:" in output

    source = "flag = False\nflag = object()\nif flag:\n    result = 1\n"
    output = strip_code(source)
    assert "if flag:" in output
    namespace = {}
    exec(output, namespace)
    assert namespace["result"] == 1


def test_module_variable_inlining_does_not_cross_function_boundary() -> None:
    source = "flag = False\ndef f():\n    if flag:\n        return 1\n    return 0\n"
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    namespace["flag"] = True
    assert namespace["f"]() == 1
    assert "if flag:" in output


def test_independent_options_control_module_inlining_and_conditions() -> None:
    source = "flag = False\nif flag:\n    print('never')\n"
    no_constants = strip_code(source, options=StripOptions(constants=False))
    assert "if flag:" in no_constants
    no_conditions = strip_code(source, options=StripOptions(conditions=False))
    assert "if (False):" in no_conditions
    assert "print('never')" in no_conditions


def test_stripped_debug_call_allows_later_module_inlining() -> None:
    source = (
        "import logging\n"
        "flag = False\n"
        "logging.debug('test')\n"
        "if flag:\n"
        "    print('never')\n"
        "else:\n"
        "    result = 2\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 2
    assert not any(isinstance(node, ast.If) for node in ast.walk(ast.parse(output)))
    assert strip_code(output) == output
    kept = strip_code(source, options=StripOptions(debug_logs=False))
    assert "if flag:" in kept


def test_module_literal_propagates_past_other_literal_assignments_and_not() -> None:
    source = "flag = False\nother = [1, 2]\nif not flag:\n    result = other[0]\n"
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["result"] == 1
    assert not any(isinstance(node, ast.If) for node in ast.walk(ast.parse(output)))
    assert "# pycodestrip: if not flag:" in output


def test_module_inlining_preserves_traceback_line() -> None:
    source = "flag = True\nif flag:\n    raise ValueError('failed')\n"
    output = strip_code(source, filename="module_flag.py")
    with pytest.raises(ValueError) as error:
        exec(compile(output, "module_flag.py", "exec"), {})
    traceback = error.value.__traceback__
    assert traceback is not None
    while traceback.tb_next:
        traceback = traceback.tb_next
    assert traceback.tb_lineno == 3
    assert traceback.tb_frame.f_code.co_filename == "module_flag.py"
    assert len(source.splitlines()) == len(output.splitlines())


def test_unused_local_literal_is_removed_but_kept_as_comment() -> None:
    source = "def f():\n    UNUSED = (1, 2)\n    return 42\n"
    output = strip_code(source)
    assert "    # pycodestrip:     UNUSED = (1, 2)" in output
    assert len(output.splitlines()) == len(source.splitlines())
    assert strip_code(output) == output
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["f"]() == 42


def test_unbound_read_before_local_assignment_keeps_local_binding() -> None:
    source = "VALUE = 5\ndef f():\n    return VALUE\n    VALUE = 1\n"
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    with pytest.raises(UnboundLocalError):
        namespace["f"]()
    assert "    VALUE = 1" in output


def test_unused_literal_assignment_remains_visible_to_locals() -> None:
    source = "def f():\n    UNUSED = 42\n    return locals()['UNUSED']\n"
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["f"]() == 42
    assert "    UNUSED = 42" in output


def test_unused_local_survives_dynamic_truth_test_observation() -> None:
    source = (
        "def f(observer):\n"
        "    UNUSED = 42\n"
        "    if observer:\n"
        "        return 1\n"
        "    return 0\n"
    )
    output = strip_code(source)
    assert "    UNUSED = 42" in output
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    seen = []

    class Observer:
        def __bool__(self) -> bool:
            seen.append(sys._getframe(1).f_locals["UNUSED"])
            return True

    assert namespace["f"](Observer()) == 1
    assert seen == [42]


def test_unused_reassigned_and_module_constants_are_preserved() -> None:
    source = "EXPORTED = 1\ndef f():\n    VALUE = 1\n    VALUE = 2\n    return 3\n"
    output = strip_code(source)
    assert output == source
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["EXPORTED"] == 1
    assert namespace["f"]() == 3


def test_unused_assignment_removal_can_be_disabled() -> None:
    source = "def f():\n    UNUSED = 42\n    return 1\n"
    assert strip_code(source, options=StripOptions(constants=False)) == source


def test_removing_debug_use_enables_unused_assignment_cleanup() -> None:
    source = (
        "import logging\n"
        "def f():\n"
        "    LIMIT = 42\n"
        "    logging.debug('%s', LIMIT)\n"
        "    return 7\n"
    )
    output = strip_code(source)
    assert "    # pycodestrip:     LIMIT = 42" in output
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["f"]() == 7
    kept = strip_code(source, options=StripOptions(debug_logs=False))
    assert "    LIMIT = 42" in kept


def test_unused_assignment_cleanup_preserves_traceback_line() -> None:
    source = "def f():\n    UNUSED = 42\n    return 1 / 0\nf()\n"
    output = strip_code(source, filename="unused.py")
    with pytest.raises(ZeroDivisionError) as error:
        exec(compile(output, "unused.py", "exec"), {})
    traceback = error.value.__traceback__
    assert traceback is not None
    while traceback.tb_next:
        traceback = traceback.tb_next
    assert traceback.tb_lineno == 3
    assert traceback.tb_frame.f_code.co_filename == "unused.py"


def test_unused_local_cleanup_preserves_function_docstring() -> None:
    source = (
        'def f():\n    """Useful documentation."""\n    UNUSED = 42\n    return 1\n'
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["f"].__doc__ == "Useful documentation."
    assert namespace["f"]() == 1
    assert "    # pycodestrip:     UNUSED = 42" in output


def test_closure_keeps_captured_local_constant() -> None:
    source = (
        "def outer():\n    VALUE = 42\n    def inner():\n"
        "        return VALUE\n    return inner\n"
    )
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["outer"]()() == 42
    assert "    VALUE = 42" in output
