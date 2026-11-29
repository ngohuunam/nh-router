import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/logs/filter-bar";
import {
  createEmptyLogsFilter,
  filterToQueryRecord,
  queryRecordToFilter,
  type NhLogsFilterBar,
} from "../components/logs/filter-bar";
import "../components/app/command-palette";
import type { NhCommandPalette } from "../components/app/command-palette";
import "../main";
import type { NhApp } from "../main";
import "../screens/screen-clients";
import "../screens/screen-logs";
import type { NhScreenLogs } from "../screens/screen-logs";
import { buildLogsHash, matchesSseLogEvent, parseLogsHash } from "../screens/screen-logs-state";
import "../screens/screen-providers";
import "../screens/screen-studio";

function mockLogsFetch(logCalls: Array<{ url: string; signal?: AbortSignal | null }> = []) {
  return vi.fn(async (url: string, init?: RequestInit) => {
    logCalls.push({ url, signal: init?.signal });
    if (url.includes("/api/logs/facets")) {
      return {
        ok: true,
        json: async () => ({
          total: 12,
          outcomes: [
            { value: "success", count: 7 },
            { value: "recovered", count: 2 },
            { value: "final_error", count: 2 },
            { value: "gate_blocked_all", count: 1 },
          ],
          clients: [{ value: "c1", label: "Cursor", count: 9 }],
          providers: [{ value: "p1", label: "Anthropic", count: 8 }],
          legs: [{ value: "A-1", count: 6 }],
          models: [{ value: "claude-sonnet-4", count: 6 }],
          tags: [{ value: "bug-502", count: 3 }],
          counters: { has_failover: 2, has_drift: 1, has_warnings: 3, has_turn_limit: 1, has_rc11_recovery: 1, protocol_bridged: 4, disconnected: 1 },
        }),
      };
    }
    if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [{ tag: "bug-502" }] }) };
    if (url.includes("/api/clients")) return { ok: true, json: async () => ({ clients: [{ id: "c1", name: "Cursor", token: "t", token_masked: "t", enabled: true, is_internal: false, assignments: { TEXT_TOOL: "tpl-1" } }] }) };
    if (url.includes("/api/routing/catalog")) return { ok: true, json: async () => ({ providers: [{ id: "p1", name: "Anthropic", prefix: "A", base_url: "https://api.anthropic.com", protocol: "anthropic", auth_mode: "api_key", billing_mode: "topup", status: "active" }], legs: [{ id: "A-1", provider_id: "p1", name: "Sonnet", model_id: "claude-sonnet-4", enabled: true, max_context: 200000, allow_context_up_to: 200000, capabilities: {}, credentials: [] }] }) };
    if (url.includes("/api/routing/state")) return { ok: true, json: async () => ({ version: 3, templates: [{ id: "tpl-1", name: "Chuẩn", sort_order: 0, leg_ids: ["A-1"] }], clients: [] }) };
    if (url.includes("/api/logs/diagnostics")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          items: [{ id: 10, ts_utc: "2026-11-27T00:00:00Z", severity: "WARNING", category: "wire_trace", event_code: "NH_WIRE_ANOMALY", request_id: "req-1", leg_id: "A-1", message_redacted: "missing terminal" }],
        }),
      };
    }
    if (url.includes("/api/logs/system")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          items: [{ id: 20, ts_utc: "2026-11-27T00:00:00Z", severity: "INFO", category: "lifecycle", component: "snapshot", event_code: "SNAPSHOT_RELOADED", message_redacted: "reloaded v3" }],
        }),
      };
    }
    if (url.includes("/api/logs/requests/req-1/diagnostics")) return { ok: true, json: async () => ({ request_id: "req-1", trace_id: "tr-1", diagnostics: [] }) };
    if (url.includes("/api/logs/requests/req-2/diagnostics")) return { ok: true, json: async () => ({ request_id: "req-2", trace_id: "tr-2", diagnostics: [] }) };
    if (url.includes("/api/logs/requests/req-1")) {
      return {
        ok: true,
        json: async () => ({
          request_id: "req-1", trace_id: "tr-1", session_id: "s1", turn_id: "t1", timestamp: 1700000000,
          client_id: "c1", client_label: "Cursor", provider_id: "p1", leg_id: "A-1", request_type: "TEXT_TOOL",
          src_proto: "openai", protocol: "anthropic", model_id: "claude-sonnet-4", path_summary: "A-1",
          outcome_category: "final_error", status_code: 502, final_error_class: "5xx", final_error_message: "Bad gateway",
          latency_ms: 1500, input_tokens: 400, cached_tokens: 100, output_tokens: 50, total_tokens: 550, cost_vnd: 200,
          cache_pct: 25, drift_count: 1, tags: [{ tag: "bug-502" }], attempts: [{ attempt_no: 1, leg_id: "A-1", provider_id: "p1", status_code: 502, error_class: "5xx" }],
        }),
      };
    }
    if (url.includes("/api/logs/requests/req-2")) {
      return {
        ok: true,
        json: async () => ({
          request_id: "req-2", trace_id: "tr-2", session_id: "s1", turn_id: "t2", timestamp: 1700000010,
          client_id: "c1", client_label: "Cursor", provider_id: "p1", leg_id: "A-1", request_type: "TEXT_TOOL",
          src_proto: "openai", protocol: "openai", model_id: "gpt-4o", path_summary: "A-1",
          outcome_category: "success", status_code: 200, final_error_message: "",
          latency_ms: 220, input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150, cost_vnd: 50,
          cache_pct: 0, drift_count: 0, tags: [], attempts: [],
        }),
      };
    }
    if (url.includes("/api/logs/requests")) {
      return {
        ok: true,
        json: async () => ({
          total: 2,
          summary: { total_requests: 2, cache_hit_pct: 25, total_cost_vnd: 250 },
          items: [
            {
              request_id: "req-1", trace_id: "tr-1", session_id: "s1", turn_id: "t1", timestamp: 1700000000,
              client_id: "c1", client_label: "Cursor", provider_id: "p1", leg_id: "A-1", request_type: "TEXT_TOOL",
              src_proto: "openai", protocol: "anthropic", model_id: "claude-sonnet-4", path_summary: "A-1",
              outcome_category: "final_error", status_code: 502, final_error_class: "5xx", final_error_message: "Bad gateway",
              latency_ms: 1500, input_tokens: 400, cached_tokens: 100, output_tokens: 50, total_tokens: 550, cost_vnd: 200,
              cache_pct: 25, drift_count: 1, tags: [{ tag: "bug-502" }],
            },
            {
              request_id: "req-2", trace_id: "tr-2", session_id: "s1", turn_id: "t2", timestamp: 1700000010,
              client_id: "c1", client_label: "Cursor", provider_id: "p1", leg_id: "A-1", request_type: "TEXT_TOOL",
              src_proto: "openai", protocol: "openai", model_id: "gpt-4o", path_summary: "A-1",
              outcome_category: "success", status_code: 200, final_error_message: "",
              latency_ms: 220, input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150, cost_vnd: 50,
              cache_pct: 0, drift_count: 0, tags: [],
            },
          ],
        }),
      };
    }
    if (url.includes("/api/logs/turns")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          summary: { total_turns: 1, avg_cache_pct: 25, avg_cost_per_turn_vnd: 250 },
          items: [{ session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1", client_label: "Cursor", request_count: 2, input_tokens: 500, cached_tokens: 100, output_tokens: 100, total_tokens: 700, latency_ms: 1720, cost_vnd: 250, cache_pct: 25, turn_status: "ok", recovered_count: 0, tags: [{ tag: "bug-502" }] }],
        }),
      };
    }
    if (url.includes("/health")) return { ok: true, json: async () => ({ version: "0.5.0", routing_version: 3 }) };
    return { ok: true, json: async () => ({ ok: true }) };
  });
}

describe("<nh-logs-filter-bar> & Logs v0.5.0 Overhaul", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    sessionStorage.clear();
    localStorage.clear();
    window.history.replaceState(null, "", "#");
  });

  it("renders Light DOM filter bar with debounce, multi-select outcomes, facets, domain toggles, active pills, and presets", async () => {
    vi.useFakeTimers();
    const el = document.createElement("nh-logs-filter-bar") as NhLogsFilterBar;
    el.facets = {
      total: 12,
      outcomes: [
        { value: "success", count: 7 },
        { value: "recovered", count: 2 },
        { value: "final_error", count: 2 },
        { value: "gate_blocked_all", count: 1 },
      ],
      counters: { has_failover: 2, has_drift: 1, has_warnings: 3, has_turn_limit: 1, has_rc11_recovery: 1, protocol_bridged: 4, disconnected: 1 },
    };
    el.filter = { ...createEmptyLogsFilter(), legId: "A-1" };
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    // Fixes Silent Filter Trap: active pill & reset button appear even when ONLY legId is active!
    expect(el.querySelector(".nh-logs-filter__pills")?.textContent).toContain("Leg: A-1");
    expect(el.querySelector(".nh-logs-filter__reset")).not.toBeNull();
    expect(el.querySelector("nh-collapsible")?.getAttribute("badge-text")).toBe("1 đang lọc");

    // Canonical protocol values in advanced filter dropdowns (no legacy anthropic_messages)
    const advCol = el.querySelector<HTMLElement & { updateComplete: Promise<boolean> }>("nh-collapsible")!;
    await advCol.updateComplete;
    const protoSelect = advCol.querySelector<HTMLElement & { updateComplete: Promise<boolean> }>('nh-select[label="Giao thức vào"]')!;
    await protoSelect.updateComplete;
    const protoVals = Array.from(protoSelect.querySelectorAll<HTMLOptionElement>("option")).map((o) => o.value);
    expect(protoVals).toContain("anthropic");
    expect(protoVals).not.toContain("anthropic_messages");

    // Facet counts visible on outcome chips
    const chips = Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-logs-filter__chip"));
    expect(chips.find((c) => c.textContent?.includes("Thành công"))?.textContent).toContain("(7)");
    expect(chips.find((c) => c.textContent?.includes("Lỗi cuối"))?.textContent).toContain("(2)");

    // Multi-select outcome chips
    const emitted: Array<{ filter: ReturnType<typeof createEmptyLogsFilter> }> = [];
    el.addEventListener("nh-logs-filter-change", (e) => emitted.push((e as CustomEvent).detail));
    chips.find((c) => c.textContent?.includes("Đã cứu"))!.click();
    await el.updateComplete;
    chips.find((c) => c.textContent?.includes("Lỗi cuối"))!.click();
    await el.updateComplete;
    expect(emitted[emitted.length - 1]?.filter.outcomes).toEqual(["recovered", "final_error"]);

    // Search debounce 250ms (does not fire immediately, fires after 250ms)
    const countBefore = emitted.length;
    const input = el.querySelector<HTMLInputElement>(".nh-logs-filter__search-input")!;
    input.value = "req-42";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    expect(emitted.length).toBe(countBefore);
    vi.advanceTimersByTime(260);
    expect(emitted.length).toBe(countBefore + 1);
    expect(emitted[emitted.length - 1]?.filter.q).toBe("req-42");

    // Save custom preset to localStorage
    const presetInput = el.querySelector<HTMLInputElement>(".nh-logs-presets__input")!;
    presetInput.value = "My Errors";
    presetInput.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;
    presetInput.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await el.updateComplete;
    expect(localStorage.getItem("nh_logs_saved_presets_v1")).toContain("My Errors");
  });

  it("serializes filters <-> query record, hash, and matches SSE metadata accurately", () => {
    const f = queryRecordToFilter({
      q: "timeout",
      since: "24h",
      outcome: "final_error,recovered",
      client_id: "c1",
      exclude_client_id: "assistant",
      has_drift: "true",
      min_latency_ms: "5000",
      sort_by: "latency_ms",
      sort_dir: "asc",
    });
    const rec = filterToQueryRecord(f);
    expect(rec).toMatchObject({
      q: "timeout",
      since: "24h",
      outcome: "final_error,recovered",
      client_id: "c1",
      exclude_client_id: "assistant",
      has_drift: "true",
      min_latency_ms: "5000",
      sort_by: "latency_ms",
      sort_dir: "asc",
    });

    const hash = buildLogsHash("turns", f, { q: "", minSeverity: "", severity: "", category: "", eventCode: "", source: "", requestId: "", traceId: "", legId: "", providerId: "", clientId: "", since: "", until: "" }, { q: "", minSeverity: "", severity: "", category: "", eventCode: "", component: "", since: "", until: "" });
    expect(hash.startsWith("#logs?view=turns")).toBe(true);
    const parsed = parseLogsHash(hash);
    expect(parsed?.viewMode).toBe("turns");
    expect(parsed?.filterMap.outcome).toBe("final_error,recovered");

    expect(matchesSseLogEvent({ client_id: "c1", outcome_category: "final_error", drift_count: 1, latency_ms: 6000 }, f)).toBe(true);
    expect(matchesSseLogEvent({ client_id: "assistant", outcome_category: "final_error", drift_count: 1, latency_ms: 6000 }, f)).toBe(false);
    expect(matchesSseLogEvent({ client_id: "c1", outcome_category: "success", drift_count: 0, latency_ms: 100 }, f)).toBe(false);
    expect(matchesSseLogEvent({}, f)).toBe(true);
  });

  it("wires 4 views, AbortController, click-to-filter, LIVE pause + SSE filter match, export formats, sorting & shortcuts in screen-logs", async () => {
    const calls: Array<{ url: string; signal?: AbortSignal | null }> = [];
    vi.stubGlobal("fetch", mockLogsFetch(calls));

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-table tbody tr")).not.toBeNull();
      expect(calls.some((c) => c.url.includes("/api/logs/facets"))).toBe(true);
    });

    // AbortSignal passed to fetch & default 1h window on initial load
    const reqCall = calls.find((c) => c.url.includes("/api/logs/requests"));
    expect(reqCall?.signal).toBeInstanceOf(AbortSignal);
    expect(reqCall?.url).toContain("since=1h");
    expect(calls.find((c) => c.url.includes("/api/logs/facets"))?.url).toContain("since=1h");

    // final_error row gets error class
    const rows = el.querySelectorAll<HTMLTableRowElement>("nh-table tbody tr");
    expect(rows[0]?.classList.contains("nh-table__row--error")).toBe(true);
    expect(rows[1]?.classList.contains("nh-table__row--error")).toBe(false);

    // Export dropdown includes JSONL, CSV, JSON
    const exportLinks = Array.from(el.querySelectorAll<HTMLAnchorElement>(".nh-logs-export-menu__item")).map((a) => a.getAttribute("href") || "");
    expect(exportLinks.some((h) => h.includes("format=jsonl"))).toBe(true);
    expect(exportLinks.some((h) => h.includes("format=csv"))).toBe(true);
    expect(exportLinks.some((h) => h.includes("format=json"))).toBe(true);

    // Click-to-filter via Tag chip
    el.querySelector<HTMLButtonElement>("nh-tag-chip button.nh-tag-chip")?.click();
    await vi.waitFor(() => {
      expect(calls.some((c) => c.url.includes("/api/logs/requests") && c.url.includes("tag=bug-502"))).toBe(true);
    });

    // LIVE pause + client-side SSE filtering: non-matching event ignored, matching event increments newRowsCount
    el.querySelector<HTMLButtonElement>(".nh-logs-live-btn")?.click();
    await el.updateComplete;
    // Apply client filter c1 via filter bar
    el.querySelector<HTMLButtonElement>(".nh-logs-filter__reset")?.click();
    await vi.waitFor(() => {
      expect(el.querySelector(".nh-logs-filter__pills")).toBeNull();
    });
    // Re-filter by client c1 using click-to-filter on Client cell
    const clientBtn = Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-logs-clickable-cell")).find((b) => b.getAttribute("title")?.includes("Client Cursor"));
    clientBtn?.click();
    await vi.waitFor(() => {
      expect(calls.some((c) => c.url.includes("client_id=c1"))).toBe(true);
    });
    window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "request_logged", data: { client_id: "other-client", outcome_category: "success" } } }));
    await el.updateComplete;
    expect(el.querySelector(".nh-logs-live-btn")?.textContent).not.toContain("+1");
    window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "request_logged", data: { client_id: "c1", outcome_category: "success" } } }));
    await el.updateComplete;
    expect(el.querySelector(".nh-logs-live-btn")?.textContent).toContain("+1");

    // Keyboard `/` focuses search input
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "/", bubbles: true }));
    expect(document.activeElement?.classList.contains("nh-logs-filter__search-input")).toBe(true);

    // Sortable column triggers sort_by=latency_ms
    const latSortBtn = Array.from(el.querySelectorAll<HTMLButtonElement>("nh-table .nh-table__sort-btn")).find((b) => b.textContent?.includes("Độ trễ"));
    latSortBtn?.click();
    await vi.waitFor(() => {
      expect(calls.some((c) => c.url.includes("sort_by=latency_ms"))).toBe(true);
    });

    // Switch to Diagnostics [3] and System [4] views (index [2] is Sessions)
    const viewRadios = el.querySelectorAll<HTMLElement>('nh-segmented [role="radio"]');
    viewRadios[3]?.click();
    await vi.waitFor(() => {
      expect(el.textContent).toContain("NH_WIRE_ANOMALY");
    });
    viewRadios[4]?.click();
    await vi.waitFor(() => {
      expect(el.textContent).toContain("SNAPSHOT_RELOADED");
    });
  });

  it("supports hash routing in <nh-app> and cross-screen Xem Logs buttons + Command Palette quick filters", async () => {
    vi.stubGlobal("fetch", mockLogsFetch());
    window.history.replaceState(null, "", "#logs?view=diagnostics&min_severity=WARNING");
    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await vi.waitFor(() => {
      expect(app.querySelector("nh-screen-logs")).not.toBeNull();
      expect(app.textContent).toContain("NH_WIRE_ANOMALY");
    });

    // Command palette contains quick filter items
    const cp = document.createElement("nh-command-palette") as NhCommandPalette;
    cp.open = true;
    document.body.appendChild(cp);
    await cp.updateComplete;
    expect(cp.textContent).toContain("Logs: Lỗi cuối 24h");
    expect(cp.textContent).toContain("Logs: Wire Drift");
    expect(cp.textContent).toContain("Logs: Chẩn đoán");
  });

  it("forwards active filters to turn child requests when turnScope=requests, clears child cache on filter change, and keeps outcome chips unit-consistent in turns view", async () => {
    const calls: Array<{ url: string }> = [];
    const baseFetch = mockLogsFetch();
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url });
      if (url.includes("/api/logs/turns/s1/t1/requests")) {
        return { ok: true, json: async () => ({ items: [{ request_id: "req-1", session_id: "s1", turn_id: "t1", timestamp: 1700000000, request_type: "TEXT_TOOL", model_id: "claude-sonnet-4", path_summary: "A-1", outcome_category: "final_error", status_code: 502, latency_ms: 100, input_tokens: 10, cached_tokens: 0, output_tokens: 5, total_tokens: 15, cost_vnd: 10 }], turn_totals: { cnt: 1 } }) };
      }
      return baseFetch(url, init);
    }));

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    el.initialView = "turns";
    el.initialFilterMap = { outcome: "final_error", since: "24h" };
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-turn-row")).not.toBeNull();
    });

    const chipTexts = Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-logs-filter__chip")).map((c) => c.textContent?.trim() || "");
    expect(chipTexts.some((t) => t.includes("Thành công (7)"))).toBe(false);

    el.querySelector<HTMLButtonElement>("nh-turn-row .nh-turn-row__toggle")!.click();
    await vi.waitFor(() => {
      expect(calls.some((c) => c.url.includes("/api/logs/turns/s1/t1/requests") && c.url.includes("outcome=final_error") && c.url.includes("since=24h"))).toBe(true);
    });

    const prevCount = calls.filter((c) => c.url.includes("/api/logs/turns/s1/t1/requests")).length;
    Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-logs-filter__chip")).find((c) => c.textContent?.includes("Đã cứu"))!.click();
    await vi.waitFor(() => {
      const nextCalls = calls.filter((c) => c.url.includes("/api/logs/turns/s1/t1/requests"));
      expect(nextCalls.length).toBeGreaterThan(prevCount);
      expect(nextCalls[nextCalls.length - 1]?.url).toContain("outcome=final_error%2Crecovered");
    });
  });
});
