"""Check tracebacks from actual Python files before and after the CLI runs."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "tracebacks"

# Run in a fresh interpreter so linecache reads each version from disk.
TRACEBACK_RUNNER = r"""
import json
from pathlib import Path
import runpy
import sys
import traceback

path = Path(sys.argv[1]).resolve()
try:
    runpy.run_path(str(path), run_name="__main__")
except Exception as error:
    frames = [
        {"name": frame.name, "line": frame.lineno, "source": frame.line}
        for frame in traceback.extract_tb(error.__traceback__)
        if Path(frame.filename).resolve() == path
    ]
    print(json.dumps({
        "type": type(error).__name__, "message": str(error), "frames": frames,
    }))
else:
    raise AssertionError("Expected the script to raise an exception")
"""


def capture_traceback(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [sys.executable, "-c", TRACEBACK_RUNNER, str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return cast(dict[str, Any], json.loads(result.stdout))


@pytest.mark.parametrize(
    ("case", "error_type", "frames", "line_ending", "final_newline"),
    [
        (
            "nested",
            "ZeroDivisionError",
            [("<module>", 21), ("outer", 18), ("inner", 13)],
            "\n",
            True,
        ),
        (
            "nested",
            "ZeroDivisionError",
            [("<module>", 21), ("outer", 18), ("inner", 13)],
            "\r\n",
            False,
        ),
        (
            "constants",
            "ZeroDivisionError",
            [("<module>", 9), ("calculate", 6)],
            "\n",
            True,
        ),
        ("elif", "ValueError", [("<module>", 7)], "\n", True),
        (
            "semicolon",
            "ZeroDivisionError",
            [("<module>", 5), ("calculate", 2)],
            "\n",
            True,
        ),
        (
            "multiline_cast",
            "ZeroDivisionError",
            [("<module>", 12), ("calculate", 8)],
            "\n",
            True,
        ),
    ],
    ids=[
        "nested",
        "nested-crlf-no-final-newline",
        "constants",
        "elif",
        "semicolon",
        "multiline-cast",
    ],
)
def test_cli_preserves_traceback_frames_and_displayed_source(
    tmp_path: Path,
    case: str,
    error_type: str,
    frames: list[tuple[str, int]],
    line_ending: str,
    final_newline: bool,
) -> None:
    original = (FIXTURES / "input" / f"{case}.py").read_text(encoding="utf-8")
    expected = (FIXTURES / "expected" / f"{case}.py").read_text(encoding="utf-8")
    if not final_newline:
        original = original.removesuffix("\n")
        expected = expected.removesuffix("\n")
    original_bytes = original.replace("\n", line_ending).encode("utf-8")
    expected_bytes = expected.replace("\n", line_ending).encode("utf-8")
    source_path = tmp_path / "original.py"
    output_path = tmp_path / "transformed.py"
    source_path.write_bytes(original_bytes)
    output_path.write_bytes(original_bytes)

    cli = subprocess.run(
        [sys.executable, "-m", "pycodestrip", "--write", str(output_path)],
        capture_output=True,
        text=True,
    )
    assert cli.returncode == 0, cli.stderr
    assert output_path.read_bytes() == expected_bytes
    assert output_path.read_bytes() != source_path.read_bytes()

    before = capture_traceback(source_path)
    after = capture_traceback(output_path)
    assert before["type"] == after["type"] == error_type
    assert before["message"] == after["message"]
    assert [(frame["name"], frame["line"]) for frame in before["frames"]] == frames
    assert [(frame["name"], frame["line"]) for frame in after["frames"]] == frames
    for frame in after["frames"]:
        assert frame["source"] == expected.splitlines()[frame["line"] - 1].strip()
