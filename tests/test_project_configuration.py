"""Project configuration applies consistently across transformation adapters."""

from __future__ import annotations

import codecs
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from pycodestrip import StripOptions, load_options, register_codec, strip_code
from pycodestrip.adapters.cli import main


def _config(root: Path, contents: str) -> Path:
    project = root / "pyproject.toml"
    project.write_text(contents, encoding="utf-8")
    return project


def test_load_options_and_explicit_source_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert load_options() == StripOptions()
    project = _config(
        tmp_path,
        '[tool.pycodestrip]\nasserts = false\nlogger_names = ["logger"]\n'
        "[tool.pycodestrip.build]\nasserts = true\n",
    )
    options = load_options(project)
    assert not options.asserts
    assert options.logger_names == ("logger",)
    assert strip_code("assert False\n", options=options) == "assert False\n"
    with pytest.raises(FileNotFoundError):
        load_options(tmp_path / "missing.toml")


@pytest.mark.parametrize(
    "entry", ['asserts = "false"', "logger_names = [1]", "not_an_option = true"]
)
def test_invalid_shared_options_fail(tmp_path: Path, entry: str) -> None:
    project = _config(tmp_path, f"[tool.pycodestrip]\n{entry}\n")
    with pytest.raises(ValueError, match="invalid pycodestrip option"):
        load_options(project)


def test_cli_uses_config_and_combines_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _config(
        tmp_path,
        '[tool.pycodestrip]\nasserts = false\nfunction_names = ["trace"]\n',
    )
    source = tmp_path / "sample.py"
    source.write_text("assert False\ntrace()\nextra()\n", encoding="utf-8")
    assert main(["--write", "--function", "extra", str(source)]) == 0
    result = source.read_text(encoding="utf-8")
    assert result.startswith("assert False\n")
    assert "# pycodestrip: trace()" in result
    assert "# pycodestrip: extra()" in result


def test_cli_config_path_and_keep_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _config(tmp_path, "[tool.pycodestrip]\nasserts = false\n")
    other = tmp_path / "other.toml"
    other.write_text("[tool.pycodestrip]\nasserts = true\n", encoding="utf-8")
    source = tmp_path / "sample.py"
    source.write_text("assert False\n", encoding="utf-8")
    assert main(["--check", "--config", str(other), str(source)]) == 1
    assert main(["--check", "--config", str(other), "--keep-asserts", str(source)]) == 0


def test_cli_reports_missing_explicit_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "sample.py"
    source.write_text("assert False\n", encoding="utf-8")
    assert main(["--check", "--config", "missing.toml", str(source)]) == 2
    assert "missing.toml" in capsys.readouterr().err


def test_runtime_explicit_options_and_rules_override_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _config(tmp_path, "[tool.pycodestrip]\nasserts = false\n")
    source = tmp_path / "sample.py"
    source.write_text(
        "from pycodestrip import StripOptions, pycodestrip\n"
        "@pycodestrip\ndef configured():\n    assert False\n"
        "@pycodestrip(options=StripOptions())\ndef explicit():\n    assert False\n"
        "@pycodestrip(rules=())\ndef custom():\n    assert False\n",
        encoding="utf-8",
    )
    namespace: dict[str, Any] = {}
    exec(compile(source.read_bytes(), str(source), "exec"), namespace)
    with pytest.raises(AssertionError):
        namespace["configured"]()
    assert namespace["explicit"]() is None
    with pytest.raises(AssertionError):
        namespace["custom"]()


def test_codec_uses_config_at_decode_time(tmp_path: Path) -> None:
    project = _config(tmp_path, "[tool.pycodestrip]\nasserts = false\n")
    (tmp_path / "sample.py").write_text(
        "# coding: pycodestrip\ndef check():\n    assert False\n", encoding="utf-8"
    )
    command = [
        sys.executable,
        "-B",
        "-c",
        (
            "from pycodestrip import register_codec; register_codec(); "
            "import sample; sample.check()"
        ),
    ]
    first = subprocess.run(command, cwd=tmp_path, capture_output=True, check=False)
    assert first.returncode != 0
    assert b"AssertionError" in first.stderr
    project.write_text("[tool.pycodestrip]\nasserts = true\n", encoding="utf-8")
    subprocess.run(command, cwd=tmp_path, capture_output=True, check=True)


def test_codec_tracks_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _config(first, "[tool.pycodestrip]\nasserts = false\n")
    _config(second, "[tool.pycodestrip]\nasserts = true\n")
    register_codec()
    monkeypatch.chdir(first)
    assert codecs.decode(b"assert False\n", "pycodestrip") == "assert False\n"
    monkeypatch.chdir(second)
    assert codecs.decode(b"assert False\n", "pycodestrip").startswith("# pycodestrip:")
