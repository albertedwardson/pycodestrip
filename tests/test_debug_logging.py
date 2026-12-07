from typing import Any

import pytest

from pycodestrip import StripOptions, strip_code


@pytest.mark.parametrize(
    "import_line,call",
    [
        ("import logging", 'logging.log(logging.DEBUG, "message")'),
        ("import logging as log", 'log.log(log.DEBUG, "message")'),
        (
            "from logging import log, DEBUG as DEBUG_LEVEL",
            'log(DEBUG_LEVEL, "message")',
        ),
        ("import logging", "logging.log(logging.DEBUG, *args)"),
        ("import logging", 'logging.getLogger("app").debug("message")'),
        (
            "from logging import getLogger as get_logger",
            'get_logger("app").debug("message")',
        ),
        ("import logging", 'logging.getLogger("app").log(logging.DEBUG, "message")'),
    ],
)
def test_imported_logging_debug_forms_are_removed(import_line: str, call: str) -> None:
    source = f"{import_line}\n{call}\n"
    output = strip_code(source)
    assert f"# pycodestrip: {call}" in output
    assert output != source
    assert strip_code(output) == output
    assert len(output.splitlines()) == len(source.splitlines())
    assert strip_code(source, options=StripOptions(debug_logs=False)) == source


def test_known_and_configured_loggers_remove_only_known_debug_levels() -> None:
    source = """\
import logging as log
from logging import DEBUG as D
logger = log.getLogger("app")
logger.debug("debug")
logger.log(log.DEBUG, "debug")
logger.log(level=D, msg="debug")
logger.log(10, "debug")
other.log(log.DEBUG, "other")
logger.log(log.INFO, "keep")
logger.log(level, "keep")
logger.info("keep")
"""
    output = strip_code(source)
    assert '# pycodestrip: logger.debug("debug")' in output
    assert '# pycodestrip: logger.log(log.DEBUG, "debug")' in output
    assert '# pycodestrip: logger.log(level=D, msg="debug")' in output
    assert '# pycodestrip: logger.log(10, "debug")' in output
    assert 'other.log(log.DEBUG, "other")\n' in output
    assert 'logger.log(log.INFO, "keep")\n' in output
    assert 'logger.log(level, "keep")\n' in output
    assert 'logger.info("keep")\n' in output
    configured = strip_code(source, options=StripOptions(logger_names=("other",)))
    assert '# pycodestrip: other.log(log.DEBUG, "other")' in configured


def test_unrelated_rebound_and_ambiguous_loggers_are_not_recognized() -> None:
    source = """\
import logging
from unrelated import getLogger
other = getLogger("app")
other.debug("keep")
other.log(logging.DEBUG, "keep")
logger = logging.getLogger("app")
logger = other
logger.log(logging.DEBUG, "keep")
def f(logging):
    logging.getLogger("app").debug("keep")
"""
    assert strip_code(source) == source


def test_builtin_name_is_not_mistaken_for_a_logger() -> None:
    source = 'len.debug("keep")\n'
    assert strip_code(source) == source


def test_local_logger_recognized_but_conditional_assignment_is_not() -> None:
    source = """\
import logging
def f():
    local = logging.getLogger("app")
    local.log(logging.DEBUG, "debug")
def g(flag):
    if flag:
        conditional = logging.getLogger("app")
    conditional.log(logging.DEBUG, "keep")
"""
    output = strip_code(source)
    assert '# pycodestrip:     local.log(logging.DEBUG, "debug")' in output
    assert 'conditional.log(logging.DEBUG, "keep")\n' in output


def test_value_context_and_ambiguous_level_calls_are_kept() -> None:
    source = """\
import logging
logger = logging.getLogger("app")
result = logger.log(logging.DEBUG, "keep")
logger.log(*args)
logger.log(logging.DEBUG, **kwargs)
"""
    assert strip_code(source) == source


def test_debug_guard_is_removed_without_losing_loop_lines_or_work() -> None:
    class Logger:
        def isEnabledFor(self, level: int) -> bool:
            raise AssertionError("guard should have been removed")

    source = """\
import logging
logger = logging.getLogger("app")
def calculate(n):
    total = 0
    for i in range(n):
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("%s", i)
        total += i
    return total
"""
    expected = """\
import logging
logger = logging.getLogger("app")
def calculate(n):
    total = 0
    for i in range(n):
        # removed guard
        # removed debug call
        total += i
    return total
"""
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    baseline: dict[str, Any] = {}
    exec(output, namespace)
    exec(expected, baseline)
    namespace["logger"] = Logger()
    assert namespace["calculate"](10) == 45
    assert (
        namespace["calculate"].__code__.co_code
        == baseline["calculate"].__code__.co_code
    )
    assert len(output.splitlines()) == len(source.splitlines())
    assert strip_code(output) == output
    assert strip_code(source, options=StripOptions(debug_logs=False)) == source


@pytest.mark.parametrize(
    "condition,body,tail",
    [
        ("logger.isEnabledFor(logging.DEBUG)", 'logger.debug("debug")\n    work()', ""),
        (
            "logger.isEnabledFor(logging.DEBUG)",
            'logger.debug("debug")',
            "\nelse:\n    work()",
        ),
        (
            "logger.isEnabledFor(logging.DEBUG)",
            'logger.debug("debug")',
            "\nelif work():\n    work()",
        ),
        ("logger.isEnabledFor(logging.INFO)", 'logger.debug("debug")', ""),
        ("logger.isEnabledFor(level)", 'logger.debug("debug")', ""),
        ("logger.isEnabledFor(logging.DEBUG) and work()", 'logger.debug("debug")', ""),
    ],
)
def test_guard_is_retained_when_its_condition_or_body_does_other_work(
    condition: str, body: str, tail: str
) -> None:
    source = (
        'import logging\nlogger = logging.getLogger("app")\n'
        f"if {condition}:\n    {body}{tail}\n"
    )
    output = strip_code(source)
    assert f"if {condition}:" in output
    if tail.startswith("\nelse:"):
        assert "else:" in output
    compile(output, "<test>", "exec")


def test_debug_guard_with_else_keeps_branch_behavior() -> None:
    source = """\
import logging
def choose(logger):
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug("debug")
    else:
        return "disabled"
    return "enabled"
"""
    output = strip_code(source, options=StripOptions(logger_names=("logger",)))
    namespace: dict[str, Any] = {}
    exec(output, namespace)

    class Logger:
        def __init__(self, enabled: bool) -> None:
            self.enabled = enabled

        def isEnabledFor(self, level: int) -> bool:
            return self.enabled

        def debug(self, *args: object) -> None:
            raise AssertionError("debug should have been stripped")

    assert namespace["choose"](Logger(False)) == "disabled"
    assert namespace["choose"](Logger(True)) == "enabled"


def test_guard_that_is_only_statement_in_suite_remains_valid() -> None:
    source = """\
import logging
logger = logging.getLogger("app")
def f():
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug("debug")
"""
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["f"]() is None
    assert len(output.splitlines()) == len(source.splitlines())


def test_removed_guard_does_not_create_a_docstring() -> None:
    source = """\
import logging
logger = logging.getLogger("app")
def f():
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug("debug")
    "not a docstring"
    return 1
"""
    namespace: dict[str, Any] = {}
    exec(strip_code(source), namespace)
    assert namespace["f"].__doc__ is None
    assert namespace["f"]() == 1


def test_removed_guard_preserves_crlf_and_missing_final_newline() -> None:
    source = (
        'import logging\r\nlogger = logging.getLogger("app")\r\n'
        'if logger.isEnabledFor(logging.DEBUG):\r\n    logger.debug("x")\r\nvalue = 1'
    )
    output = strip_code(source)
    assert output.count("\r\n") == source.count("\r\n")
    assert not output.endswith("\n")
    assert strip_code(output) == output
    namespace: dict[str, Any] = {}
    exec(output, namespace)
    assert namespace["value"] == 1


def test_multiline_debug_guard_keeps_later_traceback_line() -> None:
    source = """\
import logging as log
logger = log.getLogger("app")
def f():
    if logger.isEnabledFor(log.DEBUG):
        logger.log(
            log.DEBUG,
            "debug",
        )
    raise ValueError("failed")
"""
    output = strip_code(source)
    namespace: dict[str, Any] = {}
    exec(compile(output, "example.py", "exec"), namespace)
    with pytest.raises(ValueError) as error:
        namespace["f"]()
    traceback = error.value.__traceback__
    assert traceback is not None and traceback.tb_next is not None
    assert traceback.tb_next.tb_lineno == 9
    assert len(output.splitlines()) == len(source.splitlines())
