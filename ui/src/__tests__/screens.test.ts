import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-dashboard";
import "../screens/screen-studio";
import "../screens/screen-providers";
import "../screens/screen-clients";
import "../screens/screen-logs";
import type { NhScreenDashboard } from "../screens/screen-dashboard";
import type { NhScreenStudio } from "../screens/screen-studio";
import type { NhScreenProviders } from "../screens/screen-providers";
import type { NhScreenClients } from "../screens/screen-clients";
import type { NhScreenLogs } from "../screens/screen-logs";

function mockScreenFetch() {
  return vi.fn(async (url: string) => {
    if (url.includes("/api/dashboard/metrics")) {
      return {
        ok: true,
        json: async () => ({
          kpis: {
            cache_hit: { hit_rate_pct: 48, cached_tokens: 4000, saved_vnd: 12000, total_requests: 40, total_tokens: 12000, live_rpm: 2, live_tpm: 600 },
            cost_today: { actual_cost_vnd: 25000, no_cache_cost_vnd: 37000, cost_per_1m_tokens_vnd: 2080, cost_per_req_vnd: 625 },
            errors_24h: { total_router_errors: 1, errors_5xx: 1, errors_timeout: 0, client_4xx: 0, gate_blocked: 0, error_rate_pct: 2.5 },
            cost_per_turn: { avg_cost_per_turn_vnd: 1250, total_turns: 20, max_turn_cost_vnd: 3000 },
          },
          token_summary: { input: 6000, output: 2000, cache_read: 4000 },
          live_activity: { requests: [{ request_id: "r1", client_label: "Cursor", path_summary: "A-1", outcome_category: "success", status_code: 200 }], turns: [] },
          by_client: [{ client_id: "c1", client_label: "Cursor", requests: 40, cost_vnd: 25000, share_pct: 100 }],
          by_type: [{ request_type: "TEXT_TOOL", requests: 40, share_pct: 100, success_rate_pct: 97.5, cache_hit_pct: 48 }],
          by_provider: [{ id: "p1", name: "Anthropic", status: "active", billing_mode: "topup", cost_vnd: 25000, last_balance_vnd: 80000 }],
          top_legs: [{ leg_id: "A-1", requests: 40, error_rate_pct: 2.5, cache_hit_pct: 48, cost_vnd: 25000 }],
          chart_series: [{ bucket_ts: 1700000000, rpm: 1.5, error_pct: 0, errors_5xx: 0, cache_hit_pct: 48, input_tokens: 3000, cached_tokens: 2000, output_tokens: 1000 }],
          recent_versions: [{ version: 2, diff_summary: "Initial setup", committed_by: "admin", committed_at: 1700000000 }],
        }),
      };
    }
    if (url.includes("/api/routing/state")) {
      return {
        ok: true,
        json: async () => ({
          version: 2,
          templates: [{ id: "tpl-std", name: "Chuẩn", sort_order: 0, leg_ids: ["A-1"] }],
          clients: [{ id: "c1", name: "Cursor" }],
        }),
      };
    }
    if (url.includes("/api/routing/catalog")) {
      return {
        ok: true,
        json: async () => ({
          providers: [{ id: "p1", name: "Anthropic", prefix: "A", base_url: "https://api.anthropic.com", protocol: "anthropic_messages", auth_mode: "bearer", billing_mode: "topup", status: "active", last_balance_vnd: 500000 }],
          legs: [{ id: "A-1", provider_id: "p1", name: "Claude Sonnet", model_id: "claude-sonnet-4", enabled: true, max_context: 200000, allow_context_up_to: 200000, capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" } }, error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", cred_type: "api_key", label: "Key #1", masked_value: "sk-••11", status: "active" }] }],
        }),
      };
    }
    if (url.includes("/api/clients")) {
      return {
        ok: true,
        json: async () => ({
          clients: [
            { id: "c1", name: "Cursor", token: "nhc_cursor_1234", token_masked: "nhc_••••1234", enabled: true, is_internal: false, assignments: { TEXT_TOOL: "tpl-std", VISION: null } },
            { id: "c2", name: "DisabledBot", token: "nhc_dis_5678", token_masked: "nhc_••••5678", enabled: false, is_internal: false, assignments: { TEXT_TOOL: "tpl-std" } },
          ],
        }),
      };
    }
    if (url.includes("/api/logs/tags")) {
      return { ok: true, json: async () => ({ tags: [{ tag: "bug-502" }] }) };
    }
    if (url.includes("/api/logs/requests/req-1")) {
      return {
        ok: true,
        json: async () => ({
          request_id: "req-1", session_id: "s1", turn_id: "t1", timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet-4", path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 210, total_tokens: 1200, cost_vnd: 300, tags: [{ tag: "bug-502" }], attempts: [{ attempt_no: 1, leg_id: "A-1", status_code: 200, latency_ms: 210 }],
        }),
      };
    }
    if (url.includes("/api/logs/requests")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          summary: { total_requests: 1, error_rate_pct: 0, p95_latency_ms: 210, total_cost_vnd: 300, cache_hit_pct: 40 },
          items: [{ request_id: "req-1", session_id: "s1", turn_id: "t1", timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet-4", path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 210, input_tokens: 600, cached_tokens: 400, output_tokens: 200, total_tokens: 1200, cost_vnd: 300, cache_pct: 40, final_error_message: "", tags: [{ tag: "bug-502" }] }],
        }),
      };
    }
    if (url.includes("/api/logs/turns")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          summary: { total_turns: 1, avg_cache_pct: 40, avg_cost_per_turn_vnd: 300 },
          items: [{ session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1", client_label: "Cursor", request_count: 1, input_tokens: 600, cached_tokens: 400, output_tokens: 200, total_tokens: 800, latency_ms: 210, cost_vnd: 300, cache_pct: 40, turn_status: "ok", recovered_count: 0, tags: [] }],
        }),
      };
    }
    return { ok: true, json: async () => ({ ok: true }) };
  });
}

describe("Production Screens (§10–§17)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.innerHTML = "";
    sessionStorage.clear();
  });

  it("renders Dashboard with KPIs, chart, attention alerts, and live rows", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-dashboard") as NhScreenDashboard;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("48%");
      expect(el.querySelector("nh-chart")).not.toBeNull();
      expect(el.querySelector(".nh-live-row")).not.toBeNull();
    });
  });

  it("renders Studio with template lane, leg cards, and Inspector", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-leg-card")).not.toBeNull();
      expect(el.querySelector(".nh-studio-inspector")?.textContent).toContain("A-1");
    });
  });

  it("renders Providers with topup card, collapsible legs, and masked key", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Anthropic");
      expect(el.querySelector("nh-masked-secret")).not.toBeNull();
    });
  });

  it("renders Clients table with locked disabled row and assign cells", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-clients") as NhScreenClients;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Cursor");
      expect(el.querySelector(".nh-client-locked nh-assign-cell")).not.toBeNull();
    });
  });

  it("renders Logs table with path cell, tags, pagination, and turns summary", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-path-cell")).not.toBeNull();
      expect(el.querySelector("nh-pagination")).not.toBeNull();
    });
    const radios = el.querySelectorAll<HTMLElement>('nh-segmented [role="radio"]');
    radios[1]?.click();
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Cache TB");
      expect(el.textContent).toContain("300đ/lượt");
    });
  });
});
