"""babelradio-trace — capture, replay, diagnostics, timestamps and provenance."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import TextIO

from babelradio.core.errors import BabelRadioError, ErrorCode
from babelradio.core.frame import Frame


class TraceRecorder:
    """Records frames to a deterministic JSONL ledger.

    Each line is a self-contained frame dict produced by Frame.to_dict().
    Replay of the same recording produces identical Frame objects.
    """

    def __init__(self) -> None:
        self._frames: list[Frame] = []

    def __len__(self) -> int:
        return len(self._frames)

    def record(self, frame: Frame) -> None:
        self._frames.append(frame)

    def record_many(self, frames: Iterable[Frame]) -> None:
        for f in frames:
            self.record(f)

    def frames(self) -> list[Frame]:
        return list(self._frames)

    def clear(self) -> None:
        self._frames.clear()

    def write_jsonl(self, path: str | Path) -> None:
        path = Path(path)
        with path.open("w", encoding="utf-8") as fh:
            self._write_stream(fh)

    def _write_stream(self, fh: TextIO) -> None:
        for frame in self._frames:
            line = json.dumps(frame.to_dict(), separators=(",", ":"), sort_keys=True)
            fh.write(line + "\n")

    def dumps(self) -> str:
        lines = [
            json.dumps(f.to_dict(), separators=(",", ":"), sort_keys=True) for f in self._frames
        ]
        return "\n".join(lines) + ("\n" if lines else "")


class TraceReplayer:
    """Replays a recording, yielding Frames identical to the originals."""

    def __init__(self, frames: list[Frame] | None = None) -> None:
        self._frames = list(frames or [])
        self._index = 0

    @classmethod
    def from_jsonl(cls, path: str | Path) -> TraceReplayer:
        path = Path(path)
        frames: list[Frame] = []
        with path.open("r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    frames.append(Frame.from_dict(data))
                except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
                    raise BabelRadioError(
                        ErrorCode.TRACE_CORRUPT,
                        f"corrupt trace at line {lineno}",
                        details={"line": lineno},
                        cause=exc,
                    ) from exc
        return cls(frames)

    @classmethod
    def from_string(cls, text: str) -> TraceReplayer:
        frames: list[Frame] = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                frames.append(Frame.from_dict(data))
            except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
                raise BabelRadioError(
                    ErrorCode.TRACE_CORRUPT,
                    f"corrupt trace at line {lineno}",
                    details={"line": lineno},
                    cause=exc,
                ) from exc
        return cls(frames)

    def __len__(self) -> int:
        return len(self._frames)

    def __iter__(self) -> Iterator[Frame]:
        return iter(self._frames)

    def next_frame(self) -> Frame | None:
        if self._index >= len(self._frames):
            return None
        frame = self._frames[self._index]
        self._index += 1
        return frame

    def reset(self) -> None:
        self._index = 0

    def verify_identical(self, other: Iterable[Frame]) -> None:
        """Assert that other yields frames identical (by content_hash) to this recording."""
        other_list = list(other)
        if len(other_list) != len(self._frames):
            raise BabelRadioError(
                ErrorCode.REPLAY_MISMATCH,
                f"frame count mismatch: recorded={len(self._frames)} replayed={len(other_list)}",
                details={"recorded": len(self._frames), "replayed": len(other_list)},
            )
        for i, (a, b) in enumerate(zip(self._frames, other_list, strict=True)):
            if a.content_hash() != b.content_hash():
                raise BabelRadioError(
                    ErrorCode.REPLAY_MISMATCH,
                    f"frame {i} content_hash mismatch",
                    details={
                        "index": i,
                        "recorded": a.content_hash(),
                        "replayed": b.content_hash(),
                    },
                )


__all__ = ["TraceRecorder", "TraceReplayer"]
