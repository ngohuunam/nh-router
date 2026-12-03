"""Reproducible FL-AUD-02 benchmark; isolated temporary SQLite only.

Run the same command before and after changing the writer/read model:
C:\\Python314\\python.exe scripts/benchmark-flying-log-publication.py --history 20000 --batch 64 --label before
No live database, providers, subscriber, or limit rules are used.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import platform
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter
from app.atoms.L1_persistence.sqlite_tx import transaction


async def measure(db: Path, batch: int) -> dict:
    writer = AsyncSqliteLogWriter(db, batch_size=batch, maxsize=max(128, batch * 2))
    await writer.start()
    events = []
    futures = [asyncio.get_running_loop().create_future() for _ in range(batch)]
    started = time.perf_counter()
    for i, future in enumerate(futures):
        assert writer.enqueue_request_bundle(
            {'request_id': f'new-{i}', 'session_id': 'benchmark-session', 'turn_id': 'benchmark-turn',
             'status_code': 200, 'input_tokens': 100, 'output_tokens': 10},
            done_fut=future, on_request_logged=events.append,
        )
    ids = await asyncio.wait_for(asyncio.gather(*futures), 600)
    ack_s = time.perf_counter() - started
    stats = await writer.flush_and_close(timeout_s=600)
    total_s = time.perf_counter() - started
    assert all(isinstance(pk, int) for pk in ids)
    assert len(events) == batch and stats['dropped'] == 0
    assert [ev['data']['request_id'] for ev in events] == [f'new-{i}' for i in range(batch)]
    revisions = [ev['data']['request']['revision'] for ev in events]
    assert revisions == sorted(revisions)
    return {'ack_all_s': ack_s, 'publication_and_close_s': total_s,
            'events': len(events), 'flushed': stats['flushed'], 'dropped': stats['dropped']}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history', type=int, default=20000)
    parser.add_argument('--batch', type=int, default=64)
    parser.add_argument('--label', default='current')
    args = parser.parse_args()
    assert args.history >= 1 and args.batch >= 1
    with tempfile.TemporaryDirectory(prefix='nh-publication-benchmark-') as folder:
        db = Path(folder) / 'benchmark.db'
        init_database(db)
        with transaction(db) as conn:
            seed = record_request_log(conn, {
                'request_id': 'history-0', 'session_id': 'benchmark-session', 'turn_id': 'benchmark-turn',
                'status_code': 200, 'input_tokens': 100, 'output_tokens': 10,
            })
            columns = [row[1] for row in conn.execute('PRAGMA table_info(request_logs)') if row[1] != 'id']
            projection = ','.join('?' if column == 'request_id' else column for column in columns)
            sql = f'INSERT INTO request_logs ({",".join(columns)}) SELECT {projection} FROM request_logs WHERE id = ?'
            conn.executemany(sql, ((f'history-{i}', seed) for i in range(1, args.history)))
        result = asyncio.run(measure(db, args.batch))
    print(json.dumps({'label': args.label, 'python': platform.python_version(), 'platform': platform.platform(),
                      'history': args.history, 'batch': args.batch, 'limit_rules': 0, **result}, sort_keys=True))


if __name__ == '__main__':
    main()
