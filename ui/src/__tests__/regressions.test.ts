import { afterEach, describe, expect, it, vi } from "vitest";
import { html } from "lit";
import "../components/common/collapsible";
import "../screens/screen-providers";
import "../screens/screen-logs";
import "../main";
import { calcCachePct } from "../lib/format-vi";
import { applyDraftOpWithState, getActiveDraft, setActiveDraft } from "../lib/draft-store";
import type { NhCollapsible } from "../components/common/collapsible";

const MOCK_PROVIDERS = [
  { id: "prov-topup", name: "Mock OpenAI", prefix: "MO", protocol: "openai", billing_mode: "topup", auth_mode: "api_key", status: "active", base_url: "http://127.0.0.1:19101/v1", enabled: true },
  { id: "prov-sub", name: "Mock Anthropic", prefix: "MA", protocol: "anthropic", billing_mode: "subscription", auth_mode: "api_key", status: "active", base_url: "http://127.0.0.1:19101", enabled: true },
];

const MOCK_LEGS = [
  { id: "MO-1", provider_id: "prov-topup", name: "MO-1", model_id: "mock-gpt-4o", max_context: 128000, enabled: true, credentials: [] },
];

const MOCK_TURNS = [
  {
    session_id: "s1",
    turn_id: "turn-1",
    started_at: 1700000000,
    client_id: "c1",
    client_label: "Claude Code Local",
    request_count: 2,
    input_tokens: 600,
    cached_tokens: 400,
    output_tokens: 200,
    total_tokens: 800,
    latency_ms: 210,
    cost_vnd: 300,
    cache_pct: 67,
    turn_status: "ok",
    recovered_count: 0,
    tags: [],
  },
];

const MOCK_DASHBOARD = {
  kpis: {
    cache_hit: { hit_rate_pct: 50, cached_tokens: 400, saved_vnd: 100, total_requests: 1, total_tokens: 800, live_rpm: 1, live_tpm: 800 },
    cost_today: { actual_cost_vnd: 300, no_cache_cost_vnd: 400, cost_per_1m_tokens_vnd: 375000, cost_per_req_vnd: 300 },
    errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, errors_4xx: 0, gate_blocked: 0, error_rate_pct: 0 },
    cost_per_turn: { avg_cost_per_turn_vnd: 300, total_turns: 1, max_turn_cost_vnd: 300 },
  },
  token_summary: { input: 600, output: 200, cache_read: 400 },
  live_activity: { requests: [], turns: MOCK_TURNS },
  by_client: [],
  by_type: [],
  by_provider: [],
  top_legs: [],
  recent_versions: [],
  chart_series: [],
};

function jsonRes(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

function stubRouterFetch() {
  const urls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const u = String(input);
    urls.push(u);
    if (u.includes("/routing/catalog")) return jsonRes({ providers: MOCK_PROVIDERS, legs: MOCK_LEGS });
    if (u.includes("/dashboard")) return jsonRes(MOCK_DASHBOARD);
    if (u.includes("/logs/turns")) return jsonRes({ items: MOCK_TURNS, total: 1 });
    if (u.includes("/logs/requests")) return jsonRes({ items: [], total: 0 });
    return jsonRes({ items: [], status: "ok", mode: "local_trusted", capabilities: [], version: "0.3.0" });
  }));
  return urls;
}

afterEach(() => {
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

describe("UI E2E Regressions", () => {
  it("renders actions inside nh-collapsible details body and lane header", async () => {
    const det = document.createElement("nh-collapsible") as NhCollapsible;
    det.variant = "details";
    det.heading = "Chi tiết";
    det.actions = html`<button id="det-act">+ Key</button>`;
    det.body = html`<div id="det-body">Nội dung</div>`;
    document.body.appendChild(det);
    await det.updateComplete;
    expect(det.querySelector("summary #det-act")).toBeNull();
    expect(det.querySelector(".nh-collapsible__details-body .nh-collapsible__details-actions #det-act")).not.toBeNull();

    const lane = document.createElement("nh-collapsible") as NhCollapsible;
    lane.variant = "lane";
    lane.heading = "Lane";
    lane.actions = html`<button id="lane-act">Sửa</button>`;
    document.body.appendChild(lane);
    await lane.updateComplete;
    expect(lane.querySelector(".nh-collapsible__lane-header .nh-collapsible__actions #lane-act")).not.toBeNull();
  });

  it("computes inclusive calcCachePct and clamps overflow", () => {
    expect(calcCachePct(4000, 3200)).toBe(80);
    expect(calcCachePct(0, 100)).toBeNull();
    expect(calcCachePct(100, 250)).toBe(100);
  });

  it("renders + Key / Sửa Leg and filters providers via quick filter chips", async () => {
    stubRouterFetch();
    const el = document.createElement("nh-screen-providers") as HTMLElement & { updateComplete: Promise<boolean> };
    document.body.appendChild(el);
    await new Promise((r) => setTimeout(r, 40));
    await el.updateComplete;

    expect(el.textContent).toContain("+ Key");
    expect(el.textContent).toContain("Sửa Leg");
    const chips = Array.from(el.querySelectorAll(".nh-quick-filter__chip")) as HTMLButtonElement[];
    const subChip = chips.find((c) => c.textContent?.includes("Subscription"));
    expect(subChip).toBeDefined();
    subChip!.click();
    await el.updateComplete;
    expect(el.textContent).toContain("Mock Anthropic");
    expect(el.textContent).not.toContain("Mock OpenAI");
  });

  it("filters logs with outcome= and renders inclusive turn total_tokens and latency_ms", async () => {
    const urls = stubRouterFetch();
    const el = document.createElement("nh-screen-logs") as HTMLElement & { updateComplete: Promise<boolean> };
    document.body.appendChild(el);
    await new Promise((r) => setTimeout(r, 40));
    await el.updateComplete;

    const chips = Array.from(el.querySelectorAll(".nh-quick-filter__chip")) as HTMLButtonElement[];
    const recChip = chips.find((c) => c.textContent?.includes("Đã cứu"));
    expect(recChip).toBeDefined();
    recChip!.click();
    await new Promise((r) => setTimeout(r, 30));
    expect(urls.some((u) => u.includes("outcome=recovered"))).toBe(true);

    const segBtns = Array.from(el.querySelectorAll("nh-segmented button")) as HTMLButtonElement[];
    const turnsBtn = segBtns.find((b) => b.textContent?.includes("Lượt prompt"));
    expect(turnsBtn).toBeDefined();
    turnsBtn!.click();
    await new Promise((r) => setTimeout(r, 40));
    await el.updateComplete;

    const text = el.textContent ?? "";
    expect(text).toContain("800 tok");
    expect(text).toContain("210 ms");
    expect(text).not.toContain("1,2k");
  });

  it("renders Nhật ký mobile nav label and separate desktop/mobile command buttons", async () => {
    stubRouterFetch();
    const app = document.createElement("nh-app") as HTMLElement & { updateComplete: Promise<boolean> };
    document.body.appendChild(app);
    await new Promise((r) => setTimeout(r, 40));
    await app.updateComplete;

    const mobileNavText = app.querySelector(".nh-bottom-nav")?.textContent ?? "";
    expect(mobileNavText).toContain("Nhật ký");
    expect(mobileNavText).not.toContain("Logs");
    expect(app.querySelector(".nh-topbar__right .nh-desktop-only nh-button")).not.toBeNull();
    expect(app.querySelector(".nh-topbar__right .nh-mobile-only nh-button[icon-only]")).not.toBeNull();
  });

  it("clears stale draft on 404 Draft not found and retries once when empty", async () => {
    setActiveDraft({
      draft_id: "draft-stale",
      base_version: 1,
      draft_revision: 1,
      changes_count: 0,
      summary_lines: [],
      is_destructive: false,
      state: { templates: [], leg_overrides: {}, client_assignments: {} },
    });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const u = String(input);
      if (u.includes("/draft-stale/ops")) {
        return new Response(JSON.stringify({ detail: "Draft not found: draft-stale" }), {
          status: 404,
          headers: { "content-type": "application/json" },
        });
      }
      if (u.endsWith("/api/routing/drafts")) {
        return jsonRes({
          draft_id: "draft-fresh",
          base_version: 2,
          draft_revision: 1,
          state: { templates: [], leg_overrides: {}, client_assignments: {} },
        });
      }
      if (u.includes("/draft-fresh/ops")) return jsonRes({ draft_revision: 2 });
      if (u.includes("/draft-fresh/diff")) return jsonRes({ draft_revision: 2, changes_count: 1, summary_lines: ["+ tpl"], is_destructive: false });
      return jsonRes({ version: 2 });
    }));

    const out = await applyDraftOpWithState("create_template", { name: "Primary" }, (s) => s, 2);
    expect(out.session.draft_id).toBe("draft-fresh");
    expect(getActiveDraft()?.draft_id).toBe("draft-fresh");

    setActiveDraft({
      draft_id: "draft-stale",
      base_version: 2,
      draft_revision: 3,
      changes_count: 2,
      summary_lines: ["dirty"],
      is_destructive: false,
      state: { templates: [], leg_overrides: {}, client_assignments: {} },
    });
    await expect(applyDraftOpWithState("create_template", { name: "X" }, (s) => s, 2)).rejects.toThrow(/Draft not found/);
    expect(getActiveDraft()).toBeNull();
  });
});
