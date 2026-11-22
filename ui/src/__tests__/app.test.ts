import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/app/command-palette";
import "../components/studio/error-script-dialog";
import "../main";
import type { NhApp } from "../main";
import type { NhSegmented } from "../components/common/segmented";

describe("NH Router App Shell & Core Dialogs", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.innerHTML = "";
    document.documentElement.removeAttribute("data-theme");
  });

  it("ignores IME composition Enter on command palette", async () => {
    const el = document.createElement("nh-command-palette") as HTMLElement & { open: boolean; updateComplete: Promise<boolean> };
    el.open = true;
    document.body.appendChild(el);
    await el.updateComplete;
    const input = el.querySelector("input");
    expect(input).not.toBeNull();
    const composingEv = new KeyboardEvent("keydown", { key: "Enter", isComposing: true, bubbles: true });
    input?.dispatchEvent(composingEv);
    expect(el.open).toBe(true);
  });

  it("renders 6 error classes in error script dialog", async () => {
    const el = document.createElement("nh-error-script-dialog") as HTMLElement & { open: boolean; legId: string; updateComplete: Promise<boolean> };
    el.open = true;
    el.legId = "A-1";
    document.body.appendChild(el);
    await el.updateComplete;
    expect(el.querySelectorAll("[data-error-class]").length).toBe(6);
  });

  it("mounts <nh-app> with 5 desktop/mobile nav tabs, 3-state theme switcher, and Ctrl+K shortcut", async () => {
    vi.stubGlobal("EventSource", class {
      addEventListener() {}
      close() {}
    });
    vi.stubGlobal("fetch", vi.fn(async (url: string) => ({
      ok: true,
      json: async () => (url.includes("/health") ? { version: "0.2.0", routing_version: 3 } : { ticket: "t1", kpis: { cache_hit: { hit_rate_pct: 50, cached_tokens: 100, saved_vnd: 500, total_requests: 10, total_tokens: 200, live_rpm: 1, live_tpm: 20 }, cost_today: { actual_cost_vnd: 1000, no_cache_cost_vnd: 1500, cost_per_1m_tokens_vnd: 5000, cost_per_req_vnd: 100 }, errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, error_rate_pct: 0 }, cost_per_turn: { avg_cost_per_turn_vnd: 250, total_turns: 4, max_turn_cost_vnd: 400 } }, chart_series: [], live_activity: { requests: [], turns: [] } }),
    })));

    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await app.updateComplete;

    expect(app.shadowRoot).toBeNull();
    expect(app.querySelectorAll(".nh-nav-tab").length).toBe(5);
    expect(app.querySelectorAll(".nh-bottom-btn").length).toBe(5);

    const themeSeg = app.querySelector<NhSegmented>("nh-segmented")!;
    await themeSeg.updateComplete;
    const darkRadio = Array.from(themeSeg.querySelectorAll<HTMLButtonElement>('[role="radio"]')).find((b) => b.textContent?.includes("Tối"))!;
    darkRadio.click();
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");

    window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true, bubbles: true }));
    await app.updateComplete;
    const palette = app.querySelector<HTMLElement & { open: boolean }>("nh-command-palette")!;
    expect(palette.open).toBe(true);
  });
});
