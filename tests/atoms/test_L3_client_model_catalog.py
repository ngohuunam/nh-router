"""Behavioral contract for Client-scoped catalogs; all secrets and I/O are synthetic."""
from __future__ import annotations

import importlib
from dataclasses import replace
from types import MappingProxyType, SimpleNamespace

import anyio
import httpx
import pytest

from app.atoms.L1_persistence.snapshot_records import (
    RoutingSnapshot, SnapshotClient, SnapshotCredential, SnapshotLeg,
    SnapshotProvider, SnapshotTemplate,
)
from app.atoms.L3_protocol_bridge.client_model_catalog import (
    ClientModelCatalogError, list_client_models,
)
from app.atoms.L3_protocol_bridge.upstream_model_catalog import ModelCatalogResult

catalog = importlib.import_module("app.atoms.L3_protocol_bridge.client_model_catalog.atom")


def _provider(pid="p1", **changes):
    return replace(SnapshotProvider(
        id=pid, name=pid, prefix="", base_url=f"https://{pid}.invalid/v1",
        protocol="openai", auth_mode="api_key", billing_mode="unknown", status="active",
        balance_api_path="", poll_interval_sec=60, last_balance_vnd=None,
        quota_unit="", quota_limit=0, reset_day=1, quota_exhausted_until=0,
        protocol_capabilities=MappingProxyType({}), extra=MappingProxyType({}),
    ), **changes)


def _credential(lid, secret, *, cid=None, **changes):
    return replace(SnapshotCredential(
        cred_id=cid or f"cred-{lid}", leg_id=lid, cred_type="api_key", label="fixture",
        secret_ciphertext=f"fixture:{secret}", masked_value="***", key_fingerprint="",
        key_generation=1, oauth_email="", oauth_refresh_ciphertext="", oauth_expires_at=0,
        status="active", cooldown_until=0, sort_order=0,
    ), **changes)


def _leg(lid, secret="key-one", *, pid="p1", credentials=None, **changes):
    return replace(SnapshotLeg(
        id=lid, provider_id=pid, name=lid, model_id=f"configured-only-{lid}",
        enabled=True, entity_revision=1, key_generation=1,
        capabilities=MappingProxyType({}), catalog_capabilities=MappingProxyType({}),
        protocol_capabilities=MappingProxyType({}), max_context=0, allow_context_up_to=0,
        max_output=0, allow_output_up_to=0, time_windows=(), error_script_preset="standard",
        error_script=MappingProxyType({}), pricing=MappingProxyType({}),
        credentials=(_credential(lid, secret),) if credentials is None else credentials,
    ), **changes)


def _template(tid, *lids, items=()):
    return SnapshotTemplate(id=tid, name=tid, sort_order=0, leg_ids=lids, items=items)


def _snapshot(legs=(), *, providers=None, templates=None, assignments=None, policies=None):
    clients = {
        cid: SnapshotClient(
            id=cid, name=cid, token_hash=f"hash-{cid}", token_ciphertext=f"client-token-{cid}",
            token_masked="***", enabled=True, is_internal=False,
            assignments=MappingProxyType({}),
        ) for cid in ("client-a", "client-b")
    }
    templates = tuple(templates) if templates is not None else (_template("root", *(l.id for l in legs)),)
    providers = tuple(providers) if providers is not None else (_provider(),)
    return RoutingSnapshot(
        version=1, catalog_rev=1, built_at=0,
        providers_by_id=MappingProxyType({p.id: p for p in providers}),
        legs_by_id=MappingProxyType({leg.id: leg for leg in legs}),
        credentials_by_id=MappingProxyType({c.cred_id: c for leg in legs for c in leg.credentials}),
        templates=templates, templates_by_id=MappingProxyType({t.id: t for t in templates}),
        template_legs=MappingProxyType({t.id: t.leg_ids for t in templates}),
        clients_by_id=MappingProxyType(clients), token_hash_map=MappingProxyType({}),
        assignments=MappingProxyType(
            {("client-a", "TEXT_TOOL"): "root"} if assignments is None else assignments
        ), route_policies=MappingProxyType(policies or {}),
    )


@pytest.fixture(autouse=True)
def upstream(monkeypatch):
    state = SimpleNamespace(models={}, calls=[], timeouts=[], decrypted=[])

    def decrypt(credential):
        ciphertext = credential["secret_ciphertext"]
        assert ciphertext.startswith("fixture:"), "Only synthetic credentials may be decrypted"
        state.decrypted.append(credential["leg_id"])
        return ciphertext.removeprefix("fixture:")

    async def fetch(provider, leg, credential, secret, timeout_s=30.0):
        assert leg["provider_id"] == provider["id"]
        assert credential["leg_id"] == leg["id"]
        assert not secret.startswith("client-token-")
        state.calls.append((provider["id"], leg["id"], secret))
        state.timeouts.append(timeout_s)
        return ModelCatalogResult(state.models[(provider["id"], secret)])

    monkeypatch.setattr(catalog, "decrypt_credential_secret", decrypt)
    monkeypatch.setattr(catalog, "list_upstream_models", fetch)
    return state


def _ids(models):
    return [model["id"] for model in models]


async def test_union_preserves_provider_key_pairing_and_exact_model_ids(upstream):
    snapshot = _snapshot(
        (_leg("first"), _leg("same-key"), _leg("other-key", "key-two"), _leg("other-provider", pid="p2")),
        providers=(_provider(), _provider("p2")),
    )
    upstream.models.update({
        ("p1", "key-one"): ("shared", "Model-A", "shared"),
        ("p1", "key-two"): ("shared", "model-a", "only-key-two"),
        ("p2", "key-one"): ("only-p2", "Model-A"),
    })
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert result == [
        {"id": mid, "object": "model", "created": 0, "owned_by": "nh-router"}
        for mid in ("shared", "Model-A", "model-a", "only-key-two", "only-p2")
    ]
    assert upstream.calls == [
        ("p1", "first", "key-one"), ("p1", "other-key", "key-two"),
        ("p2", "other-provider", "key-one"),
    ]


async def test_every_distinct_credential_on_one_leg_is_queried(upstream):
    creds = (_credential("leg", "one", cid="one"), _credential("leg", "two", cid="two"))
    snapshot = _snapshot((_leg("leg", credentials=creds),))
    upstream.models.update({("p1", "one"): ("one-only",), ("p1", "two"): ("two-only",)})
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == ["one-only", "two-only"]
    assert upstream.calls == [("p1", "leg", "one"), ("p1", "leg", "two")]


@pytest.mark.parametrize("assignment_owner", ["snapshot", "client"])
async def test_all_four_default_assignment_types_are_discovered(upstream, assignment_owner):
    kinds = ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO")
    snapshot = _snapshot(
        tuple(_leg(kind, kind) for kind in kinds),
        templates=tuple(_template(kind, kind) for kind in kinds),
        assignments={("client-a", kind): kind for kind in kinds} if assignment_owner == "snapshot" else {},
    )
    client = snapshot.clients_by_id["client-a"]
    if assignment_owner == "client":
        client = replace(client, assignments=MappingProxyType({kind: kind for kind in kinds}))
    upstream.models.update({("p1", kind): (f"upstream-{kind}",) for kind in kinds})
    assert _ids(await list_client_models(snapshot, client)) == [f"upstream-{kind}" for kind in kinds]
    assert len(upstream.calls) == 4


async def test_client_isolation_and_each_call_fetches_a_fresh_catalog(upstream):
    snapshot = _snapshot(
        (_leg("a", "a-key"), _leg("b", "b-key", pid="p2"), _leg("unassigned", "forbidden")),
        providers=(_provider(), _provider("p2")),
        templates=(_template("a", "a"), _template("b", "b"), _template("global", "unassigned")),
        assignments={("client-a", "TEXT_TOOL"): "a", ("client-b", "TEXT_TOOL"): "b"},
    )
    upstream.models.update({("p1", "a-key"): ("a-only",), ("p2", "b-key"): ("b-only",)})
    assert _ids(await list_client_models(snapshot, snapshot.clients_by_id["client-a"])) == ["a-only"]
    assert _ids(await list_client_models(snapshot, snapshot.clients_by_id["client-b"])) == ["b-only"]
    upstream.models[("p1", "a-key")] = ("a-refreshed",)
    assert _ids(await list_client_models(snapshot, snapshot.clients_by_id["client-a"])) == ["a-refreshed"]
    assert upstream.calls == [("p1", "a", "a-key"), ("p2", "b", "b-key"), ("p1", "a", "a-key")]


async def test_nested_subchains_and_only_enabled_valid_client_policy_sources(upstream):
    templates = (
        _template("root", items=({"type": "template", "template_id": "middle"},)),
        _template("middle", items=({"type": "template", "template_id": "leaf"},)),
        _template("leaf", items=(
            {"type": "leg", "leg_id": "nested"},
            {"type": "leg", "leg_id": "forbidden", "enabled": False},
        )),
        _template("policy", "policy"), _template("hidden", "forbidden"),
    )
    valid = {"template_id": "policy", "model_aliases": ["route-alias"]}
    hidden = {"template_id": "hidden", "model_aliases": ["must-not-appear"]}
    snapshot = _snapshot(
        (_leg("nested", "nested"), _leg("policy", "policy"), _leg("forbidden", "forbidden")),
        templates=templates, policies={
            "client-a": {"TEXT_TOOL": (
                valid, {**hidden, "enabled": False}, {**hidden, "enabled": "yes"},
                {**hidden, "priority": -1}, {**hidden, "model_aliases": [" invalid "]},
                {**hidden, "template_id": "missing"},
            ), "AUDIO": (hidden,)},
            "client-b": {"TEXT_TOOL": (hidden,)},
        },
    )
    upstream.models.update({("p1", "nested"): ("nested-model",), ("p1", "policy"): ("policy-model",)})
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == ["nested-model", "policy-model", "route-alias"]
    assert upstream.calls == [("p1", "nested", "nested"), ("p1", "policy", "policy")]


@pytest.mark.parametrize("unavailable", ["occurrence", "leg", "provider", "missing-leg", "missing-provider"])
async def test_disabled_or_missing_sources_are_never_queried(upstream, unavailable):
    leg = _leg("unavailable")
    provider = _provider()
    if unavailable == "leg":
        leg = replace(leg, enabled=False)
    if unavailable == "provider":
        provider = replace(provider, status="inactive")
    snapshot = _snapshot(
        () if unavailable == "missing-leg" else (leg,),
        providers=() if unavailable == "missing-provider" else (provider,),
        templates=(_template("root", items=({
            "type": "leg", "leg_id": "unavailable", "enabled": unavailable != "occurrence",
        },)),),
    )
    assert await list_client_models(snapshot, snapshot.clients_by_id["client-a"]) == []
    assert upstream.calls == []
    assert upstream.decrypted == []


@pytest.mark.parametrize(("status", "until", "usable"), [
    ("active", 0, True), ("cooldown", 0, True),
    ("disabled", 0, False), ("dead", 0, False),
    ("cooldown", 1e20, False), ("active", 1e20, False),
])
async def test_credential_availability_semantics_are_preserved(upstream, status, until, usable):
    credential = _credential("leg", "key", status=status, cooldown_until=until)
    snapshot = _snapshot((_leg("leg", credentials=(credential,)),))
    upstream.models[("p1", "key")] = ("available",)
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == (["available"] if usable else [])
    assert upstream.calls == ([("p1", "leg", "key")] if usable else [])
    assert snapshot.credentials_by_id[credential.cred_id] == credential
    assert (credential.status, credential.cooldown_until) == (status, until)


async def test_auth_optional_no_key_sources_are_deduplicated_without_decryption(upstream):
    snapshot = _snapshot(
        (_leg("local-one", credentials=()), _leg("local-two", credentials=())),
        providers=(_provider(extra=MappingProxyType({"auth_optional": True})),),
    )
    upstream.models[("p1", "")] = ("local-model",)
    assert _ids(await list_client_models(snapshot, snapshot.clients_by_id["client-a"])) == ["local-model"]
    assert upstream.calls == [("p1", "local-one", "")]
    assert upstream.decrypted == []


async def test_auth_optional_does_not_resurrect_an_explicitly_disabled_key(upstream):
    snapshot = _snapshot(
        (_leg("local", credentials=(_credential("local", "disabled", status="disabled"),)),),
        providers=(_provider(extra=MappingProxyType({"auth_optional": True})),),
    )
    assert await list_client_models(snapshot, snapshot.clients_by_id["client-a"]) == []
    assert upstream.calls == []


@pytest.mark.parametrize("has_alias", [False, True])
async def test_no_eligible_source_returns_only_valid_client_aliases(upstream, has_alias):
    snapshot = _snapshot(
        (_leg("disabled", enabled=False), _leg("global", "forbidden")),
        templates=(_template("root", "disabled"), _template("global", "global")),
        policies={"client-a": {"TEXT_TOOL": (
            {"template_id": "root", "model_aliases": ["client-alias"]},
        )}} if has_alias else {},
    )
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == (["client-alias"] if has_alias else [])
    assert upstream.calls == []


async def test_upstream_alias_collision_keeps_exact_id_deduplication(upstream):
    snapshot = _snapshot((_leg("leg"),), policies={"client-a": {"TEXT_TOOL": (
        {"template_id": "root", "model_aliases": ["Alias", "extra-alias"]},
    )}})
    upstream.models[("p1", "key-one")] = ("Alias", "alias", "Alias")
    assert _ids(await list_client_models(snapshot, snapshot.clients_by_id["client-a"])) == [
        "Alias", "alias", "extra-alias",
    ]


@pytest.mark.parametrize("failure", ["http", "network", "parse", "timeout"])
@pytest.mark.parametrize("failed_first", [False, True])
async def test_failed_source_before_or_after_healthy_preserves_catalog(
    monkeypatch, upstream, failure, failed_first, caplog,
):
    legs = (_leg("good", "good"), _leg("bad", "bad"))
    snapshot = _snapshot(tuple(reversed(legs)) if failed_first else legs)
    calls = []
    private = "fixture-secret https://private.invalid/path?token=fixture-token"
    request = httpx.Request("GET", "https://private.invalid/models")
    error = {
        "http": httpx.HTTPStatusError(private, request=request, response=httpx.Response(503)),
        "network": httpx.ConnectError(private, request=request),
        "parse": ValueError(private),
        "timeout": httpx.ReadTimeout(private, request=request),
    }[failure]

    async def fetch(provider, leg, credential, secret, **kwargs):
        calls.append(secret)
        if secret == "bad":
            raise error
        return ModelCatalogResult(("healthy-model",))

    monkeypatch.setattr(catalog, "list_upstream_models", fetch)
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == ["healthy-model"]
    assert calls == (["bad", "good"] if failed_first else ["good", "bad"])
    assert all(value not in repr(result) + caplog.text for value in (
        "fixture-secret", "private.invalid", "fixture-token",
    ))


@pytest.mark.parametrize("has_alias", [False, True])
async def test_all_failed_sources_return_only_client_aliases_or_empty(
    monkeypatch, upstream, has_alias, caplog,
):
    snapshot = _snapshot((_leg("one", "one"), _leg("two", "two")), policies={
        "client-a": {"TEXT_TOOL": (
            {"template_id": "root", "model_aliases": ["client-alias"]},
        )},
        "client-b": {"TEXT_TOOL": (
            {"template_id": "root", "model_aliases": ["other-client-alias"]},
        )},
    } if has_alias else {})
    calls = []

    async def fetch(provider, leg, credential, secret, **kwargs):
        calls.append(secret)
        raise RuntimeError("private-fixture-secret https://private.invalid/models")

    monkeypatch.setattr(catalog, "list_upstream_models", fetch)
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == (["client-alias"] if has_alias else [])
    assert calls == ["one", "two"]
    assert "private-fixture-secret" not in repr(result) + caplog.text
    assert "private.invalid" not in repr(result) + caplog.text


@pytest.mark.parametrize("has_healthy", [False, True])
async def test_corrupt_credential_is_skipped_without_losing_healthy_sources_or_aliases(
    monkeypatch, upstream, has_healthy, caplog,
):
    legs = (_leg("corrupt", "corrupt"),)
    if has_healthy:
        legs += (_leg("healthy", "healthy"),)
    snapshot = _snapshot(legs, policies={"client-a": {"TEXT_TOOL": (
        {"template_id": "root", "model_aliases": ["client-alias"]},
    )}})
    actual_decrypt = catalog.decrypt_credential_secret
    attempted = []

    def decrypt(credential):
        attempted.append(credential["leg_id"])
        if credential["leg_id"] == "corrupt":
            raise ValueError("private-fixture-ciphertext")
        return actual_decrypt(credential)

    monkeypatch.setattr(catalog, "decrypt_credential_secret", decrypt)
    upstream.models[("p1", "healthy")] = ("healthy-model",)
    result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == (["healthy-model", "client-alias"] if has_healthy else ["client-alias"])
    assert attempted == (["corrupt", "healthy"] if has_healthy else ["corrupt"])
    assert upstream.calls == ([("p1", "healthy", "healthy")] if has_healthy else [])
    assert "private-fixture-ciphertext" not in repr(result) + caplog.text


async def test_source_order_wins_when_sources_complete_in_reverse_order(monkeypatch, upstream):
    snapshot = _snapshot(tuple(_leg(name, name) for name in ("first", "second", "third")))
    release_first, release_second = anyio.Event(), anyio.Event()
    finished = []

    async def fetch(provider, leg, credential, secret, **kwargs):
        if secret == "first":
            await release_first.wait()
        elif secret == "second":
            await release_second.wait()
            release_first.set()
        else:
            release_second.set()
        finished.append(secret)
        return ModelCatalogResult((secret, "shared"))

    monkeypatch.setattr(catalog, "list_upstream_models", fetch)
    with anyio.fail_after(2):
        result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert finished == ["third", "second", "first"]
    assert _ids(result) == ["first", "shared", "second", "third"]


async def test_shared_thirty_second_deadline_keeps_healthy_result_and_closes_all_pending(
    monkeypatch, upstream,
):
    names = ("waiting-first", "healthy", "waiting-last")
    snapshot = _snapshot(tuple(_leg(name, name) for name in names), policies={
        "client-a": {"TEXT_TOOL": (
            {"template_id": "root", "model_aliases": ["client-alias"]},
        )},
    })
    real_move_on_after = anyio.move_on_after
    all_started = anyio.Event()
    deadlines, source_deadlines, timeouts = [], [], []
    started, closed, cancelled, tasks = set(), set(), set(), set()
    cancelled_type = anyio.get_cancelled_exc_class()

    def accelerated_deadline(seconds, *args, **kwargs):
        deadlines.append(seconds)
        return real_move_on_after(seconds / 300, *args, **kwargs)

    async def fetch(provider, leg, credential, secret, timeout_s):
        started.add(secret)
        tasks.add(anyio.get_current_task().id)
        source_deadlines.append(anyio.current_effective_deadline())
        timeouts.append(timeout_s)
        if len(started) == len(names):
            all_started.set()
        try:
            if secret == "healthy":
                await all_started.wait()
                return ModelCatalogResult(("healthy-model",))
            await anyio.sleep_forever()
        except cancelled_type:
            cancelled.add(secret)
            raise
        finally:
            with anyio.CancelScope(shield=True):
                await anyio.lowlevel.checkpoint()
                closed.add(secret)

    monkeypatch.setattr(anyio, "move_on_after", accelerated_deadline)
    monkeypatch.setattr(catalog, "list_upstream_models", fetch)
    with anyio.fail_after(2):
        result = await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert _ids(result) == ["healthy-model", "client-alias"]
    assert deadlines == [30.0]
    assert timeouts == [30.0] * len(names)
    assert len(set(source_deadlines)) == 1
    assert started == closed == set(names)
    assert cancelled == {"waiting-first", "waiting-last"}
    assert tasks.isdisjoint(task.id for task in anyio.get_running_tasks())


async def test_external_cancellation_propagates_after_all_pending_requests_close(monkeypatch, upstream):
    snapshot = _snapshot((_leg("waiting-one", "one"), _leg("waiting-two", "two")))
    entered = anyio.Event()
    calls, outcomes = [], []
    closed, tasks = set(), set()
    cancelled = anyio.get_cancelled_exc_class()

    async def fetch(provider, leg, credential, secret, **kwargs):
        calls.append(leg["id"])
        tasks.add(anyio.get_current_task().id)
        if len(calls) == 2:
            entered.set()
        try:
            await anyio.sleep_forever()
        finally:
            with anyio.CancelScope(shield=True):
                await anyio.lowlevel.checkpoint()
                closed.add(leg["id"])

    async def run():
        try:
            await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
            outcomes.append("returned-success")
        except BaseException as exc:
            outcomes.append(type(exc))
            assert closed == {"waiting-one", "waiting-two"}
            raise

    monkeypatch.setattr(catalog, "list_upstream_models", fetch)
    with anyio.fail_after(2):
        async with anyio.create_task_group() as group:
            group.start_soon(run)
            await entered.wait()
            group.cancel_scope.cancel()
    assert closed == {"waiting-one", "waiting-two"}
    assert outcomes == [cancelled]
    assert calls == ["waiting-one", "waiting-two"]
    assert tasks.isdisjoint(task.id for task in anyio.get_running_tasks())


async def test_internal_failure_still_returns_only_generic_error(monkeypatch, upstream, caplog):
    snapshot = _snapshot((_leg("unused"),))

    def invalid_snapshot(*args):
        raise RuntimeError("fixture-secret https://private.invalid/path?token=fixture-token")

    monkeypatch.setattr(catalog, "_template_ids", invalid_snapshot)
    with pytest.raises(ClientModelCatalogError) as caught:
        await list_client_models(snapshot, snapshot.clients_by_id["client-a"])
    assert (caught.value.status_code, caught.value.code) == (502, "upstream_model_listing_failed")
    assert str(caught.value) == "Unable to list Client models."
    assert caught.value.__suppress_context__
    assert all(value not in str(caught.value) + repr(caught.value) + caplog.text for value in (
        "fixture-secret", "private.invalid", "fixture-token",
    ))
    assert upstream.calls == []
