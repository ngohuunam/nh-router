# BUG-AUDIT-0.6.0 — Bàn giao sửa lỗi Antigravity BYOM, Codex OAuth và Local LLM

**Ngày review:** 2026-12-02 (Asia/Saigon)\
**Ngày lập tài liệu:** 2026-12-02\
**Repo:** `D:\Code\nh-router`\
**Commit được review:** `6db2bce5b728ae4bc1423fdf3041ff45413c1b9f`\
**Commit subject:** `feat: add Antigravity BYOM, ChatGPT Codex OAuth, and Local LLM support (v0.6.0) [antigravity:1a86d628]`\
**Baseline so sánh:** commit trên so với first parent (`6db2bce^`).\
**Trạng thái baseline:** REVIEW COMPLETE / FIXES OPEN — 15 mục, gồm **4 P1 + 11 P2**, chưa sửa mục nào trong phiên review/lập tài liệu.
**Cập nhật vá `0.6.1` (2026-12-02):** Đã tái hiện và sửa trong worktree trên baseline `6db2bce`; kết quả từng ID và giới hạn kiểm chứng ở §9. Chưa tạo commit sửa. Bảng §2 phản ánh trạng thái hiện hành; §3–§8 giữ bằng chứng/tiêu chí lịch sử của baseline.\
**Khuyến nghị tại baseline:** chưa merge/release trước khi xử lý các P1 và đánh giá xong các P2.

> Đây là hồ sơ review và hướng dẫn bàn giao, không phải báo cáo đã vá. Các kết quả PASS bên dưới là test hiện hữu; chúng không chứng minh 15 lỗi đã được sửa. Vị trí dòng áp dụng cho commit baseline, có thể dịch sau khi sửa; dùng cả tên hàm và đoạn logic để tìm đúng chỗ.

## 1. Cách sử dụng và ranh giới bằng chứng

- Đọc [quy tắc repo](../AGENTS.md), [quy tắc backend](../app/AGENTS.md), và [quy tắc UI](../ui/AGENTS.md) trước khi triển khai phần tương ứng. Đặc tả tính năng: [ANTIGRAVITY-BYOM-SPEC](backend/ANTIGRAVITY-BYOM-SPEC.md); kế hoạch gốc: [ANTIGRAVITY-BYOM-IMPLEMENTATION-PLAN](backend/ANTIGRAVITY-BYOM-IMPLEMENTATION-PLAN.md).
- Trước khi sửa, kiểm tra `git status --short`, HEAD và diff hiện có. Nếu HEAD đã khác baseline, xác nhận lại lỗi trên code hiện tại; không ghi đè thay đổi của người khác.
- Mã `AGY-AUD-01`..`AGY-AUD-15` giữ nguyên thứ tự 15 phát hiện trong báo cáo hội thoại. Mỗi mục ghi trigger, nguyên nhân, bằng chứng, hướng sửa và regression cần bổ sung.
- **REPRODUCED:** có probe tổng hợp/cô lập trong phiên review. **SOURCE:** đối chiếu code và hợp đồng API/spec; không tuyên bố đã thao tác browser/provider thật.
- Probe dùng token giả, `httpx.MockTransport`, object trong RAM hoặc DB/thư mục tạm. Không đọc DB live, giải mã credential thật, gọi provider thật hay quét Local LLM thật.
- Các probe inline của phiên review **chưa được lưu thành test trong repo**. Phần regression dưới đây là việc cần triển khai, không phải tên test đã tồn tại hoặc kết quả đã chạy.
- Kết quả nhận lỗi token reuse là mô phỏng upstream rotation để chứng minh router dùng lại dữ liệu cũ; không phải bằng chứng OpenAI thật đã thu hồi một credential cụ thể.
- P1: chặn luồng tính năng chính khi gặp điều kiện được mô tả. P2: lỗi chức năng, dữ liệu cấu hình hoặc vòng đời trong tình huống được mô tả; cần sửa theo thứ tự phụ thuộc.

## 2. Bảng theo dõi

| ID | Mức | Hạng mục | Bằng chứng | Trạng thái |
|---|---|---|---|---|
| AGY-AUD-01 | P1 | Request-time refresh bỏ mất token rotation | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-02 | P1 | Codex Responses URL thừa `/v1` | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-03 | P1 | Metadata gzip bị giải nén hai lần | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-04 | P1 | Passthrough decoded body giữ encoding header | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-05 | P2 | Sync/unsync xóa nhầm custom model loopback | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-06 | P2 | SnapshotCredential nhận OAuth metadata sai field | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-07 | P2 | CLI login mặc định thoát trước callback | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-08 | P2 | Singleflight không loại refresh trùng | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-09 | P2 | UI sync lần đầu validate client trước auto-create | SOURCE | FIXED_VERIFIED (§9) |
| AGY-AUD-10 | P2 | Simulate Local LLM no-auth ném IndexError | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-11 | P2 | Clone BYOM leg giữ alias duy nhất của nguồn | SOURCE | FIXED_VERIFIED (§9) |
| AGY-AUD-12 | P2 | Desktop sync export env sang shell thông thường | SOURCE | FIXED_VERIFIED (§9) |
| AGY-AUD-13 | P2 | Model ID khác nhau sinh trùng leg ID | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-14 | P2 | ID-token expiry ghi đè access-token expiry | REPRODUCED | FIXED_VERIFIED (§9) |
| AGY-AUD-15 | P2 | Bind callback thất bại để flow kẹt pending | REPRODUCED | FIXED_VERIFIED (§9) |

## 3. Chi tiết lỗi và tiêu chí sửa

### AGY-AUD-01 — P1 — Request-time refresh bỏ mất refresh token đã xoay

**Vị trí chính:** [outbound_translator/atom.py:155–162](../app/atoms/L3_protocol_bridge/outbound_translator/atom.py#L155), hàm `translate_for_attempt()`.\
**Liên quan:** [codex_token_refresh/atom.py:79–98](../app/atoms/L3_protocol_bridge/codex_token_refresh/atom.py#L79), `ensure_fresh_codex_token()`; [persist/load refresh:146–193](../app/atoms/L3_protocol_bridge/codex_token_refresh/atom.py#L146).

- **Trigger:** routed Codex credential đi vào cửa sổ refresh, có refresh token và upstream trả token rotation.
- **Sai:** lời gọi `ensure_fresh_codex_token(cred_id, secret, rtok, exp)` không truyền `on_refreshed`. Chỉ access token trả về được dùng cho attempt hiện tại; token rotation và expiry không được lưu/publish vào snapshot.
- **Tác động:** request tiếp theo, kể cả sau restart, tiếp tục dùng refresh token cũ; có thể mất khả năng refresh credential nếu upstream từ chối reuse.
- **Bằng chứng:** probe giả lập rotation cho lần translation đầu thành công, lần sau ném `synthetic refresh_token_reused`; hai lần đều gửi refresh token gốc.
- **Hướng sửa:** đưa request-time refresh qua owner có quyền lưu token và cập nhật snapshot; bảo toàn `(leg_id, cred_id)`/issuer/cache identity. Không chỉ thêm callback ghi DB nhưng tiếp tục phục vụ snapshot cũ. Phối hợp với AGY-AUD-08; giữ transaction theo B6 và tránh thêm vòng import.
- **Regression cần có:** hai request nối tiếp với token hết hạn, mock refresh trả access/refresh/expiry mới; assert DB và credential dùng ở request sau là bản mới, không refresh lại bằng token cũ; kiểm tra reload/restart từ DB. Không ghi token vào log/assertion output.

### AGY-AUD-02 — P1 — Codex Responses URL thừa `/v1`

**Vị trí chính:** [outbound_translator/atom.py:173–178](../app/atoms/L3_protocol_bridge/outbound_translator/atom.py#L173), `translate_for_attempt()`.\
**Liên quan:** [URL builder:103–116](../app/atoms/L3_protocol_bridge/outbound_wire_headers/atom.py#L103), `build_upstream_url()`; [Codex base:31](../app/atoms/L3_protocol_bridge/codex_oauth_flow/atom.py#L31), `CODEX_BASE_URL`.

- **Trigger:** dùng base chuẩn `https://chatgpt.com/backend-api/codex` và giao thức `openai_responses`.
- **Sai:** đã áp Codex payload/header nhưng URL vẫn dùng builder OpenAI chung, tạo `/backend-api/codex/v1/responses`.
- **Đúng:** endpoint cho tích hợp này là `/backend-api/codex/responses`; URL đã đầy đủ `/responses` phải tiếp tục hoạt động.
- **Bằng chứng:** translation tổng hợp trả đúng URL sai ở trên. Test translation hiện hữu không assert URL.
- **Hướng sửa:** xử lý URL Codex tường minh, giữ nguyên hành vi OpenAI provider thông thường. Kiểm tra cả đường rebuild/recovery để không quay lại builder sai.
- **Regression cần có:** base Codex chưa có suffix; base có trailing slash; endpoint Codex đã có `/responses`; provider OpenAI thường vẫn dùng `/v1/responses`; recovery wire giữ endpoint đúng.

### AGY-AUD-03 — P1 — Metadata gzip bị giải nén hai lần

**Vị trí chính:** [cloudcode_proxy_upstream/atom.py:176–187](../app/atoms/L3_protocol_bridge/cloudcode_proxy_upstream/atom.py#L176), `CloudCodeUpstreamClient._proxy_mutate()`.

- **Trigger:** upstream trả `content-encoding: gzip` cho `fetchAvailableModels`, `listExperiments` hoặc AICode `fetchConfig`.
- **Sai:** `send(..., stream=False)` của HTTPX đã đọc và giải nén `resp.content`, nhưng code gọi thêm `gzip.decompress(raw)` dựa vào header còn được giữ.
- **Tác động:** metadata/model catalog thất bại; HTTP dispatcher chuyển exception thành 502.
- **Bằng chứng:** `MockTransport` trả gzip qua `AsyncByteStream`; probe nhận `BadGzipFile Not a gzipped file (b'{"')`.
- **Hướng sửa:** coi `resp.content` là decoded bytes, bỏ giải nén lần hai. Khi trả decoded body phải xử lý encoding header nhất quán với AGY-AUD-04, kể cả non-200.
- **Regression cần có:** response gzip thực sự qua HTTPX transport cho từng loại metadata; assert inject vẫn chạy, JSON hợp lệ và response không khai sai encoding. Không chỉ tạo fake `Response` chứa sẵn plaintext với gzip header.

### AGY-AUD-04 — P1 — Passthrough decoded body giữ content-encoding gốc

**Vị trí chính:** [cloudcode_proxy_upstream/atom.py:158–168](../app/atoms/L3_protocol_bridge/cloudcode_proxy_upstream/atom.py#L158), iterator trong `handle_cloudcode_request()`.\
**Cùng cơ chế lỗi:** [non-200 metadata:180–183](../app/atoms/L3_protocol_bridge/cloudcode_proxy_upstream/atom.py#L180).

- **Trigger:** upstream generation/SSE/passthrough có compression được HTTPX hỗ trợ.
- **Sai:** `resp.aiter_bytes()` giải nén body, nhưng `_build_resp_headers(..., strip_encoding=False)` vẫn quảng cáo encoding gốc. Nhánh non-200 đọc `resp.content` cũng giữ header đó.
- **Tác động:** client nhận plaintext được đánh dấu gzip/encoding khác, dẫn tới lỗi giải nén ở downstream.
- **Bằng chứng:** probe upstream gzip trả output `b'data: ok\n\n'` đồng thời với header `content-encoding: gzip`.
- **Hướng sửa:** chọn một contract rõ ràng: passthrough raw bằng `aiter_raw()` và giữ encoding, hoặc decoded output và bỏ encoding. Giữ cleanup/`aclose()` khi stream kết thúc, lỗi hoặc client disconnect.
- **Regression cần có:** gzip SSE nhiều chunk và body thường; assert header/body tương thích và client đọc được; non-200 compressed body; kiểm tra stream được đóng. Phối hợp AGY-AUD-03 nhưng giữ hai ca regression riêng.

### AGY-AUD-05 — P2 — Sync/unsync xóa nhầm custom model loopback

**Vị trí chính:** [antigravity_jsonc_merge/atom.py:157–167](../app/atoms/L2_domain/antigravity_jsonc_merge/atom.py#L157), `_is_managed_cli_entry()`.\
**Call sites:** [merge:170–193](../app/atoms/L2_domain/antigravity_jsonc_merge/atom.py#L170), [unmerge:196–213](../app/atoms/L2_domain/antigravity_jsonc_merge/atom.py#L196).

- **Trigger:** user có custom model trỏ tới một local server khác router.
- **Sai:** fallback nhận mọi loopback URL có `/models/` là managed, không đối chiếu origin/port hiện tại hoặc marker ownership.
- **Bằng chứng:** custom entry `gemini-api://http://localhost:9000/models/personal`, router `http://127.0.0.1:8080`; merge không có model export làm `customModels=[]`, unsync cũng xóa entry.
- **Hướng sửa:** chỉ thay/xóa entry chứng minh thuộc nh-router bằng endpoint/ownership marker phù hợp. Không lấy loopback làm bằng chứng ownership. Nếu cần dọn endpoint cũ, cần tracking/migration rõ ràng thay vì xóa mọi local model.
- **Regression cần có:** custom entry cùng host khác port, host loopback khác, path khác, remote entry đều được giữ; chỉ entry managed mục tiêu bị cập nhật/xóa; merge/unsync idempotent và backup còn đúng.

### AGY-AUD-06 — P2 — OAuth metadata gán nhầm field SnapshotCredential

**Vị trí chính:** [snapshot_ram_cache/atom.py:83–88](../app/atoms/L1_persistence/snapshot_ram_cache/atom.py#L83), `rebuild_snapshot_from_db()`.\
**Định nghĩa record:** [snapshot_records/atom.py:64–84](../app/atoms/L1_persistence/snapshot_records/atom.py#L64).

- **Sai:** đối số positional `_parse_json_frozen(r[17], dict)` chứa `oauth_meta_json` rơi vào field mới `antigravity_config`, đứng trước `oauth_meta`. `cred.oauth_meta` giữ `{}`.
- **Tác động:** DB import/login có metadata đúng nhưng request-time translation mất `account_id` và provider marker; không thêm `ChatGPT-Account-ID`, không nhận diện Codex theo metadata nếu base URL không tự match.
- **Bằng chứng:** constructor theo đúng thứ tự builder tạo `oauth_meta={}`, account/provider nằm ở `antigravity_config`; translation không có account header.
- **Hướng sửa:** truyền `oauth_meta=` bằng keyword; rà các constructor bị thêm field để không tái diễn. Không sửa bằng cách cho runtime đọc metadata từ field sai.
- **Regression cần có:** round-trip DB thật trong `tmp_path` → rebuild snapshot → translate; assert metadata đúng field, account header đúng, mapping vẫn immutable và snapshot thông thường không đổi.

### AGY-AUD-07 — P2 — CLI login mặc định thoát trước callback

**Vị trí chính:** [cli_oauth_chatgpt/atom.py:40–50](../app/atoms/L4a_cli/cli_oauth_chatgpt/atom.py#L40), `_cmd_login()`; [parser:98–103](../app/atoms/L4a_cli/cli_oauth_chatgpt/atom.py#L98).\
**Liên quan:** [callback daemon thread:239–241](../app/atoms/L3_protocol_bridge/codex_oauth_flow/atom.py#L239).

- **Trigger:** `nhctl oauth chatgpt login --leg <leg-id>` không có `--wait`.
- **Sai:** handler mở process-local callback server trên daemon thread, mở browser rồi trả kết quả ngay. CLI entrypoint kết thúc, server mất theo process. Lệnh `status` mới là process mới, không biết flow cũ.
- **Bằng chứng:** probe CLI tổng hợp trả `pending` khi chỉ còn daemon callback thread, rồi process thoát bình thường.
- **Hướng sửa:** mặc định giữ process tới completion/timeout, hoặc thực sự giao flow cho router daemon trước khi trả. Không chỉ bỏ `daemon=True` vì còn lifecycle/timeout/status cần quản lý.
- **Regression cần có:** kiểm tra vòng đời process của lệnh mặc định với callback/token server giả, completion lưu credential; timeout/cancel kết thúc sạch; định nghĩa rõ `--wait`/nonblocking/status theo contract đã chọn. Hạn chế subprocess theo quy tắc repo.

### AGY-AUD-08 — P2 — Singleflight không loại refresh trùng

**Vị trí chính:** [codex_token_refresh/atom.py:79–98](../app/atoms/L3_protocol_bridge/codex_token_refresh/atom.py#L79), `ensure_fresh_codex_token()`.\
**Đường control-plane:** [load_and_refresh_codex_cred:168–193](../app/atoms/L3_protocol_bridge/codex_token_refresh/atom.py#L168).

- **Trigger:** hai caller usage/models hoặc request đồng thời đã đọc cùng credential hết hạn trước khi lấy lock.
- **Sai:** bên trong lock vẫn recheck giá trị `expires_at` local cũ, không reload credential/result generation do caller trước vừa refresh.
- **Tác động:** hai refresh nối tiếp dùng cùng token cũ; có thể bị token reuse, ngay cả khi callback caller đầu đã persist. Đây là lỗi độc lập với việc thiếu persistence ở AGY-AUD-01.
- **Bằng chứng:** probe hai thread + `MockTransport` đếm hai refresh request cho cùng credential/stale inputs.
- **Hướng sửa:** reload state có thẩm quyền dưới lock hoặc chia sẻ refresh result/generation cho waiter. Khóa đúng per credential, không giữ SQLite write transaction suốt network call; publish/persist nhất quán và không đổi cache identity.
- **Regression cần có:** hai caller đồng thời chỉ tạo một refresh HTTP, nhận cùng generation mới; access/refresh/expiry được lưu; lỗi refresh không deadlock; credential khác không bị serialize chung. Dùng barrier/event có giới hạn thời gian, không dựa vào sleep may rủi.

### AGY-AUD-09 — P2 — UI sync lần đầu validate default client trước auto-create

**Vị trí UI:** [screen-clients.ts:274–278](../ui/src/screens/screen-clients.ts#L274), `_load()`; [sync POST:702–713](../ui/src/screens/screen-clients.ts#L702), `_syncAntigravity()`.\
**Backend:** [http_antigravity/atom.py:67–70](../app/atoms/L4b_http/http_antigravity/atom.py#L67); [settings validation:153–158](../app/atoms/L1_persistence/repo_antigravity_settings/atom.py#L153); [default client creation:175–198](../app/atoms/L1_persistence/repo_antigravity_settings/atom.py#L175).

- **Trigger:** DB mới chưa có `cli-antigravity-byom`, user mở Clients và bấm sync với lựa chọn mặc định.
- **Sai:** UI khởi tạo `agyClientId` thành ID reserved rồi gửi rõ ID. `_prep()` gọi `update_antigravity_settings()` trước `ensure_antigravity_client()`, nên validation ném `Client not found: cli-antigravity-byom` trước khi auto-create.
- **Bằng chứng:** đối chiếu source/UI request với thứ tự validation/backend; chưa chạy browser live.
- **Hướng sửa:** đảm bảo reserved client được tạo hợp lệ trước validation hoặc bỏ client_id chưa tồn tại khỏi request mặc định để đi vào ensure path. Giữ việc từ chối custom client ID không tồn tại; không bỏ validation chung.
- **Regression cần có:** HTTP sync với payload đúng như UI trên DB mới thành công, tạo đúng một default client; lần hai idempotent; custom missing ID vẫn trả lỗi; test UI kiểm tra payload default tương thích backend. Mọi surface path phải trỏ thư mục tạm.

### AGY-AUD-10 — P2 — Simulate Local LLM no-auth ném IndexError

**Vị trí được thêm:** [routing_overlay_view/atom.py:212–224](../app/atoms/L2_domain/routing_overlay_view/atom.py#L212), `iter_usable_credentials(..., provider=...)`.\
**Call site cần sửa:** [routing_selector/atom.py:78–85](../app/atoms/L2_domain/routing_selector/atom.py#L78), `_simulate_leg_loop()`; rà các lần dùng credential sau đó trong cùng vòng lặp.

- **Trigger:** provider có `extra.auth_optional=True`, leg không có credential; gate cho phép Local LLM.
- **Sai:** synthetic credential chỉ được tạo khi iterator nhận provider. Simulator không truyền provider rồi truy cập `usable_creds[0]` trên tuple rỗng.
- **Bằng chứng:** gọi `_simulate_leg_loop()` với local no-auth fixture tái hiện `IndexError`.
- **Hướng sửa:** truyền provider và giữ synthetic credential nhất quán qua mô phỏng success/retry/failover. Không thêm dummy key thật hoặc làm provider auth-required cũng bypass key.
- **Regression cần có:** chạy qua public `simulate()`/CLI hoặc HTTP simulation với no-auth local leg, success không crash; mô phỏng retry/failure; provider bắt buộc auth vẫn gate-block đúng. Assert không đổi thứ tự sticky routing ngoài phạm vi lỗi.

### AGY-AUD-11 — P2 — Clone BYOM leg sao chép alias duy nhất toàn cục

**Vị trí chính:** [screen-providers.ts:539–567](../ui/src/screens/screen-providers.ts#L539), `_buildLegFormFromItem()`; [save config:592–601](../ui/src/screens/screen-providers.ts#L592).\
**Validator:** [repo_antigravity_settings/atom.py:103–121](../app/atoms/L1_persistence/repo_antigravity_settings/atom.py#L103), `validate_leg_antigravity_config()`.

- **Trigger:** clone leg đang export BYOM rồi lưu form theo giá trị mặc định.
- **Sai:** clone mode chỉ reset ID/tên nhưng copy enabled, alias và raw Antigravity config. Backend từ chối alias thuộc leg nguồn: `Antigravity alias ... is already used by leg ...`.
- **Bằng chứng:** source clone → payload save → validator unique alias; chưa chạy browser live.
- **Hướng sửa:** mặc định tắt BYOM trên bản sao hoặc tạo alias mới thực sự unique. Chỉ xóa alias chưa đủ vì cùng model_id sẽ sinh lại cùng slug. Không nới lỏng uniqueness backend.
- **Regression cần có:** clone exported leg và lưu mặc định thành công theo policy được chọn; edit leg cũ giữ alias; raw config không ghi đè alias/enable mới; key-copy behavior cũ còn hoạt động.

### AGY-AUD-12 — P2 — Desktop sync làm env Antigravity lan sang shell thông thường

**Vị trí chính:** [antigravity_surface_sync/atom.py:104–118](../app/atoms/L2_domain/antigravity_surface_sync/atom.py#L104), `_render_desktop()`; [rc source block:121–131](../app/atoms/L2_domain/antigravity_surface_sync/atom.py#L121); [apply:190–194](../app/atoms/L2_domain/antigravity_surface_sync/atom.py#L190).\
**Contract:** [BYOM spec](backend/ANTIGRAVITY-BYOM-SPEC.md), phần Desktop shim (dòng 211 tại baseline).

- **Trigger:** sync trên macOS/Linux có shell rc được xử lý; mở terminal thông thường sau đó.
- **Sai:** `env.sh` export URL/token vô điều kiện và được source từ rc; không có điều kiện Antigravity resolving environment, health 200 hay scrub child terminal theo đặc tả.
- **Tác động:** process/shell không dành cho Antigravity cũng kế thừa URL/token và có thể định tuyến sai, đặc biệt khi router không chạy. Không có bằng chứng exfiltration trong review.
- **Bằng chứng:** kiểm tra output renderer và đường rc-source; chưa kiểm thử shell thật trên macOS/Linux.
- **Hướng sửa:** giới hạn env vào đúng launcher/resolver context theo spec, kiểm health và giữ scrub cho terminal con; không export toàn cục chỉ vì file được source. Không nội suy giá trị/token không escape vào shell.
- **Regression cần có:** shell môi trường thường không nhận override; resolver hợp lệ + mock health thành công mới nhận; health fail không ép URL; child terminal được scrub; sync/unsync rc idempotent, không đụng nội dung user khác. Test dùng rc/home tạm, không sửa profile thật.

### AGY-AUD-13 — P2 — Model ID khác nhau sinh trùng leg ID

**Vị trí chính:** [local_llm_detector/atom.py:154–165](../app/atoms/L3_protocol_bridge/local_llm_detector/atom.py#L154), vòng provisioning model trong `provision_detected_local_llms()`.

- **Trigger:** runtime có hai model khác nhau nhưng cùng slug hoặc cùng prefix 64 ký tự.
- **Sai:** `lid = f"leg-{pid}-{_slug(model)}"[:64]` mất thông tin phân biệt, không check/disambiguate collision. Check `(pid, model)` không phát hiện ID đã bị model khác chiếm.
- **Bằng chứng:** `org/model` và `org:model` gây `CatalogConflictError` với `UNIQUE constraint failed: legs.id` trong DB tạm.
- **Hướng sửa:** dùng suffix hash ổn định hoặc chiến lược unique ổn định có xét full provider/model. Giữ giới hạn ID và tính idempotent; không đổi ID của leg đã tồn tại tùy tiện.
- **Regression cần có:** hai model cùng slug, model dài trùng prefix và leg ID đã có; cả hai được provision; scan lặp lại không tạo bản sao/đổi ID. Mock detection, không scan máy thật.

### AGY-AUD-14 — P2 — ID-token expiry ghi đè access-token expiry

**Vị trí chính:** [codex_oauth_flow/atom.py:58–75](../app/atoms/L3_protocol_bridge/codex_oauth_flow/atom.py#L58), `normalize_oauth_token_payload()`.

- **Sai:** `claims = {**parse_jwt_claims(access_tok), **{k: v for k, v in parse_jwt_claims(id_tok).items() if v}}` merge cả `exp` của ID token lên access token; `expires_at` sau đó dùng merged `exp` thay vì lifetime access token.
- **Trigger/tác động:** hai token có thời hạn khác nhau; ID token hết hạn muộn làm refresh quá trễ, ID token hết hạn sớm làm refresh thừa.
- **Bằng chứng:** access `exp=1000`, ID `exp=5000`, `expires_in=100` normalize thành `expires_at=5000`.
- **Hướng sửa:** tính access expiry độc lập từ access token/token response theo contract rõ ràng; merge ID token chỉ cho identity metadata. Không lẫn expiry của hai loại token.
- **Regression cần có:** ID expiry lớn/nhỏ hơn access expiry; access opaque với `expires_in`; thiếu ID token; metadata account/email vẫn đúng. Token tổng hợp, không dùng JWT/token thật.

### AGY-AUD-15 — P2 — Bind callback port thất bại để flow kẹt pending

**Vị trí chính:** [codex_oauth_flow/atom.py:204–241](../app/atoms/L3_protocol_bridge/codex_oauth_flow/atom.py#L204), `CodexOAuthManager.start()`.\
**HTTP handling:** [http_oauth_chatgpt/atom.py:43–46](../app/atoms/L4b_http/http_oauth_chatgpt/atom.py#L43).

- **Trigger:** port callback 1455 đang bận, ví dụ một phiên login Codex khác.
- **Sai:** manager publish `active=True/status=pending` trước `HTTPServer(...)`; bind ném `OSError` nhưng không rollback. HTTP chỉ catch `RuntimeError`, không chuyển lỗi bind thành lỗi điều khiển rõ ràng.
- **Tác động:** không có callback server nhưng lần login sau báo `ChatGPT OAuth sign-in already in progress`, tới khi cancel flow. Không phải kẹt vĩnh viễn nếu user chủ động cancel.
- **Bằng chứng:** mock bind failure để `status="pending", active=True` sau exception.
- **Hướng sửa:** bind thành công trước khi công bố active hoặc cleanup đầy đủ khi start thất bại; map lỗi port bận thành response/CLI error có ích; đóng socket/server đúng vòng đời.
- **Regression cần có:** mock `HTTPServer` raise `OSError`, assert flow inactive, secrets/verifier/state được cleanup, retry start được; HTTP/CLI trả lỗi thích hợp; success/cancel vẫn đóng server. Không chiếm port thật của user để test.

## 4. Thứ tự triển khai đề nghị

1. **Credential/Codex:** AGY-AUD-06 để sửa snapshot contract; AGY-AUD-01 + AGY-AUD-08 thiết kế chung refresh/persist/publish; AGY-AUD-02 sửa endpoint và recovery; AGY-AUD-14 sửa expiry; AGY-AUD-07 + AGY-AUD-15 sửa lifecycle. Đây là các thay đổi có file giao nhau, giao cùng owner hoặc làm tuần tự.
2. **CloudCode compression:** AGY-AUD-03 + AGY-AUD-04 chung owner vì cùng file; chọn rõ raw/decoded response contract và kiểm error/close path.
3. **Sync/config ownership:** AGY-AUD-05 và AGY-AUD-12; AGY-AUD-09 cần phối hợp backend/frontend. Giữ non-destructive với cấu hình/rc của user.
4. **Local routing/provisioning:** AGY-AUD-10 + AGY-AUD-13; synthetic credentials không được làm thay đổi auth-required provider.
5. **UI clone:** AGY-AUD-11. Nếu nhiều agent làm song song, chỉ một owner ghi `screen-providers.ts`; backend alias validator là contract chung, không được bỏ để né lỗi UI.

Đây là gợi ý phân công, không cho phép bỏ qua quy trình atom/test và không cho phép nhiều agent ghi đè cùng file. Không rewrite payload/history, đổi sticky `(leg_id, cred_id)`, xoay key/leg để che lỗi hoặc sửa schema/protocol-bridge ngoài nhu cầu đã chứng minh.

## 5. Kiểm chứng đã chạy trong review baseline

### 5.1. Parent review — 118 test, không trùng giữa ba nhóm dưới đây

| Nhóm | Lệnh/phạm vi | Kết quả |
|---|---|---|
| Spec + architecture | `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py tests/atoms/test_arch_guard.py` | 25 PASS, exit 0 |
| Persistence + outbound | Các file bên dưới | 81 PASS, exit 0 |
| Settings + app integration | `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_antigravity_settings.py tests/integration/test_app_main.py` | 12 PASS, exit 0 |

Nhóm 81 test:

```powershell
C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_catalog_creds.py tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_L1_snapshot_ram_cache.py tests/atoms/test_L1_snapshot_records.py tests/atoms/test_L1_schema_ddl.py tests/atoms/test_L1_schema_statements.py tests/atoms/test_L1_schema_chain_ddl.py tests/atoms/test_L3_outbound_translator.py tests/atoms/test_L3_upstream_attempt_io.py
```

Một invocation ban đầu dùng sai đường dẫn `tests/atoms/test_app_main.py` đã báo `ERROR: file or directory not found` và không chạy test. Sau khi định vị lại, invocation đúng `tests/integration/test_app_main.py` ở bảng trên đạt 12 PASS. Không tính invocation lỗi thành kiểm chứng thành công.

### 5.2. Nhóm delegated review — có chồng lặp với parent, không cộng thành tổng unique

| Nhóm | Phạm vi thực chạy | Kết quả |
|---|---|---|
| CloudCode | `test_L3_cloudcode_catalog_injector.py`, `test_L3_cloudcode_proxy_upstream.py`, `test_L3_gemini_replay_cache.py`, `test_L3_inbound_adapter.py`, `test_L3_outbound_translator.py` trong [tests/atoms](../tests/atoms/) | 47 PASS, exit 0 |
| Sync/local/routing | `test_L1_repo_antigravity_settings.py`, `test_L2_antigravity_jsonc_merge.py`, `test_L2_antigravity_surface_sync.py`, `test_L3_local_llm_detector.py`, `test_L4b_http_local_llm.py`, `test_L2_routing_candidate_picker.py` trong [tests/atoms](../tests/atoms/) | 21 PASS, exit 0 |
| OAuth pure/mocked subset | PKCE/JWT, manager callback/cancel, needs-refresh/singleflight, wire adaptation/translation và `test_L3_codex_quota_client.py` | 6 PASS, exit 0 |
| UI | Từ `ui`: `.\node_modules\.bin\vitest.cmd run` | 208 PASS / 44 files, exit 0 |
| TypeScript | Từ `ui`: `.\node_modules\.bin\tsc.cmd --noEmit` | PASS, exit 0 |
| Repository | `git diff --check HEAD^ HEAD`; HEAD `6db2bce`; `git status --short` | Diff check PASS; working tree sạch khi kết thúc review |

Probe cô lập xác nhận các mục có nhãn REPRODUCED; các probe kết thúc exit 0 vì mục tiêu là xác nhận hiện tượng lỗi, không phải test suite chứng minh tính năng đã đúng.

## 6. Lệnh và điều kiện nghiệm thu cho agent sửa

Từ repo root, sau khi thêm regression đúng phạm vi:

```powershell
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py
C:\Python314\python.exe -m pytest -v tests/atoms/test_arch_guard.py
```

- Chạy targeted atom/integration tests tương ứng từng mục và regression mới; trước sửa phải chứng minh test mới fail đúng nguyên nhân, sau sửa phải pass. Không dùng `skip`, bỏ assertion, hoặc coi exit 5/0 tests là PASS.
- Khi có thay đổi UI, chạy từ `ui`: `npx vitest run` rồi `npm run build`; trở về root chạy design-spec. Nếu guard B10 không áp dụng vì có UI được sửa theo task, ghi rõ phạm vi/chính sách thay vì xóa guard để pass.
- Khi sửa code, tăng version và đồng bộ các nguồn version/docs theo [AGENTS.md §0](../AGENTS.md); build lại UI khi đổi source/package theo quy tắc repo. Phiên chỉ lập tài liệu này không tăng version và không build.
- Giữ atom line limits, DAG, transaction ownership, secret redaction và sticky cache identity. Chỉ sửa đúng contract lỗi; không thay provider/cache policy để làm test xanh.
- Các test sync/import/refresh phải dùng tmp DB/home/surface paths, transport giả và token giả; không chạm DB live/profile thật hoặc log token.
- Cập nhật từng mục: `OPEN → IN_PROGRESS → FIXED_VERIFIED`, kèm commit sửa, test file/test case thực tế, lệnh/exit code và hạn chế còn lại. Không đánh FIXED chỉ vì code đã đổi hoặc suite cũ PASS.
- Nếu không còn tái hiện trên HEAD mới, ghi `NOT_REPRODUCIBLE_ON_<commit>` với bằng chứng và commit làm thay đổi hành vi; không xóa lịch sử phát hiện.

## 7. Chưa làm / Chưa verify và mục không đưa vào danh sách lỗi

- Chưa gọi Google/Antigravity/OpenAI thật, chưa xác nhận refresh rotation hoặc chấp nhận endpoint/header bằng tài khoản thật. Chưa browser live, chưa shell live macOS/Linux, chưa quét runtime local thật.
- Chưa chạy full backend/E2E toàn repo; chưa rebuild UI trong review; PASS TypeScript không tương đương PASS production build. Không có thay đổi source hay commit sửa từ phiên review.
- **Foreign Gemini thought signature/replay cache:** probe Anthropic → Gemini cho thấy foreign signature và replay cache mới chưa có caller trên đường emit. Tuy nhiên chưa chứng minh hành vi response emission này được đưa vào bởi commit đang review; đã loại khỏi danh sách 15 introduced bugs. Chỉ điều tra thêm khi có phạm vi/bằng chứng phù hợp, không tự thêm silent-ignore hoặc xóa signature native.
- **Global catalog export so với template assigned:** thấy catalog xuất mọi eligible leg còn execution chỉ reorder leg thuộc template; chưa hoàn tất probe để kết luận bug độc lập. Không tính là finding đã xác nhận.
- Không suy ra lỗi bảo mật/exfiltration chỉ từ lỗi env ở AGY-AUD-12; bằng chứng hiện có là phạm vi export môi trường sai contract.

## 8. Điều kiện đóng bàn giao

- [ ] Mỗi ID có kết luận và bằng chứng hiện hành; ít nhất cả 4 P1 đã FIXED_VERIFIED trước khi đề nghị merge/release.
- [ ] Có regression bền vững trong repo cho từng lỗi được sửa, không chỉ probe inline.
- [ ] Snapshot/token rotation/singleflight được kiểm cùng nhau; đúng URL ở cả initial và recovery path.
- [ ] Compression metadata/passthrough/error path có header/body nhất quán và cleanup stream đúng.
- [ ] Sync/unsync giữ cấu hình local và rc không thuộc router; fresh UI sync hoạt động.
- [ ] Local no-auth simulation, model-ID collision và clone BYOM được kiểm lại.
- [ ] Version/docs/build/guards đúng yêu cầu repo; ghi rõ check nào chưa chạy.
- [ ] Người sửa cập nhật hồ sơ này bằng kết quả thực, không chuyển OPEN thành DONE hàng loạt theo suy đoán.

## 9. Kết quả vá `0.6.1` — worktree 2026-12-02

### 9.1. Ranh giới và trạng thái

Mỗi mục đã qua `OPEN → IN_PROGRESS` khi giao scope, tái hiện RED trước sửa, và `FIXED_VERIFIED` sau GREEN tương ứng dưới đây. HEAD sửa là `6db2bce5b728ae4bc1423fdf3041ff45413c1b9f` cộng diff worktree; **chưa có commit sửa**. Giữ nguyên thay đổi tài liệu đã có trước phiên. Không sửa DB/profile thật, không gọi provider hoặc quét Local LLM thật. Các kết quả này xác minh hợp đồng trong môi trường cô lập; không xác nhận dịch vụ/tài khoản thật hoặc browser/Desktop live.

| ID | Thay đổi và regression đã chạy | RED trước sửa (exit 1) | GREEN / lệnh nhóm |
|---|---|---|---|
| AGY-AUD-01 | DB-authoritative refresh/persist/publish; `test_aud01_06_rotation_persists_and_publishes` trong [token refresh test](../tests/atoms/test_L3_codex_token_refresh.py). Hai translations dùng snapshot cũ vẫn chỉ refresh một lần; DB/restart/snapshot và cache identity được assert. HTTP → bridge → attempt chuyển tiếp DB/store tường minh. | Sau khi gỡ prerequisite metadata: `TypeError: translate_for_attempt() got an unexpected keyword argument 'db_path'`; baseline không có owner API để persist/publish. | A: PASS; D: 70 PASS |
| AGY-AUD-02 | [translation test](../tests/atoms/test_L3_outbound_translator.py) `test_aud02_codex_initial_and_recovery_url` (3 base URL forms), giữ OpenAI URL thường; Codex headers giữ qua recovery. | URL thừa `/v1/responses`; full endpoint recovery thiếu `originator`. | A: PASS |
| AGY-AUD-03 | [CloudCode test](../tests/atoms/test_L3_cloudcode_proxy_upstream.py): gzip thực qua HTTPX AsyncByteStream cho fetchAvailableModels/listExperiments/fetchConfig, invalid JSON/array/null. HTTPX decode đúng một lần. | `BadGzipFile` ở metadata gzip. | B: 19 PASS |
| AGY-AUD-04 | Cùng CloudCode test: metadata lỗi 3 endpoints; SSE/body nhiều chunks gzip/deflate/plain; completion/early-close/cancel/read-error cleanup. Decoded body bỏ encoding/length upstream. | Response vẫn mang `content-encoding` cho body đã decode. | B: 19 PASS |
| AGY-AUD-05 | [JSONC test](../tests/atoms/test_L2_antigravity_jsonc_merge.py) `test_cli_ownership_requires_exact_router_endpoint_and_is_idempotent`; giữ khác port/host/path/remote, chỉ sửa endpoint mục tiêu. | Custom loopback entry bị xóa. | C: PASS |
| AGY-AUD-06 | `test_aud01_06_rotation_persists_and_publishes`: DB → immutable snapshot.oauth_meta → account header, không dùng field sai. | `KeyError: 'account_id'`. | A: PASS |
| AGY-AUD-07 | [CLI test](../tests/atoms/test_L4a_cli_oauth_chatgpt.py) `test_aud07_default_login_waits_and_timeout_cancels`, `test_aud07_callback_completion_saves_credential`: in-process CLI chờ callback thread, lưu temp DB, timeout cleanup. `--wait` giữ compatibility, URL stderr. | Lệnh mặc định trả `pending` trước callback. | A: PASS |
| AGY-AUD-08 | [refresh test](../tests/atoms/test_L3_codex_token_refresh.py) `test_aud08_stale_concurrent_callers_share_generation`, `test_aud08_db_callers_reload_and_failure_releases_lock`, `test_aud08_different_credentials_refresh_independently`; barrier có timeout. | Hai refresh HTTP cho stale inputs thay vì một. | A: PASS |
| AGY-AUD-09 | [HTTP test](../tests/atoms/test_L4b_http_antigravity.py) exact UI payload trên DB mới: 200, repeat no-op/đúng một reserved client, missing custom vẫn 404. [UI test](../ui/src/__tests__/antigravity.test.ts) kiểm reserved default payload. | HTTP 404 cho reserved ID trước auto-create; L1 reference validation fail. | C + E: PASS |
| AGY-AUD-10 | [selector test](../tests/atoms/test_L2_routing_selector.py) `test_simulate_local_noauth_public_paths`: success/sticky-retry/retry-failover/timeout/client-failure/no-key-failover; auth-required controls vẫn gate-block. | 6 cases: `IndexError: tuple index out of range`. | F: PASS |
| AGY-AUD-11 | [UI test](../ui/src/__tests__/antigravity.test.ts): clone disabled/alias rỗng (copy keys true/false), raw config không ghi đè, edit giữ nguyên; payload save kiểm qua mock API. | Hai clone-default cases `expected true to be false`; 3 compatibility cases đã pass. | E: 213 PASS |
| AGY-AUD-12 | [surface test](../tests/atoms/test_L2_antigravity_surface_sync.py) `test_desktop_shell_environment_is_resolver_health_scoped_and_scrubbed` (6 cases), chạy Git Bash thật với rc/home tạm; ordinary/resolver health200/503/000/child scrub và health failure; byte preservation + sync/unsync idempotent. Windows renderer probe 3 mock-health/launch cases exit0. | Env export toàn cục; thêm RED rc-preservation (6 failures) trước sửa giữ user bytes. | C: PASS |
| AGY-AUD-13 | [detector test](../tests/atoms/test_L3_local_llm_detector.py) `test_provision_local_model_id_collisions_and_rescan[same-slug,long-prefix]`, `test_provision_local_existing_leg_ids_preserves_identity`: stable hash collision fallback, IDs ≤64, giữ ID cũ/rescan. | 3 cases: `CatalogConflictError: Leg conflict: UNIQUE constraint failed: legs.id`. | F: PASS |
| AGY-AUD-14 | [OAuth flow test](../tests/atoms/test_L3_codex_oauth_flow.py) `test_aud14_access_expiry_is_independent`: ID expiry trước/sau, access opaque/expires_in, account metadata. | Access expiry thành `500`/`5000` thay vì `1000`. | A: PASS |
| AGY-AUD-15 | OAuth flow bind failure cleanup/retry/listener close; [HTTP test](../tests/atoms/test_L4b_http_oauth_chatgpt.py) mapping validation error; CLI nonzero useful error. | `OSError: synthetic port busy`, flow pending. | A: PASS |

### 9.2. Lệnh và kết quả

Tất cả lệnh dưới đây chạy từ repo root trừ E. Không cộng các invocation có overlap thành tổng unique.

**A — Codex/snapshot:** exit `0`, **73 passed, 1 deselected** (64 atom cases + 9 architecture guards). RED đầu tiên **9 failed**, exit `1`; AGY01 được tái kiểm sau prerequisite AGY06.

```powershell
C:\Python314\python.exe -m pytest -q tests/atoms/test_L3_codex_token_refresh.py tests/atoms/test_L3_codex_oauth_flow.py tests/atoms/test_L3_outbound_translator.py tests/atoms/test_L3_outbound_wire_headers.py tests/atoms/test_L1_snapshot_ram_cache.py tests/atoms/test_L4a_cli_oauth_chatgpt.py tests/atoms/test_L4b_http_oauth_chatgpt.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched" --tb=short
```

**B — CloudCode:** RED exit `1`: **13 failed, 6 passed**; GREEN exit `0`: **19 passed**.

```powershell
C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_cloudcode_proxy_upstream.py
```

**C — Sync:** RED exit `1`: **8 failed, 8 passed**; additional rc-preservation RED **6 failed, 3 deselected**; GREEN exit `0`: **17 passed**.

```powershell
python -m pytest -q tests/atoms/test_L2_antigravity_jsonc_merge.py tests/atoms/test_L2_antigravity_surface_sync.py tests/atoms/test_L1_repo_antigravity_settings.py tests/atoms/test_L4b_http_antigravity.py
```

**D — Parent request integration:** exit `0`: **70 passed**.

```powershell
python -m pytest -q tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L4b_http_proxy.py
```

**E — UI:** từ `ui`, `npm run test` exit `0`: **213 passed / 45 files**; `npm run build` exit `0` (tsc + Vite). Targeted RED `antigravity.test.ts`: **2 failed, 3 passed**, exit `1`. Targeted GREEN + screens **21 passed**; tsc standalone exit `0`. Có thông báo Lit dev mode ở test runner; production build thành công. Artifact trong `ui/dist/` (gitignored) nhúng `0.6.1`; chưa xác nhận badge browser/System Tray đang chạy.

**F — Local:** hai owned suites **34 passed**; với 8 applicable guards **42 passed, 2 deselected**, exit `0` (B9/B10 còn concurrent khi chạy; B9 sau đó đã pass trong A).

```powershell
python -m pytest -q tests/atoms/test_L2_routing_selector.py tests/atoms/test_L3_local_llm_detector.py tests/atoms/test_arch_guard.py -k "not test_b9_atom_md_approved_contract and not test_b10_ui_untouched"
```

Các guard tạm thời fail B9 do số test ATOM.md chưa cập nhật giữa các scope song song; đã sửa số thực, A cuối đạt toàn bộ 9 applicable guards. **B10 được deselect vì task có sửa UI được cho phép**, không sửa/xóa guard. Không skip regression để làm xanh.

### 9.3. Giới hạn kiểm chứng còn lại

- Chưa gọi Google/OpenAI/Antigravity thật, chưa scan runtime Local LLM thật; toàn bộ tokens/network/detection tổng hợp.
- AGY07 kiểm in-process CLI + callback thread, không chạy end-to-end CLI subprocess qua listener/browser thật.
- AGY12 thực thi Git Bash cô lập và mock Windows renderer; chưa nghiệm thu native macOS/Linux/zsh resolver lifecycle hoặc Desktop application thật.
- Chưa browser live cho clone/save hoặc badge version; Vitest kiểm form/payload và production bundle đã build. Không xác nhận server/tray đang chạy đã reload.
- Full backend/integration/E2E đã chạy lại đến xanh bằng lệnh §9.4 (`1,299 passed`, `0 failed`, exit `0`). Hai lỗi tích hợp không thuộc AGY-AUD (SSRF latency kỳ vọng và bộ đếm schema legacy) đã được sửa/đồng bộ hợp đồng; ba lỗi guard phát sinh trong quá trình vá (DNS latency `0.0 ms`, B1 `251` dòng, B9 thiếu `Passed: M/N`) cũng đã đóng.

### 9.4. Full-suite closeout

```text
Lệnh: python -m pytest -q tests/atoms tests/integration tests/e2e tests/test_design_spec.py -k "not test_b10_ui_untouched" --tb=short
Kết quả cuối: 1,299 passed, 1 deselected, exit 0 (754.63s).

Lần chạy đầy đủ đầu tiên sau vá: 1,297 passed, 2 failed, 1 deselected, exit 1.
Hai lỗi không thuộc AGY-AUD (kỳ vọng cũ, không phải hồi quy hành vi):
1. test_send_upstream_attempt_success_and_ssrf_block — kỳ vọng 0.0 ms cho ca fail-closed SSRF; code cũ trả elapsed của DNS/monitor.
2. test_legacy_db_migration_retention_size_cap_wal_and_nhctl — kỳ vọng 20 bảng trong khi schema chuẩn hiện có 21 bảng (test_L1_schema_ddl đã kỳ vọng 21).
Sửa: `SsrfBlockedError` fail-closed trả `0.0 ms` (không có attempt upstream), còn `dns_resolution_failed` giữ elapsed thật; test migration legacy đồng bộ hợp đồng 21 bảng; `upstream_http_probe/atom.py` về đúng trần 250 dòng (B1) và `ATOM.md` giữ mẫu `Passed: M/N` (B9).
Các lần chạy trung gian lần lượt phát hiện: DNS latency 0.0 ms (sửa bằng nhánh `code != "dns_resolution_failed"`), B1 251 dòng, B9 thiếu `Passed: M/N`; cả ba đã đóng.
Lần chạy đầy đủ cuối cùng: 1,299 passed / 0 failed, exit 0 — toàn bộ AGY-AUD-01..15 cùng guard B1–B10 (trừ B10 được deselect có chủ đích vì phiên này được phép sửa `ui/`) đều xanh.
```

### Modern Web Guidance

UI owner đã đọc forms guidance; thay đổi chỉ ở clone defaults/payload, giữ Light DOM/API/layout hiện hữu, không thêm dependency hoặc polyfill.

## 10. Kết quả vá bổ sung `0.6.2`

### 10.1. Phạm vi

Review diff `0.6.1` phát hiện ba lỗi bổ sung: CloudCode bỏ `content-encoding` dù HTTPX thiếu decoder và body còn nén; launcher Windows làm tách argument chứa khoảng trắng; snapshot-only Codex caller không truyền DB bỏ qua refresh. Phiên vá này xử lý ba hợp đồng trên, giữ nhánh refresh/persist/publish khi có DB và sticky credential/cache identity. Không thêm dependency, không gọi provider thật, không sửa DB/profile thật và chưa tạo commit.

### 10.2. Kiểm chứng hiện hành

- `npm run test` từ `ui`: **213 passed / 45 files**, exit `0` (48.51s). Test runner có thông báo Lit dev mode.
- `npm run build` từ `ui`: **PASS**, exit `0` (`tsc && vite build`); bundle production chứa version `0.6.2`.
- `python -m pytest -q tests/test_design_spec.py --tb=short`: **15 passed**, exit `0` (0.96s), gồm guard đồng bộ version.
- Codex translation/refresh + attempt/executor/bridge/HTTP proxy: `python -m pytest -q tests/atoms/test_L3_codex_token_refresh.py tests/atoms/test_L3_outbound_translator.py tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L4b_http_proxy.py --tb=short`: **105 passed**, exit `0` (23.05s).
- CloudCode + catalog injector + HTTP adapter: **27 passed**, exit `0` (7.34s). Singleton gzip/deflate được decode đúng một lần; encoding khác/stacked giữ raw bytes và header/length. Metadata chỉ advertise `gzip, deflate` để giữ injection trên response hợp lệ. Regression dùng Brotli fixture với decoder vắng mặt và giả lập hiện diện; không thêm dependency.
- Launcher Windows: regression chạy `cmd.exe` → launcher sinh ra → PowerShell → real `Start-Process` → Python child và assert native `sys.argv`: flag, đường dẫn có khoảng trắng/kết thúc bằng backslash, flag tiếp theo, chuỗi rỗng và argument có khoảng trắng. Chỉ stub health và thay executable đích sang Python; không mở Antigravity thật. CRT quoting nhân đôi backslash trước closing quote và escape quote nội bộ. Atom `249` dòng.
- Tổng hợp cuối: **166 passed, 1 deselected**, exit `0` (41.94s), bằng lệnh dưới đây. B1–B9 đều PASS; chỉ loại B10 do worktree đã có UI source thay đổi từ bản vá `0.6.1`, cộng các file version UI bắt buộc. Không sửa/xóa guard, không dùng số liệu full-suite `0.6.1` thay cho kết quả hiện hành.

```powershell
python -m pytest -q tests/atoms/test_L2_antigravity_surface_sync.py tests/atoms/test_L3_cloudcode_proxy_upstream.py tests/atoms/test_L3_cloudcode_catalog_injector.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/atoms/test_L3_codex_token_refresh.py tests/atoms/test_L3_outbound_translator.py tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched" --tb=short
```

Các nhóm kiểm tra trên có overlap, không cộng thành tổng unique. Regression CloudCode/snapshot-only đã RED trước sửa rồi GREEN sau sửa; launcher qua revision để kiểm native argv và trailing backslash. Các lỗi B1/B8 xuất hiện khi các scope còn đang sửa song song đã được đóng ở invocation tổng hợp cuối. `git diff --check` PASS; cảnh báo LF→CRLF chỉ là chính sách line ending của Git.

### 10.3. Giới hạn

Chưa chạy lại full backend/E2E toàn repo cho `0.6.2`; phạm vi hiện hành là 166 test tổng hợp đúng các đường bị ảnh hưởng và 213 UI test. Chưa nghiệm thu bằng tài khoản Google/OpenAI, Antigravity Desktop thật hoặc badge/System Tray đang chạy. UI source giữ nguyên trong phiên vá bổ sung; build lại theo quy tắc đồng bộ version.
