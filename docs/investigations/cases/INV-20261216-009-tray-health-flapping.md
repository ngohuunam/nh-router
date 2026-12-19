# INV-20261216-009 — Tray chuyển cam sau một health miss; HTTP client được dựng lại mỗi lần kiểm tra

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-009` |
| **Ngày điều tra** | `2026-12-16`, đo trực tiếp `19:43:51–19:47:08 +07:00` |
| **Phạm vi** | Indicator của System Tray nh-router và `GET http://127.0.0.1:8000/health` |
| **Request / Session / Leg / Provider** | Không áp dụng: health quản trị; không gửi request model |
| **Runtime** | Server `0.8.37`, PID `19484`, parent Tray `24140`; trước đó server `0.8.36` PID `18316`, Tray `24384` |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` ở cách Tray suy trạng thái và chi phí tạo client; chưa xác định mọi tác nhân của từng health miss lịch sử |
| **Hành động** | Điều tra, probe và sửa tài liệu; chưa sửa production source, DB, cấu hình hoặc restart process |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Người dùng xác nhận triệu chứng là chấm System Tray đổi xanh sang vàng cam và báo đang kết nối. Điều tra Web UI SSE trước đó đi sai đối tượng; các phát hiện FE không giải thích trực tiếp chấm Tray này.

Tray không giữ kết nối SSE để quyết định màu. Nó gọi `/health` sau mỗi khoảng chờ 2,5 giây, với HTTP timeout `0.4` giây. Nếu child process vẫn sống nhưng **một** health probe trả `None`, `status_snapshot()` lập tức trả `starting` thay vì `running`. `starting` có badge cam, nhãn source là **Đang khởi động**; đồng thời dòng version báo **Server ngoại tuyến** vì health bị bỏ trống. Không có đếm lỗi liên tiếp, khoảng giữ trạng thái hoặc phân biệt khởi động lần đầu với một health miss sau khi đã chạy. Một probe thành công tiếp theo trả lại xanh, không cần restart.

Đối chứng live: 1/20 lần gọi chính hàm Tray trả `starting` trong khi 20/20 request health chờ lâu hơn vẫn HTTP200. Đợt này giả lập nhánh child còn sống, không gắn handle của Tray thật. Đợt sau kiểm PID thực `19484` còn sống cả đầu/cuối; 12/12 mẫu đạt HTTP200, không có miss. Do đó đã chứng minh được cơ chế báo cam và khả năng health miss khi server vẫn phục vụ, chưa đo được tần suất chuyển màu thật của GUI.

Có thêm chi phí xác nhận được: `_local_req()` tạo/đóng một `httpx.Client` mới mỗi lần. 12 mẫu tách pha mất **702,7–1.502,7 ms** để tạo client, còn request HTTP của nhánh Tray chỉ **3,6–126,9 ms**. Client dùng lại nhận HTTP200 trong **3,4–95,4 ms**. Profile bằng đúng Python của Tray, sau warm-up, mất **1.501,7 ms** chỉ để tạo client, trong đó **1.498 ms** ở `_ssl._SSLContext.load_verify_locations`. Việc dựng TLS context xảy ra dù URL là HTTP loopback.

**Không cộng nhầm hai cơ chế:** thời gian tạo client nằm trước HTTP timeout; nó không tự động làm hết read timeout400ms. Nó tăng CPU/độ trễ mỗi lần poll. Health miss riêng có thể do chờ HTTP hoặc lỗi transport; production code nuốt loại exception nên probe đầu chưa xác định được loại lỗi. Các số đo tổng thời gian health của hồ sơ FE cũ có cả khởi tạo client, không đủ để quy hết cho server chậm.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy từ gốc repo. Dữ liệu DB chỉ mở bằng `?mode=ro`, `uri=True`. Không đọc/giải mã secret hoặc gọi upstream model.

```powershell
python -m pytest -q tests/atoms/test_L4a_cli_tray_daemon.py tests/atoms/test_L4a_cli_tray_app.py tests/atoms/test_L4a_cli_tray_icon.py tests/atoms/test_L4b_http_health_sse.py
python -m pytest -q tests/test_design_spec.py
```

Tái hiện logic bằng object riêng, không thao tác server:

```python
from pathlib import Path
from unittest.mock import patch
from app.atoms.L4a_cli.cli_tray_daemon import ManagedRouterProcess, TrayConfig

class Child:
    pid = 7777
    def poll(self):
        return None

p = ManagedRouterProcess(TrayConfig(), Path('data'))
p._proc = Child()  # Chỉ mô phỏng poll(); không gọi start/stop/restart.
with patch.object(p, 'probe_health', side_effect=[{'status': 'ok'}, None, {'status': 'ok'}]):
    assert [p.status_snapshot()['state'] for _ in range(3)] == ['running', 'starting', 'running']
```

Artifact tạm của phiên: `%LOCALAPPDATA%\Temp\nh-tray-health-probe-20261216.py` đo20cặp; `nh-tray-phase-probe-20261216.py` tách pha12bộ và kiểm PID qua `GetExitCodeProcess`; `nh-tray-state-probe-20261216.py` tái hiện chuyển trạng thái. Hai JSON cùng tiền tố `nh-tray-health-evidence-20261216.json` và `nh-tray-phase-evidence-20261216.json` lưu metadata từng mẫu. Đây là artifact tạm, không phải dependency dự án.

## 3. Số liệu thực đo & Chuỗi lân cận

| Phép đo | Kết quả | Giới hạn |
|---|---|---|
| 20 lần gọi nguyên `status_snapshot()`, song song health timeout10s | 19 `running`, 1 `starting`; đối chứng20/20 HTTP200 | Nhánh child sống được mô phỏng; không chụp GUI hoặc handle child của Tray thật |
| Mẫu miss `19:43:51.174 +07:00` | Tray trả `starting` sau3.430,2ms tổng; đối chứng200 sau4.720,0ms tổng | Không tách pha hoặc giữ exception ở phép đo đầu; không quy toàn bộ thời gian cho server |
| 12 bộ tách pha `19:46:29–19:47:08 +07:00` | 12/12 `running`, client tạo mới702,7–1.502,7ms, request3,6–126,9ms | Không tái hiện miss trong cửa sổ này |
| Client dùng lại timeout400ms | 12/12 HTTP200,3,4–95,4ms | Request cùng endpoint/runtime, không phải cùng socket của Tray |
| Client dùng lại timeout10s | 12/12 HTTP200,3,4–94,7ms | Không đo được mọi gián đoạn lịch sử |
| Profile client sau warm-up bằng Python của Tray | 1.501,7ms không gửi mạng;1.498ms nạp CA | Một mẫu profiler, không phải benchmark CPU dài hạn |
| State probe ngoại tuyến | `running → starting → running` khi health `dict → None → dict`; child vẫn sống | Không chứng minh loại lỗi transport của live miss |

PID server `19484` còn sống ở đầu và cuối đợt12mẫu. Windows ghi server tạo lúc `19:41:24.631 +07:00`, parent Tray `24140` lúc `19:41:10.084`. DB ghi `NH_SYS_STARTUP` `0.8.37` lúc `2026-12-16T12:41:33.291Z` (`19:41:33.291 +07:00`). Trước đó là server `18316`/Tray `24384` chạy0.8.36 từ17:14. Việc thay process xảy ra trong lúc điều tra; phiên này không ra lệnh restart, chưa xác định actor. Không ghép lẫn hai runtime hoặc suy đây là crash.

IR-02 áp dụng bằng20cặp và12bộ health cùng endpoint; `cached_tokens`, `prefix_hash`, session/leg không áp dụng. `active_streams` trong health là số stream proxy/model, không phải số FE hoặc Tray; không dùng nó để suy nguyên nhân tải.

## 4. Truy vết mã nguồn & Cơ chế

| Vị trí | Cơ chế |
|---|---|
| [cli_tray_app:211](../../../app/atoms/L4a_cli/cli_tray_app/atom.py#L211) | `_stop_evt.wait(2.5)` rồi `poll_once()`; chu kỳ thực còn cộng thời gian probe/render |
| [cli_tray_app:171](../../../app/atoms/L4a_cli/cli_tray_app/atom.py#L171) | Gán snapshot mới; đổi state thì vẽ lại icon, cập nhật title/menu |
| [cli_tray_daemon:234](../../../app/atoms/L4a_cli/cli_tray_daemon/atom.py#L234) | Child `poll() is None` rồi `h = self.probe_health(timeout_s=0.4)`; `return self._snap("running" if h is not None else "starting", self._proc.pid, True, h)` |
| [cli_tray_daemon:161](../../../app/atoms/L4a_cli/cli_tray_daemon/atom.py#L161) | Mỗi request dựng `httpx.Client(timeout=timeout_s, trust_env=False)` mới; `httpx.HTTPError`/`OSError` bị gộp thành `None` |
| [cli_tray_daemon:168](../../../app/atoms/L4a_cli/cli_tray_daemon/atom.py#L168) | Non200 hoặc JSON lỗi cũng trả `None`; không chỉ timeout |
| [cli_tray_daemon:25](../../../app/atoms/L4a_cli/cli_tray_daemon/atom.py#L25) | `starting` hiển thị `Đang khởi động` |
| [cli_tray_daemon:40](../../../app/atoms/L4a_cli/cli_tray_daemon/atom.py#L40) | Không có health/version thì báo `Server ngoại tuyến` |
| [cli_tray_icon:63](../../../app/atoms/L4a_cli/cli_tray_icon/atom.py#L63) | `starting` có badge `(245, 158, 11, 255)`; `running` xanh `(16, 185, 129, 255)` |
| [http_health_sse:42](../../../app/atoms/L4b_http/http_health_sse/atom.py#L42) | `/health` là sync route, đọc snapshot RAM, settings và đếm stream; bản thân không query DB hoặc upstream |
| [snapshot_ram_cache:200](../../../app/atoms/L1_persistence/snapshot_ram_cache/atom.py#L200) | `get_current_snapshot()` trả con trỏ `_current`, không chờ publish lock |

IR-03: Tray health không qua `StreamEmitter`, tap/replay, `PreCommitSseShield` hoặc `StreamWireObserver`. Màu Tray không điều khiển routing, retry model hoặc restart tự động. Nó chỉ phản ánh snapshot đã suy từ probe.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Người dùng nói badge LIVE của Web UI | Người dùng xác nhận chấm System Tray; phải truy `ManagedRouterProcess`, không gán lỗi FE SSE làm nguyên nhân |
| Chấm cam chứng minh server đang restart hoặc đã mất kết nối lâu dài | Một health miss đủ tạo cùng màu/nhãn khi child vẫn sống |
| Mỗi2,5giây có đúng một lần kiểm tra | Vòng lặp chờ2,5giây sau công việc trước; còn cộng thời gian tạo client/probe/render |
| Tổng health5giây chứng minh backend mất5giây xử lý | Tổng còn có tạo HTTP client/TLS; đợt tách pha HTTP chủ yếu vài ms |
| Tạo client lâu hơn400ms tự làm hết HTTP read timeout | Khởi tạo client nằm ngoài thời hạn thao tác mạng; đây là chi phí riêng, không phải bằng chứng của ReadTimeout |
| 12/12 health tốt chứng minh mọi lần cam chỉ là lỗi hiển thị | Chỉ xác nhận cửa sổ đo; thiếu exception và timestamp chuyển màu lịch sử |

## 6. Phán quyết, Đề xuất & Hành động đã thực hiện

**Phán quyết:** `ROUTER_OR_BRIDGE_BUG` ở máy trạng thái Tray: dùng cùng `starting` cho khởi động thật và lỗi health sau khi đã sẵn sàng, đổi ngay sau một miss, kéo theo nhãn ngoại tuyến gây hiểu nhầm. Việc tạo HTTP client/TLS liên tục là chi phí polling xác nhận được. Tác nhân chính xác của live miss đầu tiên chưa được giữ lại.

**Cần sửa:** phân biệt startup/process exit với health tạm chậm; dùng số lỗi liên tiếp hoặc tuổi lần health tốt cuối trước khi chuyển trạng thái, có giới hạn để vẫn báo sự cố kéo dài. Báo riêng đang kiểm tra/chưa nhận health thay vì nói đang khởi động lại. Tái sử dụng client hoặc SSL context và quản lý đóng đúng vòng đời, giữ `trust_env=False`. Chọn timeout hợp lý sau đo; chỉ tăng400ms không giải quyết toàn bộ cơ chế. Ghi log chuyển trạng thái, elapsed theo pha và loại lỗi đã redaction, không ghi body/token.

**Kiểm chứng trước rollout:** health tốt→một miss→tốt, nhiều miss liên tiếp, startup chưa sẵn sàng, child exit, stop/restart, đổi cấu hình endpoint và shutdown/đóng client; có fake clock để kiểm hạn giữ trạng thái. Đo lại bằng đúng Python của Tray; không giữ xanh vô hạn khi backend thực sự không đáp ứng.

**Giữ nguyên:** loopback, bảo mật, quyền sở hữu process ngoài, prompt/key/leg/cache identity và Error Script. Không thêm retry upstream hoặc cooldown key để chữa indicator. Các đề xuất chỉ tác động control plane, Cache-Safe; tap/replay không bị ảnh hưởng.

Đã sửa cách diễn giải báo cáo FE cũ và bổ sung hồ sơ này/chỉ mục. Chưa triển khai thay đổi source; không bump version hoặc build bundle cho phiên chỉ sửa Markdown.

## 7. Điều kiện dừng / Dấu hiệu cần mở Bug Fix

- Đã đủ bằng chứng kết luận cơ chế cam sau một health miss; không cần tạo tải model để tái hiện thêm.
- Khi sửa, phải giữ phân biệt child chết và health chậm, đồng thời có giới hạn thời gian cảnh báo sự cố thật.
- Nếu vẫn cam sau khi sửa máy trạng thái/polling, ghép timestamp và exception cụ thể với PID, HTTP duration, trạng thái OS; không restart theo màu đơn lẻ.

## 8. Chưa làm / Chưa verify

- Chưa quan sát trực tiếp pixel/menu của GUI khi người dùng thấy cam; tên trạng thái lấy từ source hiện hành.
- Chưa ghép toàn bộ chuyển màu lịch sử; log Tray hiện có không ghi các lần health miss hoặc chuyển state.
- Live miss20mẫu đầu không giữ loại exception, và child sống được mô phỏng; không coi đó là capture của instance Tray thật.
- 12mẫu sau kiểm PID thực nhưng không có miss; chưa phân định nguồn mọi đợt chờ HTTP400ms, event loop/thread pool/CPU/I/O hoặc tác động phần mềm bảo mật.
- Chưa sửa source/viết regression mới, restart, rollout, thay catalog hoặc gọi model trả phí.

## 9. Kiểm chứng

- Suite Tray daemon/app/icon và health SSE hiện hữu: **27 passed in 27,82s**; không sửa test để che lỗi.
- Probe state: tái hiện `running → starting → running`, tất cả timeout gọi là0.4s, child còn sống; đối chứng exit code2 trả `error`.
- Live20cặp và12bộ tách pha hoàn tất, không còn stream probe hoặc process server do phiên này tạo.
- Profile bằng Python thực của Tray (`httpx0.28.1`) xác nhận nạp CA chiếm1.498/1.501,7ms sau warm-up, không gửi mạng.
- Guard tài liệu/đặc tả/version: **15 passed in 2,18s**. Đã rà diff và giữ nguyên nội dung thay đổi đồng thời của các phiên khác; `git diff --check` trên các tài liệu của phiên không báo lỗi.
