import codecs
import io
import os
import subprocess
import sys
import tokenize
from pathlib import Path

import pytest

from pycodestrip import register_codec


def test_codec_incremental_and_stream_decoding() -> None:
    register_codec()
    source = '# coding: pycodestrip\nassert False\nmessage = "Привет"\n'.encode()
    decoder = codecs.getincrementaldecoder("pycodestrip")()
    transformed = decoder.decode(source[:30]) + decoder.decode(source[30:], final=True)
    assert 'message = "Привет"' in transformed
    exec(transformed, {})
    reader = codecs.getreader("pycodestrip")(io.BytesIO(source))
    assert reader.readline() == "# coding: pycodestrip\n"
    exec(reader.read(), {})
    output = io.BytesIO()
    writer = codecs.getwriter("pycodestrip")(output)
    writer.write("Привет")
    assert output.getvalue() == "Привет".encode()
    with pytest.raises(UnicodeDecodeError):
        codecs.decode(b"\xff", "pycodestrip")


def test_codec_python_import_and_direct_script(tmp_path: Path) -> None:
    source = '# coding: pycodestrip\nassert False\nprint("Привет")\n'
    script = tmp_path / "sample.py"
    script.write_text(source, encoding="utf-8")
    repo = str(Path(__file__).resolve().parents[1])
    env = dict(os.environ, PYTHONPATH=repo)
    launcher = (
        "from pycodestrip import register_codec; register_codec(); "
        "import runpy, sys; runpy.run_path(sys.argv[1], run_name='__main__')"
    )
    result = subprocess.run(
        [sys.executable, "-c", launcher, str(script)],
        env=env,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "Привет\n"

    register_codec()
    with tokenize.open(script) as file:
        exec(file.read(), {})


def test_codec_registered_before_import_transforms_module(tmp_path: Path) -> None:
    module = tmp_path / "codec_sample.py"
    module.write_text(
        "# coding: pycodestrip\nassert False\nvalue = 42\n", encoding="utf-8"
    )
    repo = str(Path(__file__).resolve().parents[1])
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join((repo, str(tmp_path))),
        PYTHONDONTWRITEBYTECODE="1",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from pycodestrip import register_codec; register_codec(); "
                "import codec_sample; print(codec_sample.value)"
            ),
        ],
        env=env,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "42\n"
