import { afterEach, describe, expect, it, vi } from "vitest";
import "../main";
import "../screens/screen-logs";
import type { NhScreenLogs } from "../screens/screen-logs";

const BASE_ITEM = {
  request_id: "req-base",
  trace_id: "tr-base",
  session_id: "s1",
  turn_id: "t1",
  timestamp: 1700000000,
  client_id: "c1",
  client_label: "Cursor",
  provider_id: "p1",
  leg_id: "A-1",
  request_type: "TEXT_TOOL",
  src_proto: "openai",
  protocol: "anthropic",
  model_id: "claude-sonnet-4",
  path_summary: "A-1",
  outcome_category: "success",
  status_code: 200,
  final_error_message: "",
  latency_ms: 100,
  input_tokens: 100,
  cached_tokens: 0,
  output_tokens: 50,
  total_tokens: 150,
  cost_vnd: 10,
  cache_pct: 0,
  drift_count: 0,
  tags: [],
};

function makeBundle(requestId: string, revision: number, over: Record<string, unknown> = {}) {
  const request = {
    id: revision,
    request_id: requestId,
    trace_id: `tr-${requestId}`,
    session_id: "s1",
    turn_id: "t1",
    session_source: "headers",
    turn_source: "headers",
    timestamp: 1700000100 + revision,
    client_id: "c1",
    client_label: "Cursor",
    provider_id: "p1",
    leg_id: "A-1",
    model_id: "claude-sonnet-4",
    request_type: "TEXT_TOOL",
    src_proto: "openai",
    protocol: "anthropic",
    path_summary: "A-1",
    config_version: 3,
    status_code: 200,
    outcome_category: "success",
    final_error_class: "",
    final_error_message: "",
    input_tokens: 200,
    output_tokens: 80,
    cached_tokens: 50,
    cache_write_tokens: 0,
    reasoning_tokens: 0,
    total_tokens: 280,
    cache_pct: 25,
    billing_certainty: "exact",
    cost_vnd: 42,
    official_cost_vnd: 42,
    saved_vnd: 0,
    latency_ms: 300,
    warning_count: 0,
    drift_count: 0,
    limit_usage: [],
    tags: [{ tag: "live-tag", color_index: 1 }],
    revision,
    primary_limit: null,
    ...over,
  };
  const group = {
    session_id: "s1",
    started_at: 1700000000,
    last_at: 1700000100 + revision,
    client_id: "c1",
    client_label: "Cursor",
    request_count: revision,
    request_types: ["TEXT_TOOL"],
    src_proto: "openai",
    protocol: "anthropic",
    input_tokens: 200 * revision,
    cached_tokens: 50 * revision,
    cache_write_tokens: 0,
    reasoning_tokens: 0,
    output_tokens: 80 * revision,
    total_tokens: 280 * revision,
    cost_vnd: 42 * revision,
    latency_ms: 300 * revision,
    warning_count: 0,
    drift_count: 0,
    error_classes: [],
    recovered_count: 0,
    gate_blocked_count: 0,
    client_4xx_count: 0,
    unassigned_count: 0,
    client_disabled_count: 0,
    disconnected_count: 0,
    cache_pct: 25,
    limit_usage: [],
    models: ["claude-sonnet-4"],
    providers: ["p1"],
    legs: ["A-1"],
    tags: [{ tag: "live-tag", color_index: 1 }],
    revision,
    primary_limit: null,
  };
  return {
    id: revision,
    request_id: requestId,
    trace_id: request.trace_id,
    session_id: "s1",
    turn_id: "t1",
    client_id: "c1",
    provider_id: "p1",
    leg_id: "A-1",
    model_id: "claude-sonnet-4",
    request_type: "TEXT_TOOL",
    src_proto: "openai",
    protocol: "anthropic",
    outcome_category: "success",
    status_code: 200,
    final_error_class: "",
    cost_vnd: 42,
    latency_ms: 300,
    warning_count: 0,
    drift_count: 0,
    config_version: 3,
    schema_version: 1,
    published_at: "2026-12-15T00:00:00.000Z",
    request,
    prompt: { ...group, turn_id: "t1", turn_status: "ok" },
    session: { ...group, turn_count: 1, ok_request_count: revision, session_source: "headers", session_status: "ok" },
  };
}

function installFetch(calls: string[]) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(url);
    if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [] }) };
    if (url.includes("/api/logs/facets")) {
      return { ok: true, json: async () => ({ total: 1, outcomes: [], clients: [], providers: [], legs: [], models: [], tags: [], counters: {} }) };
    }
    if (url.includes("/api/logs/turns")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          summary: { total_turns: 1, avg_cache_pct: 0, avg_cost_per_turn_vnd: 10 },
          items: [{
            session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1", client_label: "Cursor",
            request_count: 1, input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150,
            latency_ms: 100, cost_vnd: 10, cache_pct: 0, turn_status: "ok", recovered_count: 0, tags: [],
          }],
        }),
      };
    }
    if (url.includes("/api/logs/requests")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          summary: { total_requests: 1, cache_hit_pct: 0, total_cost_vnd: 10 },
          items: [BASE_ITEM],
        }),
      };
    }
    return { ok: true, json: async () => ({ total: 0, summary: {}, items: [] }) };
  }));
}

function dispatchBundle(data: unknown) {
  window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "request_logged", data } }));
}

describe("nh-screen-logs SSE direct render (0.8.25)", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    localStorage.clear();
    sessionStorage.clear();
  });

  it("inserts the SSE request row into page 1 without any API refetch", async () => {
    const calls: string[] = [];
    installFetch(calls);
    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelectorAll("nh-table tbody tr").length).toBe(1);
    });
    calls.length = 0;

    dispatchBundle(makeBundle("req-live", 2));
    await el.updateComplete;

    const rows = el.querySelectorAll("nh-table tbody tr");
    expect(rows.length).toBe(2);
    expect(el.querySelector('nh-tag-chip[label="live-tag"]')).not.toBeNull();
    expect(calls.some((u) => u.includes("/api/logs/requests"))).toBe(false);
  });

  it("dedupes the same request_id and ignores stale revision groups", async () => {
    const calls: string[] = [];
    installFetch(calls);
    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelectorAll("nh-table tbody tr").length).toBe(1);
    });
    calls.length = 0;

    dispatchBundle(makeBundle("req-live", 5));
    dispatchBundle(makeBundle("req-live", 5));
    await el.updateComplete;
    expect(el.querySelectorAll("nh-table tbody tr").length).toBe(2);

    // Stale bundle (revision 2 < 5) must not downgrade the row.
    dispatchBundle(makeBundle("req-live", 2, { cost_vnd: 999 }));
    await el.updateComplete;
    expect(el.querySelectorAll("nh-table tbody tr").length).toBe(2);
    expect(el.textContent).not.toContain("999");
    expect(calls.some((u) => u.includes("/api/logs/requests"))).toBe(false);
  });

  it("appends to expanded turn children from the payload without API refetch", async () => {
    const calls: string[] = [];
    installFetch(calls);
    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    el.initialView = "turns";
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-turn-row")).not.toBeNull();
    });
    const turnRow = el.querySelector("nh-turn-row")!;
    turnRow.dispatchEvent(new CustomEvent("nh-turn-toggle", { detail: { expanded: true }, bubbles: true }));
    await vi.waitFor(() => {
      expect(turnRow.querySelectorAll(".nh-turn-row__child-btn").length).toBeGreaterThan(0);
    });
    calls.length = 0;

    dispatchBundle(makeBundle("req-child-live", 7));
    await el.updateComplete;

    const state = el as unknown as {
      turnChildren: Record<string, { items: Array<{ id: string }>; total: number }>;
    };
    expect(state.turnChildren["s1::t1"]?.items.some((c) => c.id === "req-child-live")).toBe(true);
    expect(calls.some((u) => u.includes("/requests"))).toBe(false);
  });

  it("still counts (but does not render) while LIVE is paused, bundle-aware", async () => {
    const calls: string[] = [];
    installFetch(calls);
    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelectorAll("nh-table tbody tr").length).toBe(1);
    });
    el.querySelector<HTMLButtonElement>(".nh-logs-live-btn")?.click();
    await el.updateComplete;
    calls.length = 0;

    dispatchBundle(makeBundle("req-paused", 3));
    await el.updateComplete;
    expect(el.querySelectorAll("nh-table tbody tr").length).toBe(1);
    expect(el.querySelector(".nh-logs-live-btn")?.textContent).toContain("+1");
    expect(calls.some((u) => u.includes("/api/logs/requests"))).toBe(false);
  });

  it("resyncs via API on SSE reconnect (nh-sse-status connected)", async () => {
    const calls: string[] = [];
    installFetch(calls);
    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelectorAll("nh-table tbody tr").length).toBe(1);
    });
    calls.length = 0;

    window.dispatchEvent(new CustomEvent("nh-sse-status", { detail: { state: "connected" } }));
    await vi.waitFor(() => {
      expect(calls.some((u) => u.includes("/api/logs/requests"))).toBe(true);
    });
  });
});
