"""Real-window smoke checks for the release subscriber on isolated synthetic SSE.

Only the process launched here is inspected or closed. UI Automation actions run
in the background and never move the pointer or activate another application.
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
from ctypes import wintypes as w
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('flying_benchmark', ROOT / 'scripts/benchmark-flying-logs.py')
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def wait_for(predicate, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = predicate()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError('Timed out waiting for the owned test window')


def rect_of(user, hwnd):
    rect = w.RECT()
    assert user.GetWindowRect(hwnd, ctypes.byref(rect))
    return [rect.left, rect.top, rect.right, rect.bottom]


def capture(hwnd, path):
    """Render only the owned window into a private bitmap, not the desktop."""
    from PIL import Image
    user = ctypes.WinDLL('user32', use_last_error=True)
    gdi = ctypes.WinDLL('gdi32', use_last_error=True)
    user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user.GetDC.argtypes, user.GetDC.restype = [w.HWND], w.HDC
    user.ReleaseDC.argtypes = [w.HWND, w.HDC]
    user.PrintWindow.argtypes = [w.HWND, w.HDC, w.UINT]
    gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = [w.HDC], w.HDC
    gdi.CreateCompatibleBitmap.argtypes, gdi.CreateCompatibleBitmap.restype = [w.HDC, ctypes.c_int, ctypes.c_int], w.HBITMAP
    gdi.SelectObject.argtypes, gdi.SelectObject.restype = [w.HDC, w.HGDIOBJ], w.HGDIOBJ
    gdi.DeleteObject.argtypes = [w.HGDIOBJ]
    gdi.DeleteDC.argtypes = [w.HDC]
    gdi.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]
    rect = rect_of(user, hwnd)
    width, height = rect[2] - rect[0], rect[3] - rect[1]
    dc = user.GetDC(hwnd)
    memory = gdi.CreateCompatibleDC(dc)
    bitmap = gdi.CreateCompatibleBitmap(dc, width, height)
    previous = gdi.SelectObject(memory, bitmap)
    try:
        assert user.PrintWindow(hwnd, memory, 2), 'PrintWindow failed'
        gdi.SelectObject(memory, previous)
        header = (ctypes.c_uint32 * 10)()
        header[0], header[1], header[2], header[3] = 40, width, height, (32 << 16) | 1
        pixels = ctypes.create_string_buffer(width * height * 4)
        assert gdi.GetDIBits(memory, bitmap, 0, height, pixels, header, 0)
        image = Image.frombuffer('RGB', (width, height), pixels.raw, 'raw', 'BGRX', 0, -1)
        image.save(path)
    finally:
        gdi.SelectObject(memory, previous)
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(hwnd, dc)


def automation(pid, name=None, output=None):
    command = ['pwsh', '-NoProfile', '-File', str(ROOT / 'scripts/verify-flying-logs-windows.ps1'), '-TargetPid', str(pid)]
    if name:
        command += ['-InvokeName', name]
    if output:
        command += ['-OutputPath', str(output)]
    result = subprocess.run(command, capture_output=True, encoding='utf-8', timeout=40)
    if result.returncode:
        raise AssertionError('UI Automation failed: ' + result.stderr[-2000:])
    return json.loads(result.stdout.lstrip('\ufeff'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / 'desktop/flying-logs/target/release/nh-flying-logs.exe')
    parser.add_argument('--reports', type=Path, default=ROOT / 'reports')
    args = parser.parse_args()
    assert args.exe.is_file(), 'Build release first'
    args.reports.mkdir(parents=True, exist_ok=True)
    template = json.loads((ROOT / 'tests/fixtures/flying-logs/request-logged-v1.json').read_text(encoding='utf-8'))
    server = bench.FixtureServer(template)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config = {'url': f'http://127.0.0.1:{server.server_port}', 'admin_token': server.token}
    env = {key: value for key, value in os.environ.items() if key.upper() != 'NH_ADMIN_TOKEN'}
    from unittest.mock import patch
    from app.atoms.L4a_cli.cli_flying_app import FlyingLogProcess
    private_env = {'NH_FLYING_LOGS_EXE': str(args.exe.resolve()), 'NH_ADMIN_TOKEN': server.token}
    managed = FlyingLogProcess(lambda: config['url'])
    proc = None
    report = {'launch_route': 'actual Python CLI/tray lifecycle', 'checks': {}}
    try:
        with patch.dict(os.environ, private_env):
            managed.show()
            proc = managed._proc
            managed.show()
            assert managed._proc is proc, 'Owned launcher did not deduplicate its child'
        report.update(pid=proc.pid)
        report['checks']['owned_child_deduplicated'] = True
        user, _, _ = bench.windows_api()
        user.GetWindowLongPtrW.argtypes, user.GetWindowLongPtrW.restype = [w.HWND, ctypes.c_int], ctypes.c_ssize_t
        user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        hwnd = wait_for(lambda: bench.find_window(user, proc.pid))
        assert server.connected.wait(15), 'No SSE connection'
        initial = automation(proc.pid, output=args.reports / 'flying-logs-native-uia.json')
        names = [item['name'] for item in initial['elements']]
        for required in ['Req', 'Prompt', 'Session', 'Always on top', 'Đổi 4 hoặc 15 dòng', 'Đóng cửa sổ']:
            assert required in names, f'Missing accessible control: {required}'
        report['checks']['accessible_controls'] = True
        compact = rect_of(user, hwnd)
        report['compact_rect'] = compact
        class MonitorInfo(ctypes.Structure):
            _fields_ = [('size', w.DWORD), ('monitor', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]
        user.MonitorFromWindow.argtypes, user.MonitorFromWindow.restype = [w.HWND, w.DWORD], w.HANDLE
        user.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(MonitorInfo)]
        user.GetDpiForWindow.argtypes = [w.HWND]
        monitor = MonitorInfo()
        monitor.size = ctypes.sizeof(monitor)
        assert user.GetMonitorInfoW(user.MonitorFromWindow(hwnd, 2), ctypes.byref(monitor))
        dpi = user.GetDpiForWindow(hwnd)
        margin = round(12 * dpi / 96)
        report.update(dpi=dpi, workarea=[monitor.work.left, monitor.work.top, monitor.work.right, monitor.work.bottom])
        assert compact[2] == monitor.work.right - margin, f'Right margin: {report}'
        assert compact[3] == monitor.work.bottom - margin, f'Bottom margin: {report}'
        report['checks']['workarea_12_logical_px'] = True
        style = user.GetWindowLongPtrW(hwnd, -16)
        user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        user.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        frame, client = w.RECT(), w.RECT()
        user.GetWindowRect(hwnd, ctypes.byref(frame))
        user.GetClientRect(hwnd, ctypes.byref(client))
        nc_height = (frame.bottom - frame.top) - (client.bottom - client.top)
        nc_width = (frame.right - frame.left) - (client.right - client.left)
        report.update(window_style=style, non_client=[nc_width, nc_height])
        # Window style keeps WS_THICKFRAME for the 4px resize border; a visible OS caption
        # instead consumes non-client height (the Tk baseline reports ~31px).
        assert (nc_height, nc_width) == (0, 0), f'Native OS caption/frame is visible: {report}'
        assert user.GetWindowLongPtrW(hwnd, -20) & 0x8, 'Topmost must default on'
        report['checks']['frameless_topmost_default'] = True
        capture(hwnd, args.reports / 'flying-logs-rust-compact.png')
        automation(proc.pid, 'Đổi 4 hoặc 15 dòng')
        expanded = wait_for(lambda: (value if (value := rect_of(user, hwnd))[3] - value[1] > compact[3] - compact[1] else None))
        assert expanded[3] == compact[3], 'Expansion moved the bottom edge'
        capture(hwnd, args.reports / 'flying-logs-rust-expanded.png')
        report.update(compact_rect=compact, expanded_rect=expanded)
        report['checks']['expand_preserves_bottom'] = True
        automation(proc.pid, 'Always on top')
        wait_for(lambda: not user.GetWindowLongPtrW(hwnd, -20) & 0x8)
        automation(proc.pid, 'Always on top')
        wait_for(lambda: user.GetWindowLongPtrW(hwnd, -20) & 0x8)
        report['checks']['topmost_on_off_on'] = True
        for tab in ['Prompt', 'Session', 'Req']:
            automation(proc.pid, tab)
        report['checks']['tabs_invokable'] = True
        duplicate = subprocess.Popen([str(args.exe), '--config-stdin'], cwd=ROOT, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            duplicate.communicate(json.dumps(config).encode('utf-8'), timeout=15)
            assert duplicate.returncode == 1, f'Duplicate exit {duplicate.returncode}'
        finally:
            if duplicate.poll() is None:
                duplicate.terminate()
                duplicate.wait(timeout=5)
        report['checks']['endpoint_singleton'] = True
        automation(proc.pid, 'Đóng cửa sổ')
        assert proc.wait(timeout=15) == 0
        report['checks']['close_button'] = True
        report['http_calls'] = server.requests
        assert [path for _, path in server.requests] == ['/api/sse/ticket', '/api/events']
        report['checks']['ticket_and_stream_only'] = True
        output = args.reports / 'flying-logs-native-smoke.json'
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except Exception as exc:
        report['failure'] = str(exc)
        raise
    finally:
        (args.reports / 'flying-logs-native-smoke.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        if proc is not None and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        with contextlib.suppress(Exception):
            managed.close()
        server.stop_stream.set()
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
