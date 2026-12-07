"""Register a UTF-8 source codec that strips code as Python decodes it."""

from __future__ import annotations

import codecs
import io
from typing import TYPE_CHECKING, Protocol

from pycodestrip._compat import override

if TYPE_CHECKING:
    from _typeshed import ReadableBuffer

from .._pycodestrip.project_config import load_options
from ..bootstrap import strip_code


class _ReadableStream(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...

    def seek(self, offset: int, whence: int, /) -> object: ...

    def close(self) -> object: ...


def _decode(data: ReadableBuffer, errors: str = "strict") -> tuple[str, int]:
    source, consumed = codecs.utf_8_decode(data, errors, True)
    return strip_code(source, options=load_options()), consumed


class _IncrementalDecoder(codecs.IncrementalDecoder):
    def __init__(self, errors: str = "strict") -> None:
        super().__init__(errors)
        self._buffer = bytearray()

    @override
    def decode(self, input: ReadableBuffer, final: bool = False) -> str:
        self._buffer.extend(bytes(input))
        if not final:
            return ""
        data = bytes(self._buffer)
        self._buffer.clear()
        return _decode(data, self.errors)[0]

    @override
    def reset(self) -> None:
        self._buffer.clear()
        super().reset()

    @override
    def getstate(self) -> tuple[bytes, int]:
        return bytes(self._buffer), 0

    @override
    def setstate(self, state: tuple[bytes, int]) -> None:
        self._buffer = bytearray(state[0])


class _StreamReader(codecs.StreamReader):
    def __init__(self, stream: _ReadableStream, errors: str = "strict") -> None:
        super().__init__(stream, errors)
        self._decoded: io.StringIO | None = None

    def _text(self) -> io.StringIO:
        if self._decoded is None:
            self._decoded = io.StringIO(_decode(self.stream.read(), self.errors)[0])
        return self._decoded

    @override
    def read(self, size: int = -1, chars: int = -1, firstline: bool = False) -> str:
        limit = chars if chars >= 0 else size
        return self._text().read(limit)

    @override
    def readline(self, size: int | None = None, keepends: bool = True) -> str:
        line = self._text().readline(-1 if size is None else size)
        return line if keepends else line.rstrip("\r\n")

    @override
    def readlines(
        self, sizehint: int | None = None, keepends: bool = True
    ) -> list[str]:
        lines = self._text().readlines(-1 if sizehint is None else sizehint)
        return lines if keepends else [line.rstrip("\r\n") for line in lines]

    @override
    def reset(self) -> None:
        self._decoded = None
        super().reset()


class _StreamWriter(codecs.StreamWriter):
    @override
    def encode(self, input: str, errors: str = "strict") -> tuple[bytes, int]:
        return codecs.utf_8_encode(input, errors)


def _search_codec(name: str) -> codecs.CodecInfo | None:
    if name == "pycodestrip":
        return codecs.CodecInfo(
            name="pycodestrip",
            encode=codecs.utf_8_encode,
            decode=_decode,
            incrementalencoder=codecs.getincrementalencoder("utf-8"),
            incrementaldecoder=_IncrementalDecoder,
            streamreader=_StreamReader,
            streamwriter=_StreamWriter,
        )
    return None


def register_codec() -> None:
    """Register the ``pycodestrip`` source encoding for this interpreter."""
    codecs.register(_search_codec)
