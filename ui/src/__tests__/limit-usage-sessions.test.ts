import { afterEach, describe, expect, it, vi } from "vitest";
import { render } from "lit";
import { formatDurationCompact } from "../lib/format-vi";
import {
  formatLimitEntryShort,
  formatLimitTooltip,
  getLimitPct,
  getLimitTone,
  renderLimitPill,
  shortSessionId,
  type LimitUsageEntry,
} from "../lib/limit-usage";
import "../screens/screen-dashboard";
import "../screens/screen-logs";
import type { NhScreenDashboard } from "../screens/screen-dashboard";
import type { NhScreenLogs } from "../screens/screen-logs";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = "";
  localStorage.clear();
  sessionStorage.clear();
  resetWorkspaceConfigForTests();
  window.history.replaceState(null, "", "#");
});

describe("limit-usage helpers & formatting", () => {
  it("formats compact pill labels (omits redundant max when allow === max, preserves when allow < max)", () => {
    const sessEq: LimitUsageEntry = {
      level: "provider",
      scope: "session",
      target_id: "prov-xingchi",
      target_label: "Xingchi",
      used: 5,
      allow: 105,
      max: 105,
      exceeded: false,
    };
    const turnBuf: LimitUsageEntry = {
      level: "leg",
      scope: "turn",
      target_id: "A-1",
      target_label: "A-1",
      used: 5,
      allow: 18,
      max: 20,
      exceeded: false,
    };
    expect(formatLimitEntryShort(sessEq)).toBe("sess 5/105");
    expect(formatLimitEntryShort(turnBuf)).toBe("turn 5/18 (20)");
    expect(shortSessionId("")).toBe("");
    expect(shortSessionId("short-id")).toBe("short-id");
    expect(shortSessionId("sess_0123456789abcdef")).toBe("sess…cdef");
    expect(formatDurationCompact(0)).toBe("0ms");
    expect(formatDurationCompact(420)).toBe("420ms");
    expect(formatDurationCompact(3900)).toBe("3,9s");
    expect(formatDurationCompact(3_853_815)).toBe("1,1h");
    expect(formatDurationCompact(900_000)).toBe("15m");
  });

  it("computes tones, percentages, tooltips, and multi-level +N badge", () => {
    const ok: LimitUsageEntry = { level: "provider", scope: "session", target_id: "p1", target_label: "Xingchi", used: 5, allow: 105, max: 105 };
    const warn: LimitUsageEntry = { level: "leg", scope: "turn", target_id: "A-1", used: 14, allow: 18, max: 20 };
    const err: LimitUsageEntry = { level: "credential", scope: "turn", target_id: "k1", target_label: "Key #1", used: 6, allow: 10, max: 10, exceeded: true };

    expect(getLimitTone(ok)).toBe("neutral");
    expect(getLimitTone(warn)).toBe("warning");
    expect(getLimitTone(err)).toBe("error");
    expect(getLimitPct(warn)).toBe(78);

    const tip = formatLimitTooltip([err, warn, ok]);
    expect(tip).toContain("Theo lượt · Key Key #1: 6/10");
    expect(tip).toContain("đã chạm giới hạn");
    expect(tip).toContain("Theo phiên · Provider Xingchi: 5/105");

    const host = document.createElement("div");
    render(renderLimitPill([warn, ok]), host);
    const pill = host.querySelector<HTMLElement>(".nh-lim-pill");
    expect(pill).not.toBeNull();
    expect(pill!.classList.contains("nh-lim-pill--warning")).toBe(true);
    expect(pill!.textContent).toContain("turn 14/18 (20)");
    expect(pill!.textContent).toContain("+1");
    expect(pill!.getAttribute("title")).toContain("Provider Xingchi");

    const emptyHost = document.createElement("div");
    render(renderLimitPill([]), emptyHost);
    expect(emptyHost.querySelector(".nh-lim-pill")).toBeNull();
  });
});

describe("Dashboard live activity: limit_usage + session_id + SESSION MỚI NHẤT", () => {
  it("renders session_id, limit pills on requests/turns, and side-by-side SESSION MỚI NHẤT with deep-link", async () => {
    const navEvents: unknown[] = [];
    const onNav = (e: Event) => navEvents.push((e as CustomEvent).detail);
    window.addEventListener("nh-navigate", onNav);

    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/dashboard/metrics")) {
        return {
          ok: true,
          json: async () => ({
            kpis: {
              cache_hit: { hit_rate_pct: 50, cached_tokens: 1000, saved_vnd: 2000, total_requests: 10, total_tokens: 4000, live_rpm: 1, live_tpm: 200 },
              cost_today: { actual_cost_vnd: 5000, no_cache_cost_vnd: 7000, cost_per_1m_tokens_vnd: 1250, cost_per_req_vnd: 500 },
              errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, gate_blocked: 0, error_rate_pct: 0 },
              cost_per_turn: { avg_cost_per_turn_vnd: 1000, total_turns: 5, max_turn_cost_vnd: 2000 },
            },
            live_activity: {
              requests: [{
                request_id: "req-x1", session_id: "sess_alpha_998877", turn_id: "t-1",
                timestamp: 1700000000, client_id: "c1", client_label: "Cursor", path_summary: "X-1",
                request_type: "TEXT_TOOL", src_proto: "openai", protocol: "openai",
                outcome_category: "success", status_code: 200, latency_ms: 420, cost_vnd: 120,
                input_tokens: 800, cached_tokens: 400, output_tokens: 200,
                limit_usage: [{ level: "provider", scope: "session", target_id: "prov-xingchi", target_label: "Xingchi", used: 5, allow: 105, max: 105, exceeded: false }],
              }],
              turns: [{
                session_id: "sess_alpha_998877", turn_id: "t-1", started_at: 1700000000,
                client_id: "c1", client_label: "Cursor", request_count: 3, total_tokens: 3000, cost_vnd: 400,
                turn_status: "ok", recovered_count: 0,
                limit_usage: [{ level: "leg", scope: "turn", target_id: "X-1", used: 3, allow: 18, max: 20, exceeded: false }],
              }],
              sessions: [{
                session_id: "sess_alpha_998877", started_at: 1700000000, last_at: 1700000120,
                client_id: "c1", client_label: "Cursor", turn_count: 2, request_count: 7,
                total_tokens: 9500, cost_vnd: 1200, session_status: "ok", recovered_count: 0,
                limit_usage: [{ level: "provider", scope: "session", target_id: "prov-xingchi", target_label: "Xingchi", used: 7, allow: 105, max: 105, exceeded: false }],
              }],
            },
          }),
        };
      }
      return { ok: true, json: async () => ({}) };
    }));

    const el = document.createElement("nh-screen-dashboard") as NhScreenDashboard;
    document.body.appendChild(el);
    try {
      await vi.waitFor(() => {
        expect(el.textContent).toContain("REQUEST MỚI NHẤT");
        expect(el.textContent).toContain("LƯỢT PROMPT MỚI NHẤT");
        expect(el.textContent).toContain("SESSION MỚI NHẤT");
      });

      const reqRow = el.querySelector(".nh-live-row")!;
      expect(reqRow.children.length).toBe(12);
      expect(reqRow.querySelector(".nh-ts-stack")).toBeNull();
      expect(reqRow.querySelector(".nh-live-inline-cell")).not.toBeNull();
      expect(reqRow.textContent).toContain("#sess…8877");
      expect(reqRow.textContent).toContain("sess 5/105");

      const turnRow = el.querySelector(".nh-live-col-turns .nh-turn-live-row")!;
      expect(turnRow.querySelector(".nh-turn-live-meta")).toBeNull();
      expect(turnRow.textContent).toContain("#sess…8877");
      expect(turnRow.textContent).toContain("3r");
      expect(turnRow.textContent).toContain("turn 3/18 (20)");

      const sessRow = el.querySelector<HTMLElement>(".nh-live-col-sessions .nh-session-live-row")!;
      expect(sessRow.querySelector(".nh-turn-live-meta")).toBeNull();
      expect(sessRow.textContent).toContain("#sess…8877");
      expect(sessRow.textContent).toContain("2L·7r");
      expect(sessRow.textContent).toContain("sess 7/105");

      sessRow.click();
      expect(navEvents).toContainEqual({ tab: "logs", logView: "sessions", openSessionId: "sess_alpha_998877" });
    } finally {
      window.removeEventListener("nh-navigate", onNav);
    }
  });
});

describe("Logs screen: limit_usage + session_id + Theo Session nested drill-down", () => {
  function mockLogsWithSessions() {
    const calls: string[] = [];
    const fn = vi.fn(async (url: string) => {
      calls.push(url);
      if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [] }) };
      if (url.includes("/api/clients")) return { ok: true, json: async () => ({ clients: [{ id: "c1", name: "Cursor" }] }) };
      if (url.includes("/api/routing/catalog")) return { ok: true, json: async () => ({ providers: [], legs: [] }) };
      if (url.includes("/api/logs/facets")) return { ok: true, json: async () => ({ total: 1, outcomes: [], counters: {} }) };
      if (url.includes("/api/logs/requests/req-1/diagnostics")) return { ok: true, json: async () => ({ request_id: "req-1", diagnostics: [] }) };
      if (url.includes("/api/logs/requests/req-1")) {
        return {
          ok: true,
          json: async () => ({
            request_id: "req-1", session_id: "sess_xingchi_001", turn_id: "turn-9",
            timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL",
            src_proto: "openai", protocol: "openai", model_id: "gpt-5", path_summary: "X-1",
            outcome_category: "success", status_code: 200, latency_ms: 210,
            input_tokens: 500, cached_tokens: 200, output_tokens: 100, total_tokens: 800, cost_vnd: 150,
            cache_pct: 40, final_error_message: "", tags: [], attempts: [],
            limit_usage: [
              { level: "leg", scope: "turn", target_id: "X-1", target_label: "Leg X-1", used: 18, allow: 18, max: 20, exceeded: true },
              { level: "provider", scope: "session", target_id: "p-xc", target_label: "Xingchi", used: 25, allow: 105, max: 105, exceeded: false },
            ],
          }),
        };
      }
      if (url.includes("/api/logs/requests")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            summary: { total_requests: 1, cache_hit_pct: 40, total_cost_vnd: 150 },
            items: [{
              request_id: "req-1", session_id: "sess_xingchi_001", turn_id: "turn-9",
              timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL",
              src_proto: "openai", protocol: "openai", model_id: "gpt-5", path_summary: "X-1",
              outcome_category: "success", status_code: 200, latency_ms: 210,
              input_tokens: 500, cached_tokens: 200, output_tokens: 100, total_tokens: 800, cost_vnd: 150,
              cache_pct: 40, final_error_message: "", tags: [],
              limit_usage: [
                { level: "leg", scope: "turn", target_id: "X-1", target_label: "Leg X-1", used: 18, allow: 18, max: 20, exceeded: true },
                { level: "provider", scope: "session", target_id: "p-xc", target_label: "Xingchi", used: 25, allow: 105, max: 105, exceeded: false },
              ],
            }],
          }),
        };
      }
      if (url.includes("/api/logs/turns/sess_xingchi_001/turn-9/requests")) {
        return {
          ok: true,
          json: async () => ({
            turn_totals: { cnt: 1 },
            items: [{
              request_id: "req-1", session_id: "sess_xingchi_001", turn_id: "turn-9",
              timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL",
              src_proto: "openai", protocol: "openai", model_id: "gpt-5", path_summary: "X-1",
              outcome_category: "success", status_code: 200, latency_ms: 210,
              input_tokens: 500, cached_tokens: 200, output_tokens: 100, total_tokens: 800, cost_vnd: 150,
              cache_pct: 40, final_error_message: "",
              limit_usage: [{ level: "provider", scope: "session", target_id: "p-xc", target_label: "Xingchi", used: 25, allow: 105, max: 105 }],
            }],
          }),
        };
      }
      if (url.includes("/api/logs/sessions/sess_xingchi_001/turns")) {
        return {
          ok: true,
          json: async () => ({
            session_totals: { turn_count: 1, request_count: 5 },
            items: [{
              session_id: "sess_xingchi_001", turn_id: "turn-9", started_at: 1700000000,
              client_id: "c1", client_label: "Cursor", request_count: 5, request_types: ["TEXT_TOOL"],
              input_tokens: 2000, cached_tokens: 1000, output_tokens: 500, total_tokens: 2500,
              latency_ms: 900, cost_vnd: 450, cache_pct: 50, turn_status: "ok", recovered_count: 0, tags: [],
              limit_usage: [{ level: "leg", scope: "turn", target_id: "X-1", used: 5, allow: 18, max: 20 }],
            }],
          }),
        };
      }
      if (url.includes("/api/logs/sessions")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            summary: { total_sessions: 1, avg_cache_pct: 50, avg_cost_per_session_vnd: 900, total_cost_vnd: 900 },
            items: [{
              session_id: "sess_xingchi_001", started_at: 1700000000, last_at: 1700000300,
              client_id: "c1", client_label: "Cursor", turn_count: 2, request_count: 25,
              request_types: ["TEXT_TOOL"], src_proto: "openai", protocol: "openai",
              input_tokens: 8000, cached_tokens: 4000, output_tokens: 2000, total_tokens: 10000,
              latency_ms: 4200, cost_vnd: 900, cache_pct: 50, session_status: "ok", recovered_count: 0,
              limit_usage: [{ level: "provider", scope: "session", target_id: "p-xc", target_label: "Xingchi", used: 25, allow: 105, max: 105 }],
            }],
          }),
        };
      }
      if (url.includes("/api/logs/turns")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            summary: { total_turns: 1, avg_cache_pct: 50, avg_cost_per_turn_vnd: 450 },
            items: [{
              session_id: "sess_xingchi_001", turn_id: "turn-9", started_at: 1700000000,
              client_id: "c1", client_label: "Cursor", request_count: 5, request_types: ["TEXT_TOOL"],
              input_tokens: 2000, cached_tokens: 1000, output_tokens: 500, total_tokens: 2500,
              latency_ms: 900, cost_vnd: 450, cache_pct: 50, turn_status: "ok", recovered_count: 0, tags: [],
              limit_usage: [{ level: "leg", scope: "turn", target_id: "X-1", used: 5, allow: 18, max: 20 }],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    });
    return { fn, calls };
  }

  it("shows session chip & limit pill on Requests, Request Detail breakdown, and nested Session -> Turn -> Request drill-down", async () => {
    const { fn, calls } = mockLogsWithSessions();
    vi.stubGlobal("fetch", fn);

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-table .nh-sess-chip")).not.toBeNull();
      expect(el.querySelector("nh-table .nh-lim-pill")).not.toBeNull();
    });

    expect(el.querySelector("nh-table .nh-lim-pill")?.textContent).toContain("turn 18/18 (20)");
    expect(el.querySelector("nh-table .nh-lim-pill")?.textContent).toContain("+1");
    expect(el.querySelector("nh-table .nh-lim-pill")?.classList.contains("nh-lim-pill--error")).toBe(true);

    // Click row to open Detail Dialog with full multi-level breakdown
    el.querySelector<HTMLTableRowElement>("nh-table tbody tr")!.click();
    await vi.waitFor(() => {
      const dlgText = el.querySelector("#logs-detail-dlg")?.textContent || "";
      expect(dlgText).toContain("Giới hạn lượt đang áp dụng (2)");
      expect(dlgText).toContain("Leg X-1");
      expect(dlgText).toContain("Xingchi");
      expect(dlgText).toContain("Đã chạm giới hạn");
      expect(dlgText).toContain("sess:sess…_001");
    });

    // Switch to Theo Session tab (index 2)
    const viewRadios = el.querySelectorAll<HTMLElement>('nh-segmented[label="Chế độ xem logs"] [role="radio"]');
    expect(viewRadios.length).toBe(5);
    viewRadios[2]!.click();

    await vi.waitFor(() => {
      expect(el.textContent).toContain("Tổng 1 session");
      expect(el.querySelector(".nh-session-row")).not.toBeNull();
    });
    const sessRow = el.querySelector<HTMLElement>(".nh-session-row")!;
    expect(el.querySelector(".nh-logs-dense-card .nh-logs-list-scroll .nh-logs-dense-list")).not.toBeNull();
    expect(sessRow.textContent).toContain("2L·25r");
    expect(sessRow.textContent).toContain("sess 25/105");
    expect(sessRow.textContent).toContain("In 8k");
    expect(sessRow.textContent).toContain("Out 2k");
    expect(sessRow.textContent).toContain("⚡50%");
    expect(sessRow.textContent).toContain("4,2s");
    expect(sessRow.textContent).not.toContain("Lọc request →");
    const filterIconBtn = sessRow.querySelector<HTMLButtonElement>(".nh-session-filter-btn");
    expect(filterIconBtn?.getAttribute("aria-label")).toContain("Lọc request của session sess_xingchi_001");

    // Expand session -> loads child turns via /api/logs/sessions/{sid}/turns
    sessRow.querySelector<HTMLButtonElement>(".nh-turn-row__toggle")!.click();
    await vi.waitFor(() => {
      expect(calls.some((u) => u.includes("/api/logs/sessions/sess_xingchi_001/turns"))).toBe(true);
      expect(sessRow.querySelector("nh-turn-row")).not.toBeNull();
    });

    // Nested turn inside Theo Session expands and loads its child requests!
    const nestedTurn = sessRow.querySelector("nh-turn-row")!;
    expect(nestedTurn.textContent).toContain("turn 5/18 (20)");
    nestedTurn.querySelector<HTMLButtonElement>(".nh-turn-row__toggle")!.click();
    await vi.waitFor(() => {
      expect(calls.some((u) => u.includes("/api/logs/turns/sess_xingchi_001/turn-9/requests"))).toBe(true);
      expect(nestedTurn.querySelector(".nh-turn-row__child-btn")).not.toBeNull();
    });
    expect(nestedTurn.querySelector(".nh-turn-row__child-btn")?.textContent).toContain("sess 25/105");
  });

  it("auto-opens and expands target session via openSessionId prop", async () => {
    const { fn, calls } = mockLogsWithSessions();
    vi.stubGlobal("fetch", fn);

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    el.initialView = "sessions";
    el.openSessionId = "sess_xingchi_001";
    document.body.appendChild(el);

    await vi.waitFor(() => {
      expect(calls.some((u) => u.includes("/api/logs/sessions/sess_xingchi_001/turns"))).toBe(true);
      expect(el.querySelector(".nh-session-row nh-turn-row")).not.toBeNull();
    });
  });

  it("sanitizes session-only sort_by=turn_count when expanding turns or switching to turns/requests views", async () => {
    const { fn, calls } = mockLogsWithSessions();
    vi.stubGlobal("fetch", fn);

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    el.initialView = "sessions";
    document.body.appendChild(el);

    await vi.waitFor(() => {
      expect(el.querySelector(".nh-session-row")).not.toBeNull();
    });

    // Sort sessions by turn_count:desc
    const sortSel = el.querySelector<HTMLElement>('nh-select[aria-label="Sắp xếp session"]')!;
    sortSel.dispatchEvent(new CustomEvent("nh-change", { bubbles: true, detail: { value: "turn_count:desc" } }));
    await vi.waitFor(() => {
      expect(calls.some((u) => u.includes("/api/logs/sessions") && u.includes("sort_by=turn_count"))).toBe(true);
    });

    // Expanding session must NOT forward sort_by=turn_count to /api/logs/sessions/{sid}/turns
    el.querySelector<HTMLButtonElement>(".nh-session-row .nh-turn-row__toggle")!.click();
    await vi.waitFor(() => {
      const turnDrillCall = calls.find((u) => u.includes("/api/logs/sessions/sess_xingchi_001/turns"));
      expect(turnDrillCall).toBeDefined();
      expect(turnDrillCall).not.toContain("sort_by=turn_count");
    });

    // Switching to Theo Lượt prompt must reset sort_by from turn_count -> timestamp
    calls.length = 0;
    const viewRadios = el.querySelectorAll<HTMLElement>('nh-segmented[label="Chế độ xem logs"] [role="radio"]');
    viewRadios[1]!.click();
    await vi.waitFor(() => {
      const turnsCall = calls.find((u) => u.includes("/api/logs/turns?"));
      expect(turnsCall).toBeDefined();
      expect(turnsCall).not.toContain("sort_by=turn_count");
    });

    // Switch back to Sessions, set turn_count:desc again, then click "Lọc request →"
    viewRadios[2]!.click();
    await vi.waitFor(() => {
      expect(el.querySelector(".nh-session-row")).not.toBeNull();
    });
    el.querySelector<HTMLElement>('nh-select[aria-label="Sắp xếp session"]')!.dispatchEvent(
      new CustomEvent("nh-change", { bubbles: true, detail: { value: "turn_count:desc" } }),
    );
    await vi.waitFor(() => {
      expect(calls.some((u) => u.includes("/api/logs/sessions") && u.includes("sort_by=turn_count"))).toBe(true);
    });

    calls.length = 0;
    const filterReqBtn = el.querySelector<HTMLButtonElement>(".nh-session-row .nh-session-filter-btn")!;
    expect(filterReqBtn).not.toBeNull();
    filterReqBtn.click();
    await vi.waitFor(() => {
      const reqCall = calls.find((u) => u.includes("/api/logs/requests?"));
      expect(reqCall).toBeDefined();
      expect(reqCall).toContain("session_id=sess_xingchi_001");
      expect(reqCall).not.toContain("sort_by=turn_count");
    });
  });

  it("renders exact-count inline skeleton rows without load-more footer jump while session and nested turn requests are pending", async () => {
    let resolveSessionTurns!: (value: unknown) => void;
    let resolveTurnRequests!: (value: unknown) => void;
    const sessionTurnsPending = new Promise((res) => { resolveSessionTurns = res; });
    const turnRequestsPending = new Promise((res) => { resolveTurnRequests = res; });

    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [] }) };
      if (url.includes("/api/clients")) return { ok: true, json: async () => ({ clients: [{ id: "c1", name: "Cursor" }] }) };
      if (url.includes("/api/routing/catalog")) return { ok: true, json: async () => ({ providers: [], legs: [] }) };
      if (url.includes("/api/logs/facets")) return { ok: true, json: async () => ({ total: 1, outcomes: [], counters: {} }) };
      if (url.includes("/api/logs/sessions/sess_xingchi_001/turns")) {
        return { ok: true, json: async () => await sessionTurnsPending };
      }
      if (url.includes("/api/logs/turns/sess_xingchi_001/turn-9/requests")) {
        return { ok: true, json: async () => await turnRequestsPending };
      }
      if (url.includes("/api/logs/sessions")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            summary: { total_sessions: 1, avg_cache_pct: 50, avg_cost_per_session_vnd: 900, total_cost_vnd: 900 },
            items: [{
              session_id: "sess_xingchi_001", started_at: 1700000000, last_at: 1700000300,
              client_id: "c1", client_label: "Cursor", turn_count: 2, request_count: 5,
              request_types: ["TEXT_TOOL"], src_proto: "openai", protocol: "openai",
              input_tokens: 2000, cached_tokens: 1000, output_tokens: 500, total_tokens: 2500,
              latency_ms: 900, cost_vnd: 450, cache_pct: 50, session_status: "ok", recovered_count: 0,
              limit_usage: [],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    el.initialView = "sessions";
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector(".nh-session-row")).not.toBeNull();
    });

    const sessRow = el.querySelector<HTMLElement>(".nh-session-row")!;
    sessRow.querySelector<HTMLButtonElement>(".nh-turn-row__toggle")!.click();

    await vi.waitFor(() => {
      expect(sessRow.querySelectorAll(".nh-turn-row__child-skeleton--turn").length).toBe(2);
    });
    expect(sessRow.querySelector("nh-loading")).toBeNull();
    expect(sessRow.querySelector(".nh-turn-row__more")).toBeNull();

    resolveSessionTurns({
      session_totals: { turn_count: 2, request_count: 5 },
      items: [{
        session_id: "sess_xingchi_001", turn_id: "turn-9", started_at: 1700000000,
        client_id: "c1", client_label: "Cursor", request_count: 5, request_types: ["TEXT_TOOL"],
        input_tokens: 2000, cached_tokens: 1000, output_tokens: 500, total_tokens: 2500,
        latency_ms: 900, cost_vnd: 450, cache_pct: 50, turn_status: "ok", recovered_count: 0, tags: [],
        limit_usage: [],
      }],
    });

    await vi.waitFor(() => {
      expect(sessRow.querySelector("nh-turn-row")).not.toBeNull();
      expect(sessRow.querySelectorAll(".nh-turn-row__child-skeleton--turn").length).toBe(0);
    });

    const nestedTurn = sessRow.querySelector("nh-turn-row")!;
    nestedTurn.querySelector<HTMLButtonElement>(".nh-turn-row__toggle")!.click();

    await vi.waitFor(() => {
      expect(nestedTurn.querySelectorAll(".nh-turn-row__child-skeleton").length).toBe(5);
    });
    expect(nestedTurn.querySelector("nh-loading")).toBeNull();
    expect(nestedTurn.querySelector(".nh-turn-row__more")).toBeNull();

    resolveTurnRequests({
      turn_totals: { cnt: 1 },
      items: [{
        request_id: "req-1", session_id: "sess_xingchi_001", turn_id: "turn-9",
        timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL",
        src_proto: "openai", protocol: "openai", model_id: "gpt-5", path_summary: "X-1",
        outcome_category: "success", status_code: 200, latency_ms: 210,
        input_tokens: 500, cached_tokens: 200, output_tokens: 100, total_tokens: 800, cost_vnd: 150,
        cache_pct: 40, final_error_message: "", limit_usage: [],
      }],
    });

    await vi.waitFor(() => {
      expect(nestedTurn.querySelector(".nh-turn-row__child-btn")).not.toBeNull();
      expect(nestedTurn.querySelectorAll(".nh-turn-row__child-skeleton").length).toBe(0);
    });
  });
});
