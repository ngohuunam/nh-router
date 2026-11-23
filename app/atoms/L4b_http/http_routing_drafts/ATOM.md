# ATOM: L4b_http/http_routing_drafts

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_routing_drafts.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Cung cấp `router` quản lý vòng đời routing drafts (`POST /api/routing/drafts`, `GET .../diff`, `POST .../ops`, `POST .../validate`, `POST .../simulate`, `POST .../commit`, `DELETE /api/routing/drafts/{draft_id}`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `router: APIRouter`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 67` dòng (`Rule B1`), `Tx: none` (`Rule B6`).
- `commit` phát SSE `"routing_committed"`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_routing_drafts.py`
- Passed: `2/2` PASS (`atom.py`: `67` lines)
