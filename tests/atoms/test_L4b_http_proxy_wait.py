"""Offline cancellation contract while proxy waits for buffered upstream."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest


def test_wait_preserves_result_and_releases_receive() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        stopped = asyncio.Event()

        async def receive():
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        async def operation():
            await asyncio.sleep(0)
            return "same-result"

        result = await await_proxy_bridge(SimpleNamespace(receive=receive), operation())
        assert result == "same-result" and stopped.is_set()

    asyncio.run(run())


def test_disconnect_cancels_upstream_and_waits_for_cleanup() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        started, cleaned = asyncio.Event(), asyncio.Event()

        async def receive():
            await started.wait()
            return {"type": "http.disconnect"}

        async def operation():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                cleaned.set()

        with pytest.raises(asyncio.CancelledError):
            await await_proxy_bridge(SimpleNamespace(receive=receive), operation())
        assert cleaned.is_set()

    asyncio.run(run())


def test_parent_cancellation_cleans_operation_and_watcher() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        started, cleaned, watcher_closed = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def receive():
            try:
                await asyncio.Event().wait()
            finally:
                watcher_closed.set()

        async def operation():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                cleaned.set()

        task = asyncio.create_task(await_proxy_bridge(SimpleNamespace(receive=receive), operation()))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert cleaned.is_set() and watcher_closed.is_set()

    asyncio.run(run())


def test_disconnect_racing_completed_bridge_closes_untransferred_iterator() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        state = {"closed": False}

        class Iterator:
            async def aclose(self):
                state["closed"] = True

        async def receive():
            return {"type": "http.disconnect"}

        async def operation():
            return SimpleNamespace(stream_iter=Iterator())

        with pytest.raises(asyncio.CancelledError):
            await await_proxy_bridge(SimpleNamespace(receive=receive), operation())
        assert state["closed"]

    asyncio.run(run())


def test_disabled_monitor_preserves_original_await_path() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        async def receive():
            raise AssertionError("disabled policy must not read receive")

        async def operation():
            return "default-live"

        assert await await_proxy_bridge(SimpleNamespace(receive=receive), operation(), monitor=False) == "default-live"

    asyncio.run(run())


def test_operation_error_preserves_original_exception() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        async def receive():
            await asyncio.Event().wait()

        async def operation():
            raise ValueError("original-error")

        with pytest.raises(ValueError, match="original-error"):
            await await_proxy_bridge(SimpleNamespace(receive=receive), operation())

    asyncio.run(run())


def test_parent_cancel_during_watcher_cleanup_closes_untransferred_result() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        closing, release = asyncio.Event(), asyncio.Event()
        closed = []

        class Iterator:
            async def aclose(self):
                closed.append('iterator')

        async def receive():
            try:
                await asyncio.Event().wait()
            finally:
                closing.set()
                await release.wait()
                closed.append('watcher')

        async def operation():
            return SimpleNamespace(stream_iter=Iterator())

        parent = asyncio.create_task(await_proxy_bridge(SimpleNamespace(receive=receive), operation()))
        await asyncio.wait_for(closing.wait(), 1)
        parent.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await parent
        assert closed == ['watcher', 'iterator']

    asyncio.run(run())


def test_already_disconnected_does_not_dispatch() -> None:
    from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

    async def run():
        events = []

        async def receive():
            return {'type': 'http.disconnect'}

        async def operation():
            events.append('dispatch')

        with pytest.raises(asyncio.CancelledError):
            await await_proxy_bridge(SimpleNamespace(receive=receive), operation(), on_disconnect=lambda: events.append('gone'))
        assert events == ['gone']

    asyncio.run(run())
