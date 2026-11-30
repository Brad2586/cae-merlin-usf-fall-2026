"""Command admission and most-recent undo primitives (SN7/S2.8)."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any


class CommandMutex:
    """Atomic non-blocking gate; rejected requests are never queued."""

    def __init__(self):
        self._lock = threading.Lock()
        self.owner: str | None = None

    def try_acquire(self) -> str | None:
        if not self._lock.acquire(blocking=False):
            return None
        self.owner = uuid.uuid4().hex
        return self.owner

    def release(self, owner: str) -> None:
        if owner != self.owner:
            raise RuntimeError("only the current command may release the gate")
        self.owner = None
        self._lock.release()

    @property
    def busy(self) -> bool:
        return self._lock.locked()


@dataclass(frozen=True)
class UndoRecord:
    variable: str
    previous_value: bytes
    written_value: bytes
    dimensions: tuple[int, ...]
    session_generation: int
    created_at: float


class UndoBuffer:
    """Depth-one undo store with expiry and external-change protection."""

    def __init__(self, window_seconds: float = 30.0, clock=time.monotonic):
        self.window_seconds = float(window_seconds)
        self.clock = clock
        self._record: UndoRecord | None = None

    def remember(
        self,
        variable: str,
        previous_value: bytes,
        written_value: bytes,
        dimensions: list[int],
        session_generation: int,
    ) -> None:
        self._record = UndoRecord(
            variable,
            bytes(previous_value),
            bytes(written_value),
            tuple(dimensions),
            int(session_generation),
            self.clock(),
        )

    def eligible(self, current: bytes, session_generation: int) -> UndoRecord | None:
        record = self._record
        if record is None:
            return None
        if self.clock() - record.created_at > self.window_seconds:
            self._record = None
            return None
        if record.session_generation != session_generation:
            self._record = None
            return None
        if bytes(current) != record.written_value:
            return None
        return record

    @property
    def latest(self) -> UndoRecord | None:
        return self._record

    def clear(self) -> None:
        self._record = None
