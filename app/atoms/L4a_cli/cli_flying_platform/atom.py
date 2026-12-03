"""[ATOM] L4a_cli/cli_flying_platform — Workarea geometry and bounded fetch transport
Layer: L4a_cli
CLI: nhctl flying-logs | Tool: none
Tx: none | Inputs: Tk root, fetch callback -> Outputs: geometry, queued results
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import queue
import sys
import threading
from typing import Any, Callable

Rows = list[dict[str, str]]
Fetcher = Callable[[str, int], Rows]


def window_bounds(workarea: tuple[int, int, int, int], expanded: bool, scale: float = 1.0) -> tuple[int, int, int, int]:
    """Return outer dimensions and absolute position, preserving the bottom edge."""
    left, top, right, bottom = workarea
    scale = max(0.5, min(4.0, scale))
    margin = min(round(12 * scale), max(0, min(right - left, bottom - top) // 8))
    width = max(1, min(round(560 * scale), right - left - 2 * margin))
    height = max(1, min(round((650 if expanded else 380) * scale), bottom - top - 2 * margin))
    return width, height, right - margin - width, bottom - margin - height


def enable_dpi() -> None:
    """Use thread-local per-monitor awareness when supported, before creating Tk."""
    if sys.platform == 'win32':
        try:
            fn = ctypes.windll.user32.SetThreadDpiAwarenessContext
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = ctypes.c_void_p
            fn(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass


def _native(root: Any) -> tuple[Any, int]:
    user32 = ctypes.windll.user32
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    hwnd = user32.GetAncestor(root.winfo_id(), 2) or root.winfo_id()
    return user32, hwnd


def monitor_workarea(root: Any) -> tuple[int, int, int, int]:
    """Nearest monitor rcWork excludes taskbars, including side/top taskbars."""
    if sys.platform == 'win32':
        class MonitorInfo(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                        ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
        try:
            user32, hwnd = _native(root)
            user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
            user32.MonitorFromWindow.restype = wintypes.HANDLE
            user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
            user32.GetMonitorInfoW.restype = wintypes.BOOL
            info = MonitorInfo()
            info.cbSize = ctypes.sizeof(info)
            if user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
                rect = info.rcWork
                return rect.left, rect.top, rect.right, rect.bottom
        except (AttributeError, OSError):
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def place_window(root: Any, expanded: bool) -> None:
    scale = max(0.5, root.winfo_fpixels('1i') / 96.0)
    width, height, x, y = window_bounds(monitor_workarea(root), expanded, scale)
    if sys.platform == 'win32':
        try:
            user32, hwnd = _native(root)
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongW.restype = wintypes.LONG
            user32.AdjustWindowRectEx.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD,
                                                wintypes.BOOL, wintypes.DWORD]
            user32.AdjustWindowRectEx.restype = wintypes.BOOL
            rect = wintypes.RECT(0, 0, width, height)
            style, extra = user32.GetWindowLongW(hwnd, -16), user32.GetWindowLongW(hwnd, -20)
            user32.AdjustWindowRectEx(ctypes.byref(rect), style & 0xFFFFFFFF, False, extra & 0xFFFFFFFF)
            client_width = max(1, width - (rect.right - rect.left - width))
            client_height = max(1, height - (rect.bottom - rect.top - height))
            root.geometry(f'{client_width}x{client_height}+{max(0, x)}+{max(0, y)}')
            root.update_idletasks()
            user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, wintypes.UINT]
            user32.SetWindowPos.restype = wintypes.BOOL
            # Tk owns client sizing. Native placement handles negative monitors without activation.
            user32.SetWindowPos(hwnd, None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)
            return
        except (AttributeError, OSError):
            pass
    root.geometry(f'{width}x{height}+{max(0, x)}+{max(0, y)}')


class FetchPump:
    """One daemon worker, one coalesced pending request, no reference to Tk."""

    def __init__(self, fetcher: Fetcher) -> None:
        self.fetcher = fetcher
        self.results: queue.Queue[tuple[int, Rows, str]] = queue.Queue()
        self.condition = threading.Condition()
        self.stopped = threading.Event()
        self.pending: tuple[int, str, int] | None = None
        self.generation = 0
        self.thread = threading.Thread(target=self._work, name='nh-flying-fetch', daemon=True)
        self.thread.start()

    def request(self, tab: str, limit: int) -> int:
        with self.condition:
            self.generation += 1
            if not self.stopped.is_set():
                self.pending = self.generation, tab, limit
                self.condition.notify()
            return self.generation

    def _work(self) -> None:
        while not self.stopped.is_set():
            with self.condition:
                self.condition.wait_for(lambda: self.pending is not None or self.stopped.is_set())
                if self.stopped.is_set():
                    return
                generation, tab, limit = self.pending
                self.pending = None
            try:
                rows, error = self.fetcher(tab, limit)[:limit], ''
            except Exception as exc:
                rows, error = [], str(exc) or type(exc).__name__
            with self.condition:
                if not self.stopped.is_set():
                    self.results.put((generation, rows, error))

    def drain(self) -> list[tuple[int, Rows, str]]:
        results = []
        while True:
            try:
                results.append(self.results.get_nowait())
            except queue.Empty:
                return results

    def close(self) -> None:
        with self.condition:
            self.stopped.set()
            self.pending = None
            self.condition.notify_all()
        self.thread.join(0.05)
        self.drain()
