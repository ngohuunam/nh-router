"""Same-machine Windows benchmark: legacy Tk DB polling versus release Slint SSE.

Uses a temporary database and a loopback fixture server; never accesses live logs.
Startup is first visible native window (an upper bound proxy, not first GPU paint).
Run from the repository root with Python 3.11+: --kind both --seconds 60.
"""
from __future__ import annotations

import argparse
import copy
import ctypes
from ctypes import wintypes as w
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def seed(db: Path, start: int, count: int) -> None:
    from app.atoms.L1_persistence.repo_logs_write import record_request_log
    from app.atoms.L1_persistence.sqlite_tx import transaction

    with transaction(db) as conn:
        for number in range(start, start + count):
            record_request_log(conn, {
                'request_id': f'bench-{number}', 'session_id': f's-{number % 20}',
                'turn_id': f't-{number // 5}', 'timestamp': time.time() + number / 10000,
                'session_source': 'header', 'turn_source': 'header',
                'client_label': 'Benchmark', 'client_id': 'benchmark', 'leg_id': 'leg-bench',
                'model_id': 'fixture-model', 'input_tokens': 1000, 'output_tokens': 200,
                'cached_tokens': 800, 'cost_vnd': 12.5, 'status_code': 200,
            })


def tk_child(db: Path, ready: Path | None = None) -> None:
    from functools import partial
    import tkinter as tk
    from app.atoms.L4a_cli.cli_flying_logs import read_recent_logs
    from app.atoms.L4a_cli.cli_flying_platform import enable_dpi
    from app.atoms.L4a_cli.cli_flying_window import FlyingWindow

    enable_dpi()
    root = tk.Tk()
    root.withdraw()
    window = FlyingWindow(root, partial(read_recent_logs, db), version='0.7.0-baseline')
    window.toggle_expanded()
    root.deiconify()
    if ready:
        def mark_drawn():
            root.update_idletasks()
            ready.write_text('ready\n', encoding='utf-8')
        root.after_idle(mark_drawn)
    try:
        root.mainloop()
    finally:
        window.close()


def windows_api():
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.OpenProcess.restype = w.HANDLE
    kernel.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
    kernel.CloseHandle.argtypes = [w.HANDLE]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.IsWindowVisible.argtypes = [w.HWND]
    user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    psapi.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]
    return user, kernel, psapi


def find_window(user, pid: int):
    found = []
    callback_type = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def visit(hwnd, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            rect = w.RECT()
            user.GetWindowRect(hwnd, ctypes.byref(rect))
            if rect.right - rect.left > 100 and rect.bottom - rect.top > 60:
                found.append(int(hwnd))
        return True

    user.EnumWindows(callback_type(visit), 0)
    return found[0] if found else None


def process_stats(kernel, psapi, handle):
    class Memory(ctypes.Structure):
        _fields_ = [('cb', w.DWORD), ('faults', w.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                'peak_working_set', 'working_set', 'peak_paged', 'paged',
                'peak_nonpaged', 'nonpaged', 'pagefile', 'peak_pagefile', 'private')
        ]

    memory = Memory()
    memory.cb = ctypes.sizeof(memory)
    if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    times = [w.FILETIME() for _ in range(4)]
    if not kernel.GetProcessTimes(handle, *(ctypes.byref(item) for item in times)):
        raise ctypes.WinError(ctypes.get_last_error())
    cpu = sum((item.dwHighDateTime << 32) | item.dwLowDateTime for item in times[2:]) / 10_000_000
    return {'cpu_seconds': cpu, 'private_bytes': memory.private, 'working_set_bytes': memory.working_set}


def fixture_event(template, number):
    event = copy.deepcopy(template)
    data = event['data']
    now = time.time() + number / 10000
    for row in (data['request'], data['prompt'], data['session']):
        row.update(revision=number + 1, session_id=f's-{number % 20}', client_id='benchmark',
                   client_label='Benchmark', input_tokens=1000, output_tokens=200,
                   cached_tokens=800, total_tokens=1200, cache_pct=80, cost_vnd=12.5)
    data['request'].update(id=number + 1, request_id=f'bench-{number}', turn_id=f't-{number // 5}',
                           timestamp=now, leg_id='leg-bench', model_id='fixture-model', status_code=200,
                           outcome_category='success', session_source='header', turn_source='header')
    for row in (data['prompt'], data['session']):
        row.update(started_at=now - 5, last_at=now, models=['fixture-model'], legs=['leg-bench'],
                   request_count=number + 1)
    data['prompt'].update(turn_id=f't-{number // 5}', turn_status='success')
    data['session'].update(turn_count=number // 5 + 1, ok_request_count=number + 1, session_status='active')
    for key in tuple(data):
        if key in data['request']:
            data[key] = data['request'][key]
    return event


class FixtureServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, template):
        super().__init__(('127.0.0.1', 0), FixtureHandler)
        self.template = template
        self.burst = threading.Event()
        self.stop_stream = threading.Event()
        self.connected = threading.Event()
        self.sent = 0
        self.requests = []
        self.failure = None
        self.token = 'benchmark-only-not-a-real-secret'


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        self.server.requests.append(('POST', self.path))
        authenticated = (self.headers.get('X-Admin-Token') == self.server.token
                         or self.headers.get('Authorization') == f'Bearer {self.server.token}')
        if self.path != '/api/sse/ticket' or not authenticated:
            self.send_error(403)
            return
        body = b'{"ticket":"benchmark-one-use"}'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.requests.append(('GET', self.path.split('?')[0]))
        if self.path != '/api/events?ticket=benchmark-one-use':
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        try:
            self.emit(0, 100)
            self.server.connected.set()
            while not self.server.stop_stream.wait(0.1):
                if self.server.burst.is_set():
                    self.server.burst.clear()
                    self.emit(100, 1000)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self.server.failure = type(exc).__name__

    def emit(self, start, count):
        for number in range(start, start + count):
            event = fixture_event(self.server.template, number)
            frame = 'event: request_logged\ndata: ' + json.dumps(event['data'], ensure_ascii=False) + '\n\n'
            self.wfile.write(frame.encode('utf-8'))
            self.server.sent += 1
        self.wfile.flush()


def measure(kind, seconds, exe, directory, template):
    user, kernel, psapi = windows_api()
    db = directory / f'{kind}.db'
    server = None
    ready = directory / f'{kind}-draw-ready.txt'
    if kind == 'tk':
        from app.atoms.L1_persistence.schema_ddl import init_database
        init_database(db)
        seed(db, 0, 100)
        command = [sys.executable, str(Path(__file__).resolve()), '--tk-child', str(db), '--ready-file', str(ready)]
        config = None
    else:
        if not exe.is_file():
            raise FileNotFoundError(f'Build release executable first: {exe}')
        server = FixtureServer(template)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        command = [str(exe), '--config-stdin', '--ready-file', str(ready)]
        config = {'url': f'http://127.0.0.1:{server.server_port}', 'admin_token': server.token, 'expanded': True}
    environment = {key: value for key, value in os.environ.items() if key not in ('NH_ADMIN_TOKEN', 'SLINT_BACKEND')}
    started = time.perf_counter()
    proc = subprocess.Popen(command, stdin=subprocess.PIPE if config else subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=ROOT, env=environment)
    handle = None
    try:
        if config:
            proc.stdin.write(json.dumps(config).encode('utf-8'))
            proc.stdin.close()
        deadline = time.monotonic() + 30
        hwnd = None
        while time.monotonic() < deadline and proc.poll() is None:
            hwnd = find_window(user, proc.pid)
            if hwnd:
                break
            time.sleep(0.01)
        if not hwnd:
            raise RuntimeError(f'{kind}: no visible window, process exit={proc.poll()}')
        visible_ms = (time.perf_counter() - started) * 1000
        while not ready.exists() and time.monotonic() < deadline and proc.poll() is None:
            time.sleep(0.01)
        draw_ms = (time.perf_counter() - started) * 1000 if ready.exists() else None
        if server and not server.connected.wait(10):
            raise RuntimeError('Native never connected to fixture SSE server')
        time.sleep(2)
        handle = kernel.OpenProcess(0x410, False, proc.pid)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        initial = process_stats(kernel, psapi, handle)
        idle_start = time.perf_counter()
        time.sleep(seconds)
        idle_wall = time.perf_counter() - idle_start
        idle = process_stats(kernel, psapi, handle)
        burst_start = time.perf_counter()
        if server:
            server.burst.set()
        else:
            seed(db, 100, 1000)
        time.sleep(5)
        burst_wall = time.perf_counter() - burst_start
        burst = process_stats(kernel, psapi, handle)
        rect = w.RECT()
        user.GetWindowRect(hwnd, ctypes.byref(rect))
        return {'kind': kind, 'pid': proc.pid, 'visible_window_ms': round(visible_ms, 3),
                'draw_ready_ms': round(draw_ms, 3) if draw_ms is not None else None,
                'rows': 15, 'rect': [rect.left, rect.top, rect.right, rect.bottom],
                'idle_wall_seconds': idle_wall, 'idle_cpu_seconds': idle['cpu_seconds'] - initial['cpu_seconds'],
                'idle_core_percent': 100 * (idle['cpu_seconds'] - initial['cpu_seconds']) / idle_wall,
                'burst_wall_seconds': burst_wall, 'burst_cpu_seconds': burst['cpu_seconds'] - idle['cpu_seconds'],
                'initial': initial, 'after_idle': idle, 'after_burst': burst,
                'sse_frames_sent': server.sent if server else None,
                'http_calls': server.requests if server else [], 'server_failure': server.failure if server else None}
    finally:
        if handle:
            kernel.CloseHandle(handle)
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)
        if server:
            server.stop_stream.set()
            server.shutdown()
            server.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tk-child', type=Path)
    parser.add_argument('--ready-file', type=Path)
    parser.add_argument('--kind', choices=('tk', 'rust', 'both'), default='both')
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--exe', type=Path, default=ROOT / 'desktop/flying-logs/target/release/nh-flying-logs.exe')
    parser.add_argument('--output', type=Path, default=ROOT / 'reports/flying-logs-benchmark.json')
    args = parser.parse_args()
    if args.tk_child:
        tk_child(args.tk_child, args.ready_file)
        return
    if sys.platform != 'win32':
        parser.error('This measurement requires Windows process/window APIs')
    if args.seconds < 1:
        parser.error('--seconds must be at least 1; acceptance measurement uses 60')
    fixture = json.loads((ROOT / 'tests/fixtures/flying-logs/request-logged-v1.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='nh-flying-benchmark-') as temporary:
        results = [measure(kind, args.seconds, args.exe, Path(temporary), fixture)
                   for kind in (('tk', 'rust') if args.kind == 'both' else (args.kind,))]
    report = {'measured_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
              'startup_metric': 'visible window plus explicit draw-ready marker; Tk update_idletasks vs Slint one-shot software snapshot, not compositor presentation',
              'renderer': 'Slint 1.19.1 winit software (release)',
              'burst': '1000 synthetic completed request snapshots; Tk DB batch vs Rust SSE',
              'results': results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
