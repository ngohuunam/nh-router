import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/common/collapsible";
import type { NhCollapsible } from "../components/common/collapsible";
import { loadSavedPresets, persistSavedPresets } from "../components/logs/filter-bar";
import { applyThemeMode, getThemeMode } from "../lib/theme";
import {
  ACTIVE_USER_STORAGE_KEY,
  ALL_USERS_ID,
  EMPTY_SCOPE_CLIENT_ID,
  getActiveUserId,
  getUserStorageKey,
  patchUserUiState,
  readUserUiState,
  resetWorkspaceConfigForTests,
  resolveScopedClientIdParam,
  setActiveUserId,
  setWorkspaceConfigLocal,
} from "../lib/ui-state";
import "../main";
import { UI_VERSION, type NhApp } from "../main";
import "../screens/screen-clients";
import type { NhScreenClients } from "../screens/screen-clients";
import "../screens/screen-dashboard";
import type { NhScreenDashboard } from "../screens/screen-dashboard";
import "../screens/screen-logs";
import type { NhScreenLogs } from "../screens/screen-logs";
import "../screens/screen-providers";
import type { NhScreenProviders } from "../screens/screen-providers";
import { loadLogsSessionState, saveLogsSessionState } from "../screens/screen-logs-state";
import { createEmptyLogsFilter } from "../components/logs/filter-bar";

describe("Per-browser per-user UI state & workspace filtering", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    document.documentElement.removeAttribute("data-theme");
    localStorage.clear();
    sessionStorage.clear();
    resetWorkspaceConfigForTests();
    window.history.replaceState(null, "", "#");
  });

  it("keeps backwards-compatible keys for 'all' and isolates theme/collapsibles/presets/logs per user", async () => {
    expect(getActiveUserId()).toBe(ALL_USERS_ID);
    expect(getUserStorageKey("color-scheme")).toBe("color-scheme");
    expect(getUserStorageKey("nh_col_lane-1")).toBe("nh_col_lane-1");
    expect(getUserStorageKey("nh_logs_saved_presets_v1")).toBe("nh_logs_saved_presets_v1");

    applyThemeMode("light", true);
    expect(localStorage.getItem("color-scheme")).toBe("light");

    setActiveUserId("huy");
    expect(getUserStorageKey("color-scheme")).toBe("nh_u_huy::color-scheme");
    expect(getThemeMode()).toBe("auto");
    applyThemeMode("dark", true);
    expect(localStorage.getItem("nh_u_huy::color-scheme")).toBe("dark");
    expect(localStorage.getItem("color-scheme")).toBe("light");

    persistSavedPresets([{ id: "p1", name: "Huy Errors", patch: { outcomes: ["final_error"] } }]);
    expect(loadSavedPresets()).toHaveLength(1);
    saveLogsSessionState({
      viewMode: "turns",
      pageSize: 25,
      filter: createEmptyLogsFilter(),
      diagFilter: { q: "", minSeverity: "", severity: "", category: "", eventCode: "", source: "", requestId: "", traceId: "", legId: "", providerId: "", clientId: "", since: "1h", until: "" },
      sysFilter: { q: "", minSeverity: "", severity: "", category: "", eventCode: "", component: "", since: "1h", until: "" },
    });

    const col = document.createElement("nh-collapsible") as NhCollapsible;
    col.variant = "lane";
    col.heading = "Lane Test";
    col.storageKey = "lane-1";
    document.body.appendChild(col);
    await col.updateComplete;
    col.querySelector<HTMLButtonElement>(".nh-collapsible__trigger")!.click();
    expect(localStorage.getItem("nh_u_huy::nh_col_lane-1")).toBe("1");
    expect(localStorage.getItem("nh_col_lane-1")).toBeNull();

    setActiveUserId("qa");
    await col.updateComplete;
    expect(getThemeMode()).toBe("auto");
    expect(loadSavedPresets()).toEqual([]);
    expect(loadLogsSessionState()).toBeNull();
    expect(col.open).toBe(false);

    setActiveUserId("huy");
    await col.updateComplete;
    expect(getThemeMode()).toBe("dark");
    expect(loadSavedPresets()[0]?.name).toBe("Huy Errors");
    expect(loadLogsSessionState()?.viewMode).toBe("turns");
    expect(col.open).toBe(true);
  });

  it("restores per-user tab & dashboard/providers preferences locally", async () => {
    setWorkspaceConfigLocal({
      version: 1,
      users: [{ id: "huy", name: "Huy" }],
      client_owners: { "cli-1": "huy" },
    });
    setActiveUserId("huy");
    patchUserUiState({
      tab: "providers",
      dashboard: { windowSec: "3600", chartMode: "tokens" },
      providers: { billingFilter: "topup", expandedProviders: { "p-1": true }, expandedLegs: {} },
    });

    const fetchedUrls: string[] = [];
    vi.stubGlobal("EventSource", class { addEventListener() {} close() {} });
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      fetchedUrls.push(url);
      if (url.includes("/health")) return { ok: true, json: async () => ({ version: UI_VERSION, routing_version: 2 }) };
      if (url.includes("/api/ui/users")) {
        return { ok: true, json: async () => ({ version: 1, users: [{ id: "huy", name: "Huy" }], client_owners: { "cli-1": "huy" } }) };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [
              { id: "p-1", name: "Prov 1", prefix: "P1", base_url: "https://api.example.com", protocol: "openai", auth_mode: "api_key", billing_mode: "topup", status: "active" },
              { id: "p-2", name: "Prov 2", prefix: "P2", base_url: "https://api2.example.com", protocol: "anthropic", auth_mode: "api_key", billing_mode: "subscription", status: "active" },
            ],
            legs: [],
          }),
        };
      }
      if (url.includes("/api/dashboard/metrics")) {
        return {
          ok: true,
          json: async () => ({
            kpis: {
              cache_hit: { hit_rate_pct: 0, cached_tokens: 0, saved_vnd: 0, total_requests: 0, total_tokens: 0, live_rpm: 0, live_tpm: 0 },
              cost_today: { actual_cost_vnd: 0, no_cache_cost_vnd: 0, cost_per_1m_tokens_vnd: 0, cost_per_req_vnd: 0 },
              errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, gate_blocked: 0, error_rate_pct: 0 },
              cost_per_turn: { avg_cost_per_turn_vnd: 0, total_turns: 0, max_turn_cost_vnd: 0 },
            },
            chart_series: [],
            live_activity: { requests: [], turns: [], sessions: [] },
          }),
        };
      }
      return { ok: true, json: async () => ({}) };
    }));

    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await vi.waitFor(() => {
      const prov = app.querySelector("nh-screen-providers") as NhScreenProviders | null;
      expect(prov).not.toBeNull();
      expect(prov!.textContent).toContain("Prov 1");
      expect(prov!.textContent).not.toContain("Prov 2");
    });

    expect(readUserUiState("huy").tab).toBe("providers");

    // Mount dashboard directly -> loads windowSec=3600 and scoped client_id=cli-1
    const dash = document.createElement("nh-screen-dashboard") as NhScreenDashboard;
    document.body.appendChild(dash);
    await vi.waitFor(() => {
      expect(fetchedUrls.some((u) => u.includes("/api/dashboard/metrics?window_seconds=3600&client_id=cli-1"))).toBe(true);
    });
  });

  it("supports topbar user switcher + user manager dialog + clients filtering & owner assignment", async () => {
    let store = {
      version: 1,
      users: [{ id: "huy", name: "Huy" }, { id: "qa", name: "Team QA" }],
      client_owners: { "cli-1": "huy" } as Record<string, string>,
    };
    const clientsList = [
      { id: "cli-1", name: "Claude Code", token: "sk-1", token_masked: "sk-••1", enabled: true, is_internal: false, assignments: { TEXT_TOOL: "tpl-1" } },
      { id: "cli-2", name: "Cursor", token: "sk-2", token_masked: "sk-••2", enabled: true, is_internal: false, assignments: { TEXT_TOOL: "tpl-1" } },
    ];

    vi.stubGlobal("EventSource", class { addEventListener() {} close() {} });
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method || "GET";
      if (url.includes("/health")) return { ok: true, json: async () => ({ version: UI_VERSION, routing_version: 2 }) };
      if (url === "/api/ui/users" && method === "GET") return { ok: true, json: async () => store };
      if (url === "/api/ui/users" && method === "POST") {
        const b = JSON.parse(String(init?.body || "{}")) as { name: string };
        const user = { id: "dev", name: b.name };
        store = { ...store, users: [...store.users, user] };
        return { ok: true, json: async () => ({ user, ...store }) };
      }
      if (url.startsWith("/api/ui/client-owners/") && method === "PATCH") {
        const cid = decodeURIComponent(url.split("/").pop() || "");
        const b = JSON.parse(String(init?.body || "{}")) as { user_id?: string };
        const nextOwners = { ...store.client_owners };
        if (b.user_id) nextOwners[cid] = b.user_id;
        else delete nextOwners[cid];
        store = { ...store, client_owners: nextOwners };
        return { ok: true, json: async () => store };
      }
      if (url === "/api/clients") return { ok: true, json: async () => ({ clients: clientsList }) };
      if (url === "/api/routing/state") return { ok: true, json: async () => ({ version: 2, templates: [{ id: "tpl-1", name: "Main", leg_ids: [] }], legs: [] }) };
      if (url === "/api/routing/catalog") return { ok: true, json: async () => ({ providers: [], legs: [] }) };
      if (url.includes("/api/dashboard/metrics")) {
        return {
          ok: true,
          json: async () => ({
            kpis: {
              cache_hit: { hit_rate_pct: 0, cached_tokens: 0, saved_vnd: 0, total_requests: 0, total_tokens: 0, live_rpm: 0, live_tpm: 0 },
              cost_today: { actual_cost_vnd: 0, no_cache_cost_vnd: 0, cost_per_1m_tokens_vnd: 0, cost_per_req_vnd: 0 },
              errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, gate_blocked: 0, error_rate_pct: 0 },
              cost_per_turn: { avg_cost_per_turn_vnd: 0, total_turns: 0, max_turn_cost_vnd: 0 },
            },
            chart_series: [],
            live_activity: { requests: [], turns: [], sessions: [] },
          }),
        };
      }
      if (url.includes("/api/dashboard/metrics")) {
        return {
          ok: true,
          json: async () => ({
            kpis: {
              cache_hit: { hit_rate_pct: 0, cached_tokens: 0, saved_vnd: 0, total_requests: 0, total_tokens: 0, live_rpm: 0, live_tpm: 0 },
              cost_today: { actual_cost_vnd: 0, no_cache_cost_vnd: 0, cost_per_1m_tokens_vnd: 0, cost_per_req_vnd: 0 },
              errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, gate_blocked: 0, error_rate_pct: 0 },
              cost_per_turn: { avg_cost_per_turn_vnd: 0, total_turns: 0, max_turn_cost_vnd: 0 },
            },
            chart_series: [],
            live_activity: { requests: [], turns: [], sessions: [] },
          }),
        };
      }
      return { ok: true, json: async () => ({}) };
    }));

    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await vi.waitFor(() => {
      const sel = app.querySelector<HTMLSelectElement>(".nh-user-select");
      expect(sel?.options.length).toBe(3);
    });

    // Navigate to Clients and filter by user 'huy'
    app.querySelector<HTMLButtonElement>('[data-nav-tab="clients"]')!.click();
    await vi.waitFor(() => {
      const cli = app.querySelector<NhScreenClients>("nh-screen-clients");
      expect(cli?.textContent).toContain("Claude Code");
      expect(cli?.textContent).toContain("Cursor");
    });

    const userSel = app.querySelector<HTMLSelectElement>(".nh-user-select")!;
    userSel.value = "huy";
    userSel.dispatchEvent(new Event("change", { bubbles: true }));
    await vi.waitFor(() => {
      const tbl = app.querySelector("nh-screen-clients nh-table");
      expect(tbl?.textContent).toContain("Claude Code");
      expect(tbl?.textContent).not.toContain("Cursor");
    });

    // Switch to 'qa' (0 clients) -> empty state CTA returns to 'all'
    userSel.value = "qa";
    userSel.dispatchEvent(new Event("change", { bubbles: true }));
    await vi.waitFor(() => {
      expect(app.querySelector("nh-screen-clients")?.textContent).toContain("chưa có Client nào");
    });
    const cta = app.querySelector("nh-screen-clients nh-empty-state nh-button");
    cta?.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await vi.waitFor(() => {
      expect(getActiveUserId()).toBe(ALL_USERS_ID);
      expect(app.querySelectorAll<HTMLSelectElement>(".nh-client-owner-select").length).toBe(2);
    });

    // Assign cli-2 -> 'qa' via inline select
    const ownerSelects = app.querySelectorAll<HTMLSelectElement>(".nh-client-owner-select");
    ownerSelects[1]!.value = "qa";
    ownerSelects[1]!.dispatchEvent(new Event("change", { bubbles: true }));
    await vi.waitFor(() => {
      expect(store.client_owners["cli-2"]).toBe("qa");
    });
  });

  it("syncs the displayed user and theme after another tab changes or clears localStorage", async () => {
    const config = { version: 1, users: [{ id: "huy", name: "Huy" }, { id: "qa", name: "QA" }], client_owners: {} };
    setWorkspaceConfigLocal(config);
    setActiveUserId("huy");
    localStorage.setItem("nh_u_qa::color-scheme", "dark");
    window.history.replaceState(null, "", "#providers");
    vi.stubGlobal("EventSource", class { addEventListener() {} close() {} });
    vi.stubGlobal("fetch", vi.fn(async (url: string) => ({
      ok: true,
      json: async () => url === "/api/ui/users" ? config : { providers: [], legs: [], version: UI_VERSION },
    })));
    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await vi.waitFor(() => expect(app.querySelector<HTMLSelectElement>(".nh-user-select")?.value).toBe("huy"));

    localStorage.setItem(ACTIVE_USER_STORAGE_KEY, "qa");
    window.dispatchEvent(new StorageEvent("storage", {
      key: ACTIVE_USER_STORAGE_KEY, oldValue: "huy", newValue: "qa", storageArea: localStorage,
    }));
    await app.updateComplete;
    expect(app.querySelector<HTMLSelectElement>(".nh-user-select")?.value).toBe("qa");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(getActiveUserId()).toBe("qa");

    localStorage.clear();
    window.dispatchEvent(new StorageEvent("storage", { key: null, storageArea: localStorage }));
    await app.updateComplete;
    expect(app.querySelector<HTMLSelectElement>(".nh-user-select")?.value).toBe(ALL_USERS_ID);
  });

  it("replaces the previous user's Logs URL before a reload", async () => {
    setWorkspaceConfigLocal({
      version: 1, users: [{ id: "huy", name: "Huy" }, { id: "qa", name: "QA" }],
      client_owners: { "cli-a": "huy", "cli-b": "qa" },
    });
    setActiveUserId("huy");
    window.history.replaceState(null, "", "#logs?client_id=cli-a");
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      calls.push(url);
      return { ok: true, json: async () => ({ total: 0, summary: {}, items: [], clients: [], providers: [], legs: [], tags: [] }) };
    }));
    const logs = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(logs);
    await logs.updateComplete;
    setActiveUserId("qa");
    await logs.updateComplete;
    expect(window.location.hash).not.toContain("cli-a");
    logs.remove();
    calls.length = 0;
    const reloaded = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(reloaded);
    await vi.waitFor(() => expect(calls.some((url) => url.includes("/api/logs/requests?") && url.includes("client_id=cli-b"))).toBe(true));
  });

  it("restores a default-open collapsible for a user without saved state", async () => {
    setActiveUserId("huy");
    const col = document.createElement("nh-collapsible") as NhCollapsible;
    col.variant = "lane";
    col.open = true;
    col.storageKey = "default-open";
    document.body.appendChild(col);
    await col.updateComplete;
    col.querySelector<HTMLButtonElement>(".nh-collapsible__trigger")!.click();
    expect(col.open).toBe(false);
    setActiveUserId("qa");
    await col.updateComplete;
    expect(col.open).toBe(true);
    setActiveUserId("huy");
    await col.updateComplete;
    expect(col.open).toBe(false);
  });

  it("scopes Logs API queries and short-circuits empty user scopes cleanly", async () => {
    setWorkspaceConfigLocal({
      version: 1,
      users: [{ id: "huy", name: "Huy" }, { id: "empty-u", name: "Empty" }],
      client_owners: { "cli-1": "huy", "cli-2": "huy" },
    });
    expect(resolveScopedClientIdParam("", "huy").effectiveClientId).toBe("cli-1,cli-2");
    expect(resolveScopedClientIdParam("cli-2", "huy").effectiveClientId).toBe("cli-2");
    expect(resolveScopedClientIdParam("cli-9", "huy").emptyScope).toBe(true);
    expect(resolveScopedClientIdParam("", "empty-u").effectiveClientId).toBe(EMPTY_SCOPE_CLIENT_ID);

    setActiveUserId("huy");
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      calls.push(url);
      if (url.includes("/api/logs/requests")) return { ok: true, json: async () => ({ total: 0, summary: {}, items: [] }) };
      if (url.includes("/api/logs/facets")) return { ok: true, json: async () => ({ total: 0, outcomes: [], clients: [], providers: [], models: [], legs: [], templates: [], error_classes: [], status_codes: [], src_protos: [], dst_protos: [], warning_codes: [], tags: [], config_versions: [], counters: {} }) };
      return { ok: true, json: async () => ({ clients: [], providers: [], legs: [], tags: [] }) };
    }));

    const logs = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(logs);
    await vi.waitFor(() => {
      expect(calls.some((u) => u.includes("/api/logs/requests") && u.includes("client_id=cli-1%2Ccli-2"))).toBe(true);
    });

    // Switch to empty-u -> should short-circuit without calling /api/logs/requests
    const beforeCount = calls.filter((u) => u.includes("/api/logs/requests")).length;
    setActiveUserId("empty-u");
    await new Promise((r) => setTimeout(r, 30));
    const afterCount = calls.filter((u) => u.includes("/api/logs/requests")).length;
    expect(afterCount).toBe(beforeCount);
  });
});
