import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/app/command-palette";
import type { NhCommandPalette } from "../components/app/command-palette/nh-command-palette";
import "../components/common/dialog";
import type { NhDialog } from "../components/common/dialog/nh-dialog";
import "../components/common/form-field";
import type { NhFormField } from "../components/common/form-field/nh-form-field";
import "../components/common/popover";
import "../components/common/toast";
import type { NhToast } from "../components/common/toast/nh-toast";
import "../components/dashboard/chart";
import "../components/logs/attempt-list";
import "../components/logs/pagination";
import "../components/logs/turn-row";
import { setActiveDraft } from "../lib/draft-store";
import "../screens/screen-dashboard";
import "../screens/screen-logs";
import type { NhScreenLogs } from "../screens/screen-logs";
import "../screens/screen-providers";
import { defaultLegCaps } from "../screens/screen-providers";
import { validateTurnLimitPair } from "../screens/screen-providers-dialogs";
import "../screens/screen-studio";
import { handleChainPointerDown } from "../screens/screen-studio-drag";

describe("UI Bug Fixes v0.4.2 (BUG-78 .. BUG-88)", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    setActiveDraft(null);
    document.body.innerHTML = "";
    localStorage.clear();
    sessionStorage.clear();
  });

  it("BUG-78 & BUG-80: preserves unsupported capabilities & rejects orphan allow turn limit", () => {
    const caps = defaultLegCaps(
      { VISION: { supported: true, mode: "block" } },
      { VISION: { supported: false, mode: "block" } },
    );
    expect(caps.VISION.supported).toBe(false);
    expect(caps.VISION.mode).toBe("block");

    const err = validateTurnLimitPair("", "3");
    expect(err.allowErr).toContain("tối đa");
  });

  it("BUG-83 & BUG-84: Dashboard/Logs race guard & zero Lit change-in-update warning on deep-link", async () => {
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const fetchMock = vi.fn(async (url: string) => {
      if (url.startsWith("/api/logs/requests/req-1/diagnostics")) {
        return new Response(JSON.stringify({ events: [] }), { status: 200 });
      }
      if (url.startsWith("/api/logs/requests/req-1")) {
        return new Response(JSON.stringify({ request_id: "req-1", timestamp: 1730000000, status_code: 200 }), { status: 200 });
      }
      if (url.startsWith("/api/logs/tags")) {
        return new Response(JSON.stringify({ tags: [] }), { status: 200 });
      }
      return new Response(JSON.stringify({ total: 0, summary: {}, items: [] }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    el.openRequestId = "req-1";
    document.body.appendChild(el);
    await el.updateComplete;
    await new Promise((r) => setTimeout(r, 30));
    await el.updateComplete;

    const allLogs = [...errSpy.mock.calls, ...warnSpy.mock.calls].flat().join(" ");
    expect(allLogs).not.toContain("scheduled an update");
  });

  it("BUG-85: command palette encodes draft_id & forwards draft_revision", async () => {
    const calls: Array<{ url: string; body?: string }> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push({ url, body: typeof init?.body === "string" ? init.body : undefined });
        if (url === "/api/assistant/ask") {
          return new Response(
            JSON.stringify({
              kind: "draft_proposal",
              message: "ok",
              draft_id: "d/1?x=2",
              draft_revision: 7,
              base_version: 3,
              diff: { affected_clients: [], affected_templates: [] },
            }),
            { status: 200 },
          );
        }
        if (url === "/api/routing/state") {
          return new Response(JSON.stringify({ templates: [{ id: "tpl-main", name: "Main" }] }), { status: 200 });
        }
        return new Response(JSON.stringify({ ok: true }), { status: 200 });
      }),
    );

    const cp = document.createElement("nh-command-palette") as unknown as {
      open: boolean;
      prompt: string;
      updateComplete: Promise<boolean>;
      _submitAi: () => Promise<void>;
      _simulateDraft: () => Promise<void>;
      _commitDraft: () => Promise<void>;
    };
    cp.open = true;
    document.body.appendChild(cp as unknown as HTMLElement);
    await cp.updateComplete;
    cp.prompt = "test";
    await cp._submitAi();
    await cp._simulateDraft();
    await cp._commitDraft();

    expect(calls.some((c) => c.url === "/api/routing/drafts/d%2F1%3Fx%3D2/simulate")).toBe(true);
    const commitCall = calls.find((c) => c.url === "/api/routing/drafts/d%2F1%3Fx%3D2/commit");
    expect(commitCall?.body).toContain('"draft_revision":7');
  });

  it("BUG-86, BUG-87, BUG-88: 2D studio drag cleanup, chart bounds, toast queue dismiss, dialog rebind, form cleanup, attempt cooldown", async () => {
    // BUG-86 drag cleanup & 2D vertical band
    const chain = document.createElement("div");
    const mkItem = (id: string, top: number, left: number) => {
      const wrap = document.createElement("div");
      wrap.className = "nh-studio-chain-item";
      wrap.getBoundingClientRect = () => ({ top, bottom: top + 60, left, right: left + 100, width: 100, height: 60, x: left, y: top, toJSON: () => ({}) } as DOMRect);
      const card = document.createElement("nh-leg-card");
      card.setAttribute("leg-id", id);
      const handle = document.createElement("span");
      handle.className = "nh-leg-card__handle";
      card.appendChild(handle);
      wrap.appendChild(card);
      chain.appendChild(wrap);
      return handle;
    };
    const h1 = mkItem("L1", 0, 0);
    mkItem("L2", 100, 0);
    const reorders: Array<[string, number]> = [];
    const cleanup = handleChainPointerDown({ target: h1, clientX: 10, clientY: 10, preventDefault() {} } as unknown as PointerEvent, chain, (lid, idx) => reorders.push([lid, idx]));
    expect(typeof cleanup).toBe("function");
    window.dispatchEvent(new MouseEvent("pointerup", { clientX: 80, clientY: 120 }) as unknown as PointerEvent);
    expect(reorders).toEqual([["L1", 1]]);

    // BUG-86 chart out-of-bounds idx
    const chart = document.createElement("nh-chart") as unknown as { series: any[]; _activeIdx: number | null; updateComplete: Promise<boolean> };
    chart.series = [
      { ts: 1, label: "1", requests: 1, errors: 0, cachePct: 0 },
      { ts: 2, label: "2", requests: 2, errors: 0, cachePct: 0 },
    ];
    chart._activeIdx = 5;
    document.body.appendChild(chart as unknown as HTMLElement);
    await chart.updateComplete;
    chart.series = [{ ts: 1, label: "1", requests: 1, errors: 0, cachePct: 0 }];
    await chart.updateComplete;

    // BUG-87 toast dismiss removes from pending queue when modal open
    const dlgEl = document.createElement("dialog");
    dlgEl.setAttribute("open", "");
    document.body.appendChild(dlgEl);
    const toast = document.createElement("nh-toast") as unknown as {
      push: NhToast["push"];
      dismiss: NhToast["dismiss"];
      _pendingQueue: Array<{ id: string }>;
    };
    document.body.appendChild(toast as unknown as HTMLElement);
    const tid = toast.push({ title: "Queued" });
    expect(toast._pendingQueue.some((t) => t.id === tid)).toBe(true);
    toast.dismiss(tid);
    expect(toast._pendingQueue.some((t) => t.id === tid)).toBe(false);

    // BUG-88 dialog disconnect cleanup + reconnect, attempt-list 2xx/cooldown, form-field unmount
    const dlg = document.createElement("nh-dialog") as NhDialog;
    dlg.heading = "Test";
    document.body.appendChild(dlg);
    await dlg.updateComplete;
    dlg.remove();
    document.body.appendChild(dlg);
    await dlg.updateComplete;

    const al = document.createElement("nh-attempt-list") as HTMLElement & { attempts: any[]; updateComplete: Promise<boolean> };
    al.attempts = [
      { attemptNo: 1, legId: "L1", statusCode: 200 },
      { attemptNo: 2, legId: "L2", outcome: "cooldown" },
    ];
    document.body.appendChild(al);
    await al.updateComplete;
    expect(al.textContent).toContain("Đã cứu");
    expect(al.textContent).not.toContain("Lỗi định tuyến");

    const ff = document.createElement("nh-form-field") as NhFormField;
    ff.label = "Name";
    document.body.appendChild(ff);
    await ff.updateComplete;
    ff.remove();
  });
});
