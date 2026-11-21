"""[ATOM] B95 Stream Capacity Guard: giới hạn số stream đồng thời và dọn send_task sạch sẽ.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: max_concurrent -> Outputs: StreamSlot context/release
"""

from __future__ import annotations

import asyncio
import threading

_lock = threading.Lock()
_active_streams = 0


def active_stream_count() -> int:
    with _lock:
        return _active_streams


def acquire_stream_slot(max_concurrent: int = 32) -> bool:
    """Chiếm 1 slot stream nếu chưa vượt trần max_concurrent."""
    global _active_streams
    with _lock:
        if _active_streams >= max_concurrent:
            return False
        _active_streams += 1
        return True


def release_stream_slot() -> None:
    """Giải phóng slot stream (luôn gọi trong finally của outer generator)."""
    global _active_streams
    with _lock:
        if _active_streams > 0:
            _active_streams -= 1


async def drain_task_safely(task: asyncio.Task[object] | None) -> None:
    """Huỷ và chờ task phụ kết thúc gọn để tránh leak coroutine khi client disconnect."""
    if task is None or task.done():
        return
    task.cancel()
    try:
        await task
    except (asyncio.CancelledError, Exception):
        pass
