from __future__ import annotations

import time

from app.db.db_atoms.repo_dashboard_metrics import query_dashboard_summary
from app.db.db_atoms.repo_logs_query_and_turns import query_requests_paginated
from app.db.db_atoms.schema_ddl import seed_default_state
from app.db.storage import StorageManager


def test_benchmark_300k_logs_query_and_dashboard() -> None:
    """Chèn nhanh 300.000 dòng request_logs bằng SQLite CTE (rebuild index sau insert) và đo độ trễ truy vấn."""
    st = StorageManager(":memory:")
    with st.transaction() as conn:
        seed_default_state(conn)
        idx_defs = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name='request_logs' AND sql IS NOT NULL"
        ).fetchall()
        for idx in idx_defs:
            conn.execute(f"DROP INDEX IF EXISTS {idx['name']}")
        now = time.time()
        conn.execute(
            """WITH RECURSIVE seq(i) AS (
                SELECT 0
                UNION ALL
                SELECT i + 1 FROM seq WHERE i < 299999
            )
            INSERT INTO request_logs (
                request_id, timestamp, session_id, turn_id, client_id, client_label,
                request_type, template_id, template_name, provider_id, leg_id, model_id,
                protocol, config_version, path_summary, path_full, outcome_category, status_code,
                final_error_class, final_error_message, input_tokens, cached_tokens,
                predicted_cached_tokens, output_tokens, total_tokens, cost_vnd, official_cost_vnd,
                saved_vnd, latency_ms, key_fingerprint, key_masked, is_off_peak, peak_multiplier,
                verification_status, verification_note, provider_request_id, client_request_id,
                prefix_hash, since_prev_request_s, user_prompt, route_reason
            )
            SELECT
                printf('req_%06d', i),
                ? - (i % 80000),
                'sess_' || (i % 500),
                'turn_' || (i % 1000),
                'cli-assistant', 'CLI Assistant', 'TEXT_TOOL', 'tpl-chuan', 'Chuẩn',
                'prov-1', 'A-1', 'gpt-4o-mini', 'openai', 1, 'A-1', 'A-1',
                CASE WHEN i % 10 != 0 THEN 'success' ELSE 'final_error' END,
                CASE WHEN i % 10 != 0 THEN 200 ELSE 502 END,
                CASE WHEN i % 10 != 0 THEN '' ELSE '5xx' END,
                '',
                100,
                CASE WHEN i % 2 = 0 THEN 40 ELSE 0 END,
                0, 50, 190,
                12.5, 25.0, 12.5, 120.0, 'fp1', 'sk-••1111', 0, 1.0,
                'unverified', '', '', '', 'ph1', -1.0, 'hello', ''
            FROM seq""",
            (now,),
        )
        for idx in idx_defs:
            conn.execute(idx["sql"])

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
