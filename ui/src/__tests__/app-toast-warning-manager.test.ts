import { afterEach, describe, expect, it, vi } from "vitest";
import "../main";
import type { NhApp } from "../main";
import { UI_VERSION } from "../main";
import { setActiveUserId } from "../lib/ui-state";
import type { NhToast } from "../components/common/toast";
import type { NhToastWarningManager } from "../components/app/toast-warning-manager/nh-toast-warning-manager";

const WARNING = {
  variant: "warning" as const,
  title: "Cảnh báo cấu hình (2)",
  description: [
    "Leg A6API-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
    "Leg FAN-3: một cảnh báo khác.",
  ].join(" · "),
};

const MOCK_DASHBOARD_PAYLOAD = {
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

function stubAppFetch() {
  vi.stubGlobal("EventSource", class {
    addEventListener() {}
    close() {}
  });
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({
    ok: true,
    json: async () => {
      if (url.includes("/health")) return { version: UI_VERSION, routing_version: 3 };
      if (url.includes("/api/ui/users")) {
        return { version: 1, users: [{ id: "huy", name: "Huy" }], client_owners: {} };
      }
      return MOCK_DASHBOARD_PAYLOAD;
    },
  })));
}

describe("tích hợp quản lý cảnh báo vào topbar", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    localStorage.clear();
    sessionStorage.clear();
    setActiveUserId("all");
  });

  it("có nút Quản lý cảnh báo, mở dialog và tắt cảnh báo từ đây về sau", async () => {
    stubAppFetch();
    setActiveUserId("huy");
    const app = document.createElement("nh-app") as NhApp;
    document.body.appendChild(app);
    await app.updateComplete;
    await new Promise((r) => setTimeout(r, 20));

    const trigger = app.querySelector<HTMLElement>('[aria-label="Quản lý cảnh báo"]')!;
    expect(trigger).not.toBeNull();
    const manager = app.querySelector<NhToastWarningManager>("nh-toast-warning-manager")!;
    const dialog = manager.querySelector<HTMLElement & { updateComplete: Promise<boolean>; querySelector: HTMLElement["querySelector"] }>(
      "nh-dialog#nh-warning-dlg",
    )!;
    await dialog.updateComplete;

    window.dispatchEvent(new CustomEvent("nh-toast-push", { detail: WARNING }));
    const toast = app.querySelector<NhToast>("#nh-global-toast")!;
    await toast.updateComplete;
    expect(toast.querySelectorAll(".nh-toast")).toHaveLength(1);

    trigger.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await vi.waitFor(() => expect(dialog.querySelector("dialog")?.open).toBe(true));
    await manager.updateComplete;
    expect(manager.textContent).toContain("Quản lý cảnh báo");

    manager.querySelector<HTMLElement>('nh-button[data-warning-action="disable-all"]')!
      .dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await manager.updateComplete;

    // Đóng dialog rồi phát lại cảnh báo đã tắt: không còn toast mới.
    manager.querySelector<HTMLElement>('nh-button[label="Đóng"]')!
      .dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await manager.updateComplete;
    await dialog.updateComplete;

    toast.dismissAll();
    await toast.updateComplete;
    window.dispatchEvent(new CustomEvent("nh-toast-push", { detail: WARNING }));
    await toast.updateComplete;
    expect(toast.querySelectorAll(".nh-toast")).toHaveLength(0);
  }, 20000);
});
