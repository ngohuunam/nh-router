from __future__ import annotations

import time

from app.db.db_atoms.repo_dashboard_metrics import query_dashboard_summary
from app.db.db_atoms.repo_logs_query_and_turns import query_requests_paginated
from app.db.db_atoms.schema_ddl import seed_default_state
from app.db.storage import StorageManager


def test_benchmark_300k_logs_query_and_dashboard() -> None:
    """Chèn nhanh 300.000 dòng request_logs bằng executemany và đo độ trễ truy vấn phân trang + metrics."""
    st = StorageManager(":memory:")
    with st.transaction() as conn:
        seed_default_state(conn)
        now = time.time()
        rows = [
            (
                f"req_{i:06d}", now - (i % 80000), f"sess_{i % 500}", f"turn_{i % 1000}",
                "cli-assistant", "CLI Assistant", "TEXT_TOOL", "tpl-chuan", "Chuẩn",
                "prov-1", "A-1", "gpt-4o-mini", "openai", 1, "A-1", "A-1",
                "success" if i % 10 else "final_error", 200 if i % 10 else 502,
                "" if i % 10 else "5xx", "", 100, 40 if i % 2 == 0 else 0, 0, 50, 190,
                12.5, 25.0, 12.5, 120.0, "fp1", "sk-••1111", 0, 1.0,
                "unverified", "", "", "", "ph1", -1.0, "hello", "",
            )
            for i in range(300_000)
        ]
        conn.executemany(
            """INSERT INTO request_logs (
                request_id, timestamp, session_id, turn_id, client_id, client_label,
                request_type, template_id, template_name, provider_id, leg_id, model_id,
                protocol, config_version, path_summary, path_full, outcome_category, status_code,
                final_error_class, final_error_message, input_tokens, cached_tokens,
                predicted_cached_tokens, output_tokens, total_tokens, cost_vnd, official_cost_vnd,
                saved_vnd, latency_ms, key_fingerprint, key_masked, is_off_peak, peak_multiplier,
                verification_status, verification_note, provider_request_id, client_request_id,
                prefix_hash, since_prev_request_s, user_prompt, route_reason
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            rows,
        )

    with st.read_conn() as conn:
        t0 = time.perf_counter()
        page = query_requests_paginated(conn, filters={}, page=1, page_size=25)
        q_ms = (time.perf_counter() - t0) * 1000.0
        assert len(page["items"]) == 25

        t1 = time.perf_counter()
        metrics = query_dashboard_summary(conn, window_seconds=86400)
        m_ms = (time.perf_counter() - t1) * 1000.0
        assert metrics["kpis"]["cache_hit"]["total_requests"] == 300_000
        assert q_ms < 5000.0
        assert m_ms < 5000.0
    st.close()
