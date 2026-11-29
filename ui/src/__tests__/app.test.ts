import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/app/command-palette";
import "../components/studio/error-script-dialog";
import "../main";
import { UI_VERSION, type NhApp } from "../main";
import type { NhSegmented } from "../components/common/segmented";
import type { NhDialog } from "../components/common/dialog";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

const MOCK_HEALTH_APP_PAYLOAD = {
  ticket: "t1",
  kpis: {
    cache_hit: { hit_rate_pct: 50, cached_tokens: 100, saved_vnd: 500, total_requests: 10, total_tokens: 200, live_rpm: 1, live_tpm: 20 },
    cost_today: { actual_cost_vnd: 1000, no_cache_cost_vnd: 1500, cost_per_1m_tokens_vnd: 5000, cost_per_req_vnd: 100 },
    errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, errors_4xx: 0, gate_blocked: 0, error_rate_pct: 0 },
    cost_per_turn: { avg_cost_per_turn_vnd: 250, total_turns: 4, max_turn_cost_vnd: 400 },
  },
  token_summary: { input: 100, output: 100, cache_read: 50 },
  chart_series: [],
  live_activity: { requests: [], turns: [] },
};

function stubAppFetch(health: { version: string; routing_version: number }) {
  vi.stubGlobal("EventSource", class {
    addEventListener() {}
    close() {}
  });
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({
    ok: true,
    json: async () => (url.includes("/health") ? health : MOCK_HEALTH_APP_PAYLOAD),
  })));
}

describe("NH Router App Shell & Core Dialogs", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.innerHTML = "";
    document.documentElement.removeAttribute("data-theme");
    localStorage.clear();
    sessionStorage.clear();
    resetWorkspaceConfigForTests();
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

  it("renders 7 error classes in error script dialog", async () => {
    const el = document.createElement("nh-error-script-dialog") as HTMLElement & { open: boolean; legId: string; updateComplete: Promise<boolean> };
    el.open = true;
    el.legId = "A-1";
    document.body.appendChild(el);
    await el.updateComplete;
    expect(el.querySelectorAll("[data-error-class]").length).toBe(7);
  });

  it("mounts <nh-app> with 5 desktop/mobile nav tabs, 3-state theme switcher, and Ctrl+K shortcut", async () => {
    stubAppFetch({ version: UI_VERSION, routing_version: 3 });

    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await new Promise((r) => setTimeout(r, 30));
    await app.updateComplete;

    expect(app.shadowRoot).toBeNull();
    expect(app.querySelectorAll(".nh-nav-tab").length).toBe(5);
    expect(app.querySelectorAll(".nh-bottom-btn").length).toBe(5);
    const badge = app.querySelector<HTMLElement & { variant: string; label: string }>(".nh-version-badge")!;
    expect(badge).not.toBeNull();
    expect(badge.variant).toBe("info");
    expect(badge.label).toBe(`v${UI_VERSION} · r3`);
    expect(document.title).toContain(`v${UI_VERSION}`);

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

  it("renders user form before opening and retains its DOM throughout close/reopen", async () => {
    stubAppFetch({ version: UI_VERSION, routing_version: 3 });
    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await app.updateComplete;
    const dialog = app.querySelector<NhDialog>("#nh-users-dlg")!;
    await dialog.updateComplete;
    const trigger = app.querySelector('[aria-label="Quản lý người dùng"]')!;
    const opened = vi.fn(() => {
      expect(dialog.querySelector('nh-form-field input')).not.toBeNull();
    });
    dialog.addEventListener("nh-dialog-open", opened);
    trigger.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await vi.waitFor(() => expect(opened).toHaveBeenCalledOnce());
    const form = dialog.querySelector(".nh-stack");
    const closeButton = dialog.querySelector('nh-button[label="Đóng"]')!;
    closeButton.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await app.updateComplete;
    await dialog.updateComplete;
    expect(dialog.querySelector("dialog")!.open).toBe(false);
    expect(dialog.querySelector(".nh-stack")).toBe(form);
    expect(dialog.querySelector('nh-form-field input')).not.toBeNull();
    trigger.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await vi.waitFor(() => expect(opened).toHaveBeenCalledTimes(2));
    expect(dialog.querySelector(".nh-stack")).toBe(form);
  });

  it("cancels a pending user-dialog open when closed before render settles", async () => {
    stubAppFetch({ version: UI_VERSION, routing_version: 3 });
    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await app.updateComplete;
    const dialog = app.querySelector<NhDialog>("#nh-users-dlg")!;
    await dialog.updateComplete;
    const opened = vi.fn();
    dialog.addEventListener("nh-dialog-open", opened);
    app.querySelector('[aria-label="Quản lý người dùng"]')!
      .dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    dialog.querySelector('nh-button[label="Đóng"]')!
      .dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await app.updateComplete;
    await dialog.updateComplete;
    expect(opened).not.toHaveBeenCalled();
    expect(dialog.querySelector("dialog")!.open).toBe(false);
  });

  it("highlights backend/UI version mismatch with warning badge and handles offline health", async () => {
    stubAppFetch({ version: "9.9.9", routing_version: 5 });

    const mismatchApp = document.createElement("nh-app") as NhApp;
    document.body.appendChild(mismatchApp);
    await new Promise((r) => setTimeout(r, 30));
    await mismatchApp.updateComplete;

    const warnBadge = mismatchApp.querySelector<HTMLElement & { variant: string; label: string }>(".nh-version-badge")!;
    expect(warnBadge.variant).toBe("warning");
    expect(warnBadge.label).toBe(`BE v9.9.9 ≠ UI v${UI_VERSION}`);
    expect(document.title).toContain(`BE v9.9.9 ≠ UI v${UI_VERSION}`);
    mismatchApp.remove();

    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new Error("offline");
    }));
    const offlineApp = document.createElement("nh-app") as NhApp;
    document.body.appendChild(offlineApp);
    await new Promise((r) => setTimeout(r, 30));
    await offlineApp.updateComplete;

    const offBadge = offlineApp.querySelector<HTMLElement & { variant: string; label: string }>(".nh-version-badge")!;
    expect(offBadge.variant).toBe("neutral");
    expect(offBadge.label).toBe(`UI v${UI_VERSION}`);
  });

  it("places nav tabs before dynamic badges and hydrates cached tab data immediately on revisit without redundant ViewTransitions", async () => {
    let dashboardCalls = 0;
    let resolveSecondDash!: (v: unknown) => void;
    vi.stubGlobal("EventSource", class {
      addEventListener() {}
      close() {}
    });
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/health")) {
        return { ok: true, json: async () => ({ version: UI_VERSION, routing_version: 3 }) };
      }
      if (url.includes("/api/dashboard/metrics")) {
        dashboardCalls += 1;
        if (dashboardCalls === 2) {
          return {
            ok: true,
            json: async () => await new Promise((res) => { resolveSecondDash = res; }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            ...MOCK_HEALTH_APP_PAYLOAD,
            kpis: {
              ...MOCK_HEALTH_APP_PAYLOAD.kpis,
              cache_hit: { ...MOCK_HEALTH_APP_PAYLOAD.kpis.cache_hit, hit_rate_pct: dashboardCalls === 1 ? 50 : 77 },
            },
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return { ok: true, json: async () => ({ providers: [], legs: [] }) };
      }
      return { ok: true, json: async () => ({}) };
    }));

    const startVtSpy = vi.fn((cb: () => void | Promise<void>) => {
      const done = Promise.resolve(cb()).then(() => undefined);
      return { finished: done };
    });
    const docVt = document as unknown as { startViewTransition?: unknown };
    docVt.startViewTransition = startVtSpy;

    try {
      const app = document.createElement("nh-app") as NhApp;
      document.body.appendChild(app);
      await vi.waitFor(() => {
        expect(app.textContent).toContain("50,0%");
      });

      const leftBar = app.querySelector(".nh-topbar__left")!;
      const navIdx = Array.from(leftBar.children).findIndex((c) => c.classList.contains("nh-nav-desktop"));
      const badgeIdx = Array.from(leftBar.children).findIndex((c) => c.classList.contains("nh-version-badge"));
      expect(navIdx).toBeGreaterThan(-1);
      expect(badgeIdx).toBeGreaterThan(navIdx);

      // Clicking already-active dashboard tab must not fire a redundant transition
      app.querySelector<HTMLButtonElement>('[data-nav-tab="dashboard"]')!.click();
      expect(startVtSpy).toHaveBeenCalledTimes(0);

      // Switch to Providers, then back to Dashboard while 2nd dashboard fetch is pending
      app.querySelector<HTMLButtonElement>('[data-nav-tab="providers"]')!.click();
      await vi.waitFor(() => {
        expect(app.querySelector("nh-screen-providers")).not.toBeNull();
      });

      app.querySelector<HTMLButtonElement>('[data-nav-tab="dashboard"]')!.click();
      await vi.waitFor(() => {
        const dash = app.querySelector("nh-screen-dashboard");
        expect(dash).not.toBeNull();
        expect(dash!.textContent).toContain("50,0%");
        expect(dash!.querySelector("nh-loading[variant='skeleton']")).toBeNull();
      });

      resolveSecondDash({
        ...MOCK_HEALTH_APP_PAYLOAD,
        kpis: {
          ...MOCK_HEALTH_APP_PAYLOAD.kpis,
          cache_hit: { ...MOCK_HEALTH_APP_PAYLOAD.kpis.cache_hit, hit_rate_pct: 77 },
        },
      });
      await vi.waitFor(() => {
        expect(app.querySelector("nh-screen-dashboard")?.textContent).toContain("77,0%");
      });
    } finally {
      delete docVt.startViewTransition;
    }
  });
});
