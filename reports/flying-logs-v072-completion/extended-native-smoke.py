"""Acceptance-only evidence, operating exclusively on owned fixture children."""
import ctypes
from ctypes import wintypes as w
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('smoke', ROOT / 'scripts/verify-flying-logs.py')
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)
from app.atoms.L4a_cli.cli_flying_app import FlyingLogProcess
import app

out = Path(__file__).resolve().parent
user, _, _ = smoke.bench.windows_api()
class MonitorInfo(ctypes.Structure):
    _fields_ = [('size', w.DWORD), ('monitor', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]
user.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(MonitorInfo)]
user.GetDpiForWindow.argtypes = [w.HWND]
user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
monitors=[]
callback=ctypes.WINFUNCTYPE(w.BOOL,w.HANDLE,w.HDC,ctypes.POINTER(w.RECT),w.LPARAM)
def visit(handle, dc, rect, param):
    info=MonitorInfo(); info.size=ctypes.sizeof(info)
    assert user.GetMonitorInfoW(handle,ctypes.byref(info))
    monitors.append({'handle':int(handle),'monitor':[info.monitor.left,info.monitor.top,info.monitor.right,info.monitor.bottom], 'workarea':[info.work.left,info.work.top,info.work.right,info.work.bottom]})
    return True
assert user.EnumDisplayMonitors(None,None,callback(visit),0)
template=json.loads((ROOT/'tests/fixtures/flying-logs/request-logged-v1.json').read_text(encoding='utf-8'))
servers=[smoke.bench.FixtureServer(template) for _ in range(2)]
for server in servers:
    threading.Thread(target=server.serve_forever,daemon=True).start()
urls=[f'http://127.0.0.1:{server.server_port}' for server in servers]
endpoint=[urls[0]]
managed=FlyingLogProcess(lambda:endpoint[0])
report={'start':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'monitors':monitors,'checks':{},'version':app.__version__}
started=time.perf_counter()
try:
    with patch.dict(os.environ,{'NH_FLYING_LOGS_EXE':str((ROOT/'desktop/flying-logs/target/release/nh-flying-logs.exe').resolve()),'NH_ADMIN_TOKEN':servers[0].token}):
        managed.show(); first=managed._proc
        hwnd=smoke.wait_for(lambda:smoke.bench.find_window(user,first.pid))
        assert servers[0].connected.wait(15)
        buf=ctypes.create_unicode_buffer(256); user.GetWindowTextW(hwnd,buf,len(buf))
        assert buf.value == f'NH Router — Flying Logs v{app.__version__}',buf.value
        report['native_title']=buf.value
        tree=smoke.automation(first.pid,output=out/'native-final-version-uia.json')
        names=[x['name'] for x in tree['elements']]
        assert any(name.startswith(f'NH Router v{app.__version__} · schema v1 · ') for name in names),names
        report['checks']['native_title_footer_version']=True
        report['initial_dpi']=user.GetDpiForWindow(hwnd)
        smoke.capture(hwnd,out/'native-final-version.png')
        transitions=[]
        for monitor in monitors[1:]:
            left,top,right,bottom=monitor['workarea']
            assert user.SetWindowPos(hwnd,None,left+40,top+40,0,0,0x0001|0x0004|0x0010)
            time.sleep(.4)
            before=smoke.rect_of(user,hwnd)
            smoke.automation(first.pid,'Đổi 4 hoặc 15 dòng')
            after=smoke.wait_for(lambda:(r if (r:=smoke.rect_of(user,hwnd)) != before else None))
            assert after[0]>=left and after[1]>=top and after[2]<=right and after[3]<=bottom
            transitions.append({'dpi':user.GetDpiForWindow(hwnd),'before':before,'expanded':after})
        report['monitor_transitions']=transitions
        report['physical_high_dpi_verified']=report['initial_dpi']>96 or any(x['dpi']>96 for x in transitions)
        endpoint[0]=urls[1]
        managed.show(); second=managed._proc
        assert second is not first and first.poll() is not None
        hwnd2=smoke.wait_for(lambda:smoke.bench.find_window(user,second.pid))
        assert servers[1].connected.wait(15)
        managed.show(); assert managed._proc is second
        report['checks']['real_endpoint_replacement_and_dedup']=True
        report['owned_pids']=[first.pid,second.pid]
        smoke.automation(second.pid,'Đóng cửa sổ')
        assert second.wait(timeout=15)==0
        report['checks']['ui_close_exit_zero']=True
        report['http_calls']=[s.requests for s in servers]
        assert all(s.requests==[('POST','/api/sse/ticket'),('GET','/api/events')] for s in servers)
        report['checks']['no_history_api_or_db']=True
except Exception as exc:
    report['failure']=str(exc)
    raise
finally:
    managed.close()
    for server in servers:
        server.stop_stream.set(); server.shutdown(); server.server_close()
    report['seconds']=time.perf_counter()-started
    report['end']=time.strftime('%Y-%m-%dT%H:%M:%S%z')
    (out/'native-extended-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
