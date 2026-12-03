"""Geometry and fetch cancellation tests without touching the desktop."""
import threading
import time

from app.atoms.L4a_cli.cli_flying_platform import FetchPump, monitor_workarea, place_window, window_bounds


def _wait_result(pump):
    until = time.monotonic() + 2
    while time.monotonic() < until:
        result = pump.drain()
        if result:
            return result
        time.sleep(0.005)
    raise AssertionError('worker did not return')


def test_geometry_expands_upward_and_excludes_taskbar():
    compact = window_bounds((0, 0, 1920, 1040), False)
    expanded = window_bounds((0, 0, 1920, 1040), True)
    assert compact[1] < expanded[1]
    assert compact[3] + compact[1] == expanded[3] + expanded[1] == 1028
    assert compact[2] + compact[0] == 1908


def test_geometry_small_negative_monitor_and_dpi():
    for scale in (0.75, 1, 2, 3):
        width, height, x, y = window_bounds((-600, -200, 0, 180), True, scale)
        assert -600 <= x < x + width <= 0
        assert -200 <= y < y + height <= 180
    assert window_bounds((0, 0, 1920, 1040), False, 2)[0] > window_bounds((0, 0, 1920, 1040), False)[0]


def test_native_workarea_and_placement_keep_own_window_hidden(tk_host):
    import tkinter as tk
    root = tk.Toplevel(tk_host)
    root.withdraw()
    try:
        left, top, right, bottom = monitor_workarea(root)
        assert right > left and bottom > top
        place_window(root, True)
        root.update_idletasks()
        assert root.state() == 'withdrawn'
        assert root.winfo_width() <= right - left
        assert root.winfo_height() <= bottom - top
        import sys
        if sys.platform != 'win32':
            return
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL
        hwnd = user32.GetAncestor(root.winfo_id(), 2)
        for expanded in (False, True, False):
            place_window(root, expanded)
            root.update()
            rect = wintypes.RECT()
            assert user32.GetWindowRect(hwnd, ctypes.byref(rect))
            expected = window_bounds((left, top, right, bottom), expanded, root.winfo_fpixels('1i') / 96)
            assert (rect.left, rect.top) == expected[2:]
            assert (rect.right - rect.left, rect.bottom - rect.top) == expected[:2]
    finally:
        root.destroy()


def test_fetch_requests_coalesce_and_only_one_callback_runs():
    entered, release = threading.Event(), threading.Event()
    calls = []
    def fetch(tab, limit):
        calls.append((tab, limit))
        entered.set()
        release.wait(2)
        return [{'summary': tab}]
    pump = FetchPump(fetch)
    try:
        pump.request('req', 5)
        assert entered.wait(1)
        for _ in range(50):
            pump.request('prompt', 5)
        generation = pump.request('session', 15)
        release.set()
        results = _wait_result(pump)
        until = time.monotonic() + 2
        while not any(r[0] == generation for r in results) and time.monotonic() < until:
            results += _wait_result(pump)
        assert calls == [('req', 5), ('session', 15)]
        assert any(r[0] == generation and r[1] == [{'summary': 'session'}] for r in results)
    finally:
        release.set()
        pump.close()
    assert not pump.thread.is_alive()


def test_close_does_not_wait_for_blocked_fetch_and_discards_result():
    entered, release = threading.Event(), threading.Event()
    def fetch(tab, limit):
        entered.set()
        release.wait(2)
        return []
    pump = FetchPump(fetch)
    pump.request('req', 5)
    assert entered.wait(1)
    started = time.monotonic()
    pump.close()
    assert time.monotonic() - started < 0.3
    release.set()
    pump.thread.join(1)
    assert not pump.thread.is_alive()
    assert pump.drain() == []


def test_fetch_error_is_transported_and_worker_recovers():
    def fetch(tab, limit):
        if tab == 'req':
            raise OSError('offline')
        return []
    pump = FetchPump(fetch)
    try:
        pump.request('req', 5)
        assert _wait_result(pump)[0][2] == 'offline'
        pump.request('prompt', 15)
        assert _wait_result(pump)[0][1:] == ([], '')
    finally:
        pump.close()
