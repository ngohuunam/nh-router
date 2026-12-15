import { afterEach, describe, expect, it, vi } from "vitest";
import type { NhButton } from "../components/common/button";
import type { NhDialog } from "../components/common/dialog";
import "../components/studio/leg-card";
import type { NhLegCard } from "../components/studio/leg-card";
import "../main";
import { UI_VERSION, type NhApp } from "../main";
import "../screens/screen-clients";
import type { NhScreenClients } from "../screens/screen-clients";
import type { NhAssignCell } from "../components/clients/assign-cell";
import type { NhSelect } from "../components/common/select";
import "../screens/screen-logs";
import type { NhScreenLogs } from "../screens/screen-logs";
import "../screens/screen-providers";
import type { NhScreenProviders } from "../screens/screen-providers";
import { handleChainPointerDown } from "../screens/screen-studio-drag";
import { setActiveDraft } from "../lib/draft-store";
import { navigateTo } from "../lib/toast-bus";

function makeRect(left: number, width: number): DOMRect {
  return {
    left,
    right: left + width,
    top: 0,
    bottom: 80,
    width,
    height: 80,
    x: left,
    y: 0,
    toJSON() {
      return {};
    },
  } as DOMRect;
}

describe("UI Bug Fixes (UI-01, UI-02, UI-03, UI-09)", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    setActiveDraft(null);
    document.body.innerHTML = "";
    localStorage.clear();
    sessionStorage.clear();
  });

  describe("UI-01: Studio drag-and-drop handle, slot index, and no raw DOM mutation", () => {
    it("matches .nh-leg-card__handle, computes forward/backward slot indices accurately, and leaves DOM to Lit", async () => {
      const chainEl = document.createElement("div");
      chainEl.className = "nh-studio-chain";
      const legIds = ["L-1", "L-2", "L-3"];
      const items: HTMLElement[] = [];

      for (let i = 0; i < legIds.length; i += 1) {
        const item = document.createElement("div");
        item.className = "nh-studio-chain-item";
        const card = document.createElement("nh-leg-card") as NhLegCard;
        card.setAttribute("leg-id", legIds[i]!);
        card.legId = legIds[i]!;
        card.name = legIds[i]!;
        card.draggable = true;
        item.appendChild(card);
        chainEl.appendChild(item);
        item.getBoundingClientRect = () => makeRect(i * 100, 100);
        items.push(item);
      }
      document.body.appendChild(chainEl);
      await Promise.all(
        items.map((it) => (it.querySelector("nh-leg-card") as NhLegCard).updateComplete),
      );

      const insertSpy = vi.spyOn(chainEl, "insertBefore");
      const moveBeforeFn = vi.fn();
      (chainEl as HTMLElement & { moveBefore?: typeof moveBeforeFn }).moveBefore = moveBeforeFn;
      const onReorder = vi.fn();

      const fireDrag = (itemIdx: number, startX: number, endX: number) => {
        const handle = items[itemIdx]!.querySelector<HTMLElement>(".nh-leg-card__handle")!;
        expect(handle).not.toBeNull();
        const downEv = new Event("pointerdown", { bubbles: true, cancelable: true }) as PointerEvent;
        Object.defineProperty(downEv, "target", { value: handle });
        Object.defineProperty(downEv, "clientX", { value: startX });
        handleChainPointerDown(downEv, chainEl, onReorder);

        const moveEv = new Event("pointermove", { bubbles: true }) as PointerEvent;
        Object.defineProperty(moveEv, "clientX", { value: endX });
        window.dispatchEvent(moveEv);

        const upEv = new Event("pointerup", { bubbles: true }) as PointerEvent;
        Object.defineProperty(upEv, "clientX", { value: endX });
        window.dispatchEvent(upEv);
      };

      // Drag L-1 (idx 0) past L-3 midpoint (250) -> finalIdx 2
      fireDrag(0, 20, 280);
      expect(onReorder).toHaveBeenLastCalledWith("L-1", 2);

      // Drag L-1 (idx 0) between L-2 (mid 150) and L-3 (mid 250) -> finalIdx 1
      fireDrag(0, 20, 180);
      expect(onReorder).toHaveBeenLastCalledWith("L-1", 1);

      // Drop L-1 in its own adjacent slot (50..150) -> no-op
      const callsBefore = onReorder.mock.calls.length;
      fireDrag(0, 20, 80);
      expect(onReorder.mock.calls.length).toBe(callsBefore);

      // Backward drag L-3 (idx 2) before L-1 (mid 50) -> finalIdx 0
      fireDrag(2, 220, 20);
      expect(onReorder).toHaveBeenLastCalledWith("L-3", 0);

      // Raw DOM mutation must NOT occur
      expect(insertSpy).not.toHaveBeenCalled();
      expect(moveBeforeFn).not.toHaveBeenCalled();
    });
  });

  describe("UI-02: Logs detail attempt outcome for status_code=0 and mid-stream stream_error", () => {
    it("marks timeout (status_code=0) and stream_error (status_code=200) as error with stage badges, preserving gate_blocked", async () => {
      vi.stubGlobal("fetch", vi.fn(async (url: string) => {
        if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [] }) };
        if (url.includes("/api/logs/requests/req-err/diagnostics")) {
          return { ok: true, json: async () => ({ request_id: "req-err", diagnostics: [] }) };
        }
        if (url.includes("/api/logs/requests/req-err")) {
          return {
            ok: true,
            json: async () => ({
              request_id: "req-err",
              session_id: "s1",
              turn_id: "t1",
              timestamp: 1700000010,
              client_id: "c1",
              client_label: "zcode",
              request_type: "TEXT_TOOL",
              src_proto: "openai",
              protocol: "anthropic",
              model_id: "claude-sonnet",
              path_summary: "A-1 -> B-1 -> C-1 (gate)",
              outcome_category: "final_error",
              final_error_class: "stream_error",
              final_error_message: "Unexpected EOF",
              status_code: 502,
              latency_ms: 1500,
              input_tokens: 100,
              cached_tokens: 0,
              output_tokens: 10,
              total_tokens: 110,
              cost_vnd: 0,
              tags: [],
              attempts: [
                { attempt_no: 1, leg_id: "A-1", dst_proto: "anthropic", status_code: 0, error_class: "timeout", error_message: "ReadTimeout", latency_ms: 300000 },
                { attempt_no: 2, leg_id: "B-1", dst_proto: "anthropic", status_code: 200, error_class: "stream_error", error_message: "Unexpected EOF", latency_ms: 1200 },
                { attempt_no: 3, leg_id: "C-1", dst_proto: "anthropic", status_code: 0, attempt_kind: "gate_blocked", gate_reason: "VISION blocked", latency_ms: 1 },
              ],
            }),
          };
        }
        if (url.includes("/api/logs/requests")) {
          return {
            ok: true,
            json: async () => ({
              total: 1,
              summary: { total_requests: 1, cache_hit_pct: 0, total_cost_vnd: 0 },
              items: [{
                request_id: "req-err",
                session_id: "s1",
                turn_id: "t1",
                timestamp: 1700000010,
                client_id: "c1",
                client_label: "zcode",
                request_type: "TEXT_TOOL",
                model_id: "claude-sonnet",
                path_summary: "A-1 -> B-1",
                outcome_category: "final_error",
                status_code: 502,
                latency_ms: 1500,
                input_tokens: 100,
                cached_tokens: 0,
                output_tokens: 10,
                total_tokens: 110,
                cost_vnd: 0,
                final_error_message: "Unexpected EOF",
                tags: [],
              }],
            }),
          };
        }
        return { ok: true, json: async () => ({ ok: true }) };
      }));

      const el = document.createElement("nh-screen-logs") as NhScreenLogs;
      document.body.appendChild(el);
      await vi.waitFor(() => {
        expect(el.querySelectorAll("nh-table tbody tr").length).toBe(1);
      });

      el.querySelector<HTMLTableRowElement>("nh-table tbody tr")!.click();
      await vi.waitFor(() => {
        const items = el.querySelectorAll("#logs-detail-dlg nh-attempt-list .nh-attempt-list__item");
        expect(items.length).toBe(3);

        // Attempt 1: status_code=0, timeout -> error item + Upstream Timeout stage badge, NO green ok
        expect(items[0]!.classList.contains("nh-attempt-list__item--error")).toBe(true);
        expect(items[0]!.querySelector(".nh-badge--success")).toBeNull();
        expect(items[0]!.textContent).toContain("Upstream Timeout");

        // Attempt 2: status_code=200, stream_error -> error item + stream stage badge + error HTTP badge (EX-01)
        expect(items[1]!.classList.contains("nh-attempt-list__item--error")).toBe(true);
        expect(items[1]!.textContent).toContain("Đứt luồng SSE");
        expect(items[1]!.querySelector(".nh-badge--success")).toBeNull();
        expect(items[1]!.querySelector(".nh-badge--error")).not.toBeNull();

        // Attempt 3: gate_blocked preserved as neutral
        expect(items[2]!.querySelector(".nh-badge--neutral")).not.toBeNull();
        expect(items[2]!.querySelector(".nh-badge--success")).toBeNull();
      });
    });
  });

  describe("UI-03: Dashboard -> Logs deep-link navigation (logView, openRequestId, openTurnKey)", () => {
    it("opens request detail from Dashboard live row, expands turn from turn row, and reacts to prop updates while mounted", async () => {
      vi.stubGlobal("EventSource", class {
        addEventListener() {}
        close() {}
      });
      const fetchedUrls: string[] = [];
      vi.stubGlobal("fetch", vi.fn(async (url: string) => {
        fetchedUrls.push(url);
        if (url.includes("/health")) return { ok: true, json: async () => ({ version: UI_VERSION, routing_version: 3 }) };
        if (url.includes("/api/dashboard/metrics")) {
          return {
            ok: true,
            json: async () => ({
              kpis: {
                cache_hit: { hit_rate_pct: 50, cached_tokens: 500, saved_vnd: 100, total_requests: 2, total_tokens: 1000, live_rpm: 1, live_tpm: 100 },
                cost_today: { actual_cost_vnd: 300, no_cache_cost_vnd: 400, cost_per_1m_tokens_vnd: 1000, cost_per_req_vnd: 150 },
                errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, gate_blocked: 0, error_rate_pct: 0 },
                cost_per_turn: { avg_cost_per_turn_vnd: 300, total_turns: 1, max_turn_cost_vnd: 300 },
              },
              token_summary: { input: 500, output: 500, cache_read: 500 },
              live_activity: {
                requests: [{
                  request_id: "r1", timestamp: 1700000000, client_label: "Cursor", path_summary: "A-1",
                  request_type: "TEXT_TOOL", outcome_category: "success", status_code: 200,
                  latency_ms: 210, cost_vnd: 300, input_tokens: 500, cached_tokens: 250, output_tokens: 200,
                }],
                turns: [{
                  session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1",
                  client_label: "Cursor", request_count: 1, total_tokens: 700, cost_vnd: 300,
                  turn_status: "ok", recovered_count: 0,
                }],
              },
              by_client: [], by_type: [], by_provider: [], top_legs: [], chart_series: [], recent_versions: [],
            }),
          };
        }
        if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [] }) };
        if (url.includes("/api/logs/turns/s1/t1/requests")) {
          return {
            ok: true,
            json: async () => ({
              turn_totals: { cnt: 1 },
              items: [{
                request_id: "r1", session_id: "s1", turn_id: "t1", timestamp: 1700000000,
                client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet-4",
                path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 210,
                input_tokens: 500, cached_tokens: 250, output_tokens: 200, total_tokens: 700, cost_vnd: 300, cache_pct: 50,
              }],
            }),
          };
        }
        if (url.includes("/api/logs/turns")) {
          return {
            ok: true,
            json: async () => ({
              total: 1,
              summary: { avg_cache_pct: 50, avg_cost_per_turn_vnd: 300 },
              items: [{
                session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1",
                client_label: "Cursor", request_count: 1, input_tokens: 500, cached_tokens: 250,
                output_tokens: 200, total_tokens: 700, latency_ms: 210, cost_vnd: 300, cache_pct: 50,
                turn_status: "ok", recovered_count: 0, tags: [],
              }],
            }),
          };
        }
        if (url.includes("/api/logs/requests/r1/diagnostics") || url.includes("/api/logs/requests/r2/diagnostics")) {
          return { ok: true, json: async () => ({ request_id: "r1", diagnostics: [] }) };
        }
        if (url.includes("/api/logs/requests/r1")) {
          return {
            ok: true,
            json: async () => ({
              request_id: "r1", session_id: "s1", turn_id: "t1", timestamp: 1700000000,
              client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet-4",
              path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 210,
              input_tokens: 500, cached_tokens: 250, output_tokens: 200, total_tokens: 700, cost_vnd: 300, attempts: [], tags: [],
            }),
          };
        }
        if (url.includes("/api/logs/requests/r2")) {
          return {
            ok: true,
            json: async () => ({
              request_id: "r2", session_id: "s1", turn_id: "t2", timestamp: 1700000020,
              client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet-4",
              path_summary: "B-2", outcome_category: "final_error", status_code: 502, latency_ms: 400,
              input_tokens: 100, cached_tokens: 0, output_tokens: 0, total_tokens: 100, cost_vnd: 0, attempts: [], tags: [],
            }),
          };
        }
        if (url.includes("/api/logs/requests")) {
          return {
            ok: true,
            json: async () => ({
              total: 1,
              summary: { cache_hit_pct: 50, total_cost_vnd: 300 },
              items: [{
                request_id: "r1", session_id: "s1", turn_id: "t1", timestamp: 1700000000,
                client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet-4",
                path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 210,
                input_tokens: 500, cached_tokens: 250, output_tokens: 200, total_tokens: 700, cost_vnd: 300, cache_pct: 50, final_error_message: "", tags: [],
              }],
            }),
          };
        }
        return { ok: true, json: async () => ({ ok: true }) };
      }));

      const app = document.createElement("nh-app") as NhApp;
      document.body.appendChild(app);
      await vi.waitFor(() => {
        expect(app.querySelector(".nh-live-row")).not.toBeNull();
      });

      // 1. Click Dashboard live request row -> navigates to Logs requests view and opens #logs-detail-dlg for r1
      app.querySelector<HTMLElement>(".nh-live-row")!.click();
      await vi.waitFor(() => {
        const dlg = app.querySelector<NhDialog>("nh-screen-logs #logs-detail-dlg");
        expect(dlg?.querySelector("dialog")?.hasAttribute("open")).toBe(true);
        expect(dlg?.textContent).toContain("r1");
      });

      // Close dialog and ensure it stays closed if app re-renders
      app.querySelector<NhDialog>("nh-screen-logs #logs-detail-dlg")?.close();
      window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "request_logged", data: {} } }));
      await app.updateComplete;
      expect(app.querySelector("nh-screen-logs #logs-detail-dlg dialog")?.hasAttribute("open")).toBe(false);

      // 2. Navigate to Dashboard, click live turn row -> navigates to Logs turns view and expands s1::t1
      navigateTo({ tab: "dashboard" });
      await vi.waitFor(() => {
        expect(app.querySelector(".nh-turn-live-row")).not.toBeNull();
      });
      app.querySelector<HTMLElement>(".nh-turn-live-row")!.click();
      await vi.waitFor(() => {
        const turnRow = app.querySelector<HTMLElement & { expanded: boolean }>("nh-screen-logs nh-turn-row");
        expect(turnRow).not.toBeNull();
        expect(turnRow!.expanded).toBe(true);
        expect(turnRow!.querySelectorAll(".nh-turn-row__child-btn").length).toBe(1);
      });

      // 3. While Logs stays mounted, navigate with new legId/filter/logView/openRequestId
      navigateTo({ tab: "logs", logView: "requests", legId: "B-2", logFilter: { outcome: "final_error" }, openRequestId: "r2" });
      await vi.waitFor(() => {
        expect(fetchedUrls.some((u) => u.includes("/api/logs/requests?") && u.includes("leg_id=B-2") && u.includes("outcome=final_error"))).toBe(true);
        const dlg = app.querySelector<NhDialog>("nh-screen-logs #logs-detail-dlg");
        expect(dlg?.querySelector("dialog")?.hasAttribute("open")).toBe(true);
        expect(dlg?.textContent).toContain("r2");
      });
    });
  });

  describe("UI-09: Plaintext API key clearing on copy, 30s auto-mask, and manual hide", () => {
    it("never retains plaintext in .sr-only after copy, clears .sr-only on auto-mask/manual hide, and re-audits reveal", async () => {
      vi.useFakeTimers();
      const writeText = vi.fn().mockResolvedValue(undefined);
      Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

      let revealCalls = 0;
      vi.stubGlobal("fetch", vi.fn(async (url: string) => {
        if (url.includes("/api/routing/catalog")) {
          return {
            ok: true,
            json: async () => ({
              providers: [{ id: "p1", name: "Anthropic", prefix: "A", base_url: "https://api.anthropic.com", protocol: "anthropic", auth_mode: "api_key", billing_mode: "topup", status: "active" }],
              legs: [{
                id: "A-1", provider_id: "p1", name: "Sonnet", model_id: "claude-sonnet-4", enabled: true,
                max_context: 200000, allow_context_up_to: 200000,
                credentials: [{ id: "k1", cred_type: "api_key", label: "Key #1", masked_value: "sk-••11", status: "active" }],
              }],
            }),
          };
        }
        if (url.includes("/api/keys/k1/reveal")) {
          revealCalls += 1;
          return { ok: true, json: async () => ({ secret: "sk-live-secret-999" }) };
        }
        return { ok: true, json: async () => ({ ok: true }) };
      }));

      const el = document.createElement("nh-screen-providers") as NhScreenProviders;
      document.body.appendChild(el);
      await vi.waitFor(() => {
        expect(el.querySelector("nh-masked-secret")).not.toBeNull();
      });

      const ms = el.querySelector("nh-masked-secret")!;
      const srSpan = () => ms.querySelector(".sr-only:not([role='status'])")?.textContent ?? "";

      // 1. Copy while masked -> fetches reveal once, copies to clipboard, does NOT retain plaintext in .sr-only
      ms.querySelector<HTMLButtonElement>(".nh-masked-secret__copy-btn")!.click();
      await vi.waitFor(() => {
        expect(revealCalls).toBe(1);
        expect(writeText).toHaveBeenCalledWith("sk-live-secret-999");
      });
      await el.updateComplete;
      expect(srSpan()).toBe("");

      // 2. Reveal with confirm -> hits server reveal (count=2), shows plaintext, then 30s auto-mask clears .sr-only
      const confirmReveal = async () => {
        ms.querySelector<HTMLButtonElement>(".nh-masked-secret__toggle-btn")!.click();
        const dlg = ms.querySelector<NhDialog>("nh-dialog")!;
        await dlg.updateComplete;
        const buttons = Array.from(dlg.querySelectorAll<NhButton>("nh-button"));
        await Promise.all(buttons.map((b) => b.updateComplete));
        buttons.find((b) => b.label.includes("Hiện"))!.querySelector("button")!.click();
      };

      await confirmReveal();
      await vi.waitFor(() => {
        expect(revealCalls).toBe(2);
        expect(srSpan()).toBe("");
        expect(ms.querySelector(".nh-masked-secret__code")?.textContent?.trim()).toBe("sk-live-secret-999");
      });

      vi.advanceTimersByTime(30000);
      await el.updateComplete;
      await vi.waitFor(() => {
        expect(srSpan()).toBe("");
        expect(ms.querySelector(".nh-masked-secret__code")?.textContent?.trim()).toContain("sk-••11");
      });

      // 3. Re-reveal after auto-mask MUST hit POST /api/keys/k1/reveal again (count=3)
      await confirmReveal();
      await vi.waitFor(() => {
        expect(revealCalls).toBe(3);
        expect(srSpan()).toBe("");
        expect(ms.querySelector(".nh-masked-secret__code")?.textContent?.trim()).toBe("sk-live-secret-999");
      });

      // 4. Manual hide ("Ẩn") also clears .sr-only immediately and forces next reveal to hit server (count=4)
      ms.querySelector<HTMLButtonElement>(".nh-masked-secret__toggle-btn")!.click();
      await el.updateComplete;
      await (ms as HTMLElement & { updateComplete: Promise<boolean> }).updateComplete;
      expect(srSpan()).toBe("");

      await confirmReveal();
      await vi.waitFor(() => {
        expect(revealCalls).toBe(4);
      });
    });
  });

  describe("UI-05 (REM-22): Logs sequence guard, single reset fetch, and turnChildren SSE refresh", () => {
    it("ignores slow stale requests response/rejection when switching to turns view", async () => {
      let resolveStale!: (v: unknown) => void;
      let rejectStale!: (e: Error) => void;
      let reqCall = 0;

      vi.stubGlobal("fetch", vi.fn((url: string) => {
        if (url.includes("/api/logs/tags")) return Promise.resolve({ ok: true, json: async () => ({ tags: [] }) });
        if (url.includes("/api/logs/requests")) {
          reqCall += 1;
          if (reqCall === 1) {
            return new Promise((res) => { resolveStale = res; });
          }
          return new Promise((_, rej) => { rejectStale = rej; });
        }
        if (url.includes("/api/logs/turns")) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              total: 1,
              summary: { total_turns: 1, avg_cache_pct: 55, avg_cost_per_turn_vnd: 500 },
              items: [{
                session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1", client_label: "Cursor",
                request_count: 1, input_tokens: 100, cached_tokens: 55, output_tokens: 45, total_tokens: 145,
                latency_ms: 100, cost_vnd: 500, cache_pct: 55, turn_status: "ok", recovered_count: 0, tags: [],
              }],
            }),
          });
        }
        return Promise.resolve({ ok: true, json: async () => ({ ok: true }) });
      }));

      const el = document.createElement("nh-screen-logs") as NhScreenLogs;
      document.body.appendChild(el);
      await el.updateComplete;

      // Switch to turns while initial /api/logs/requests is still pending
      const radios = el.querySelectorAll<HTMLElement>('nh-segmented [role="radio"]');
      radios[1]!.click();
      await vi.waitFor(() => {
        expect(el.textContent).toContain("55,0%");
        expect(el.querySelector("nh-turn-row")).not.toBeNull();
      });

      // Resolve stale requests response with total=99 -> MUST be ignored
      resolveStale({
        ok: true,
        json: async () => ({
          total: 99,
          summary: { cache_hit_pct: 0, total_cost_vnd: 99999 },
          items: [],
        }),
      });
      await Promise.resolve();
      await Promise.resolve();
      await el.updateComplete;

      expect(el.querySelector(".nh-page-subtitle")?.textContent).toContain("Tổng 1 lượt");
      expect(el.querySelector(".nh-page-subtitle")?.textContent).toContain("55,0%");
      expect(el.querySelector("nh-loading[variant='error']")).toBeNull();

      // Switch back to requests (call #2 stays pending), immediately switch to turns, then reject stale call #2 -> error ignored
      radios[0]!.click();
      await el.updateComplete;
      radios[1]!.click();
      await vi.waitFor(() => {
        expect(el.querySelector("nh-turn-row")).not.toBeNull();
      });
      rejectStale(new Error("Stale failure"));
      await Promise.resolve();
      await Promise.resolve();
      await el.updateComplete;
      expect(el.querySelector("nh-loading[variant='error']")).toBeNull();
      expect(el.querySelector("nh-loading[variant='skeleton']")).toBeNull();
    });

    it("fetches only once on quick-filter reset", async () => {
      const requestUrls: string[] = [];
      vi.stubGlobal("fetch", vi.fn(async (url: string) => {
        if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [] }) };
        if (url.includes("/api/logs/requests")) {
          requestUrls.push(url);
          return { ok: true, json: async () => ({ total: 0, summary: {}, items: [] }) };
        }
        return { ok: true, json: async () => ({ ok: true }) };
      }));

      const el = document.createElement("nh-screen-logs") as NhScreenLogs;
      document.body.appendChild(el);
      await vi.waitFor(() => {
        expect(requestUrls.length).toBe(1);
        expect(el.querySelectorAll(".nh-quick-filter__chip").length).toBeGreaterThan(0);
      });

      const chips = Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-quick-filter__chip"));
      const recoveredChip = chips.find((c) => c.textContent?.includes("Đã cứu"))!;
      recoveredChip.click();
      await vi.waitFor(() => {
        expect(requestUrls.length).toBe(2);
      });

      requestUrls.length = 0;
      const resetBtn = el.querySelector<HTMLButtonElement>(".nh-quick-filter__reset")!;
      expect(resetBtn).not.toBeNull();
      resetBtn.click();
      await vi.waitFor(() => {
        expect(requestUrls.length).toBe(1);
      });
      await new Promise((r) => setTimeout(r, 20));
      expect(requestUrls).toHaveLength(1);
      expect(requestUrls[0]).not.toContain("outcome=");
    });

    it("refreshes expanded turnChildren on legacy flat request_logged SSE via API and invalidates collapsed turns", async () => {
      let childCount = 1;
      const childUrls: string[] = [];
      const makeChild = (idx: number) => ({
        request_id: `req-${idx}`, session_id: "s1", turn_id: "t1", timestamp: 1700000000 + idx,
        client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet",
        path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 100,
        input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150, cost_vnd: 10,
      });

      vi.stubGlobal("fetch", vi.fn(async (url: string) => {
        if (url.includes("/api/logs/tags")) return { ok: true, json: async () => ({ tags: [] }) };
        if (url.includes("/api/logs/turns/s1/t1/requests") || url.includes("/api/logs/turns/s2/t2/requests")) {
          childUrls.push(url);
          const items = Array.from({ length: childCount }, (_, i) => makeChild(i + 1));
          return { ok: true, json: async () => ({ turn_totals: { cnt: childCount }, items }) };
        }
        if (url.includes("/api/logs/turns")) {
          return {
            ok: true,
            json: async () => ({
              total: 2,
              summary: { total_turns: 2, avg_cache_pct: 0, avg_cost_per_turn_vnd: 10 },
              items: [
                { session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1", client_label: "Cursor", request_count: childCount, input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150, latency_ms: 100, cost_vnd: 10, cache_pct: 0, turn_status: "ok", recovered_count: 0, tags: [] },
                { session_id: "s2", turn_id: "t2", started_at: 1700000010, client_id: "c1", client_label: "Cursor", request_count: childCount, input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150, latency_ms: 100, cost_vnd: 10, cache_pct: 0, turn_status: "ok", recovered_count: 0, tags: [] },
              ],
            }),
          };
        }
        return { ok: true, json: async () => ({ total: 0, summary: {}, items: [] }) };
      }));

      const el = document.createElement("nh-screen-logs") as NhScreenLogs;
      el.initialView = "turns";
      document.body.appendChild(el);
      await vi.waitFor(() => {
        expect(el.querySelectorAll("nh-turn-row").length).toBe(2);
      });

      const turnRows = () => Array.from(el.querySelectorAll<HTMLElement & { expanded: boolean }>("nh-turn-row"));
      // Expand s1::t1 (remains open) and expand+collapse s2::t2
      turnRows()[0]!.dispatchEvent(new CustomEvent("nh-turn-toggle", { detail: { expanded: true }, bubbles: true }));
      turnRows()[1]!.dispatchEvent(new CustomEvent("nh-turn-toggle", { detail: { expanded: true }, bubbles: true }));
      await vi.waitFor(() => {
        expect(turnRows()[0]!.querySelectorAll(".nh-turn-row__child-btn").length).toBe(1);
        expect(turnRows()[1]!.querySelectorAll(".nh-turn-row__child-btn").length).toBe(1);
      });
      turnRows()[1]!.dispatchEvent(new CustomEvent("nh-turn-toggle", { detail: { expanded: false }, bubbles: true }));
      await el.updateComplete;

      // Update mock to 2 children and emit SSE request_logged
      childCount = 2;
      childUrls.length = 0;
      window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "request_logged", data: {} } }));
      await vi.waitFor(() => {
        expect(childUrls.some((u) => u.includes("/s1/t1/requests"))).toBe(true);
        expect(turnRows()[0]!.querySelectorAll(".nh-turn-row__child-btn").length).toBe(2);
      });
      // Collapsed s2::t2 should not have been fetched while collapsed
      expect(childUrls.some((u) => u.includes("/s2/t2/requests"))).toBe(false);

      // Re-expand s2::t2 -> MUST fetch fresh 2 children instead of serving stale 1-child cache
      turnRows()[1]!.dispatchEvent(new CustomEvent("nh-turn-toggle", { detail: { expanded: true }, bubbles: true }));
      await vi.waitFor(() => {
        expect(childUrls.some((u) => u.includes("/s2/t2/requests"))).toBe(true);
        expect(turnRows()[1]!.querySelectorAll(".nh-turn-row__child-btn").length).toBe(2);
      });
    });

    it("ignores stale offset > 0 _loadTurnChildren resolution overtaken by legacy flat request_logged SSE offset=0", async () => {
      let currentTotal = 11;
      let resolveOffset10!: (v: unknown) => void;
      const makeChild = (id: string, idx: number) => ({
        request_id: id, session_id: "s1", turn_id: "t1", timestamp: 1700000000 + idx,
        client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet",
        path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 100,
        input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150, cost_vnd: 10,
      });

      vi.stubGlobal("fetch", vi.fn((url: string) => {
        if (url.includes("/api/logs/tags")) return Promise.resolve({ ok: true, json: async () => ({ tags: [] }) });
        if (url.includes("/api/logs/turns/s1/t1/requests")) {
          if (url.includes("offset=10")) {
            return new Promise((res) => { resolveOffset10 = res; });
          }
          if (currentTotal === 11) {
            const items = Array.from({ length: 10 }, (_, i) => makeChild(`req-${11 - i}`, 11 - i));
            return Promise.resolve({ ok: true, json: async () => ({ turn_totals: { cnt: 11 }, items }) });
          }
          const items = Array.from({ length: 10 }, (_, i) => makeChild(`sse-${12 - i}`, 12 - i));
          return Promise.resolve({ ok: true, json: async () => ({ turn_totals: { cnt: 12 }, items }) });
        }
        if (url.includes("/api/logs/turns")) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              total: 1,
              summary: { total_turns: 1, avg_cache_pct: 0, avg_cost_per_turn_vnd: 10 },
              items: [{
                session_id: "s1", turn_id: "t1", started_at: 1700000000, client_id: "c1", client_label: "Cursor",
                request_count: currentTotal, input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150,
                latency_ms: 100, cost_vnd: 10, cache_pct: 0, turn_status: "ok", recovered_count: 0, tags: [],
              }],
            }),
          });
        }
        return Promise.resolve({ ok: true, json: async () => ({ total: 0, summary: {}, items: [] }) });
      }));

      const el = document.createElement("nh-screen-logs") as NhScreenLogs;
      el.initialView = "turns";
      document.body.appendChild(el);
      await vi.waitFor(() => {
        expect(el.querySelector("nh-turn-row")).not.toBeNull();
      });

      const turnRow = el.querySelector("nh-turn-row")!;
      turnRow.dispatchEvent(new CustomEvent("nh-turn-toggle", { detail: { expanded: true }, bubbles: true }));
      await vi.waitFor(() => {
        expect(el.querySelectorAll(".nh-turn-row__child-btn").length).toBe(10);
        expect(el.querySelector(".nh-turn-row__more nh-button button")).not.toBeNull();
      });

      // Click "Hiện thêm 10" -> offset=10 stays pending
      el.querySelector<HTMLButtonElement>(".nh-turn-row__more nh-button button")!.click();
      await vi.waitFor(() => {
        expect(resolveOffset10).toBeTypeOf("function");
      });

      // SSE request_logged arrives and offset=0 resolves first with cnt=12
      currentTotal = 12;
      window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "request_logged", data: {} } }));
      const logsState = el as unknown as {
        turnChildren: Record<string, { items: Array<{ id: string }>; total: number; loading: boolean }>;
      };
      await vi.waitFor(() => {
        expect(logsState.turnChildren["s1::t1"]?.total).toBe(12);
        expect(logsState.turnChildren["s1::t1"]?.items[0]?.id).toBe("sse-12");
        expect(el.querySelector("nh-turn-row")?.getAttribute("total-child-count")).toBe("12");
      });

      // Now stale offset=10 resolves with cnt=11 -> MUST be ignored
      resolveOffset10({
        ok: true,
        json: async () => ({ turn_totals: { cnt: 11 }, items: [makeChild("stale-1", 1)] }),
      });
      await Promise.resolve();
      await Promise.resolve();
      await el.updateComplete;

      expect(logsState.turnChildren["s1::t1"]?.total).toBe(12);
      expect(el.querySelector("nh-turn-row")?.getAttribute("total-child-count")).toBe("12");
      expect(logsState.turnChildren["s1::t1"]?.items.map((x) => x.id)).toEqual(
        Array.from({ length: 10 }, (_, i) => `sse-${12 - i}`),
      );
    });

    it("ignores in-flight _loadTurnChildren completion after switching viewMode to requests", async () => {
      let resolveChild!: (v: unknown) => void;
      vi.stubGlobal("fetch", vi.fn((url: string) => {
        if (url.includes("/api/logs/tags")) return Promise.resolve({ ok: true, json: async () => ({ tags: [] }) });
        if (url.includes("/api/logs/turns/s1/t1/requests")) {
          return new Promise((res) => { resolveChild = res; });
        }
        if (url.includes("/api/logs/turns")) {
          return Promise.resolve({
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
          });
        }
        return Promise.resolve({ ok: true, json: async () => ({ total: 0, summary: {}, items: [] }) });
      }));

      const el = document.createElement("nh-screen-logs") as NhScreenLogs;
      el.initialView = "turns";
      document.body.appendChild(el);
      await vi.waitFor(() => {
        expect(el.querySelector("nh-turn-row")).not.toBeNull();
      });

      // Expand turn s1::t1 while /requests stays pending
      el.querySelector<HTMLButtonElement>(".nh-turn-row__toggle")!.click();
      await vi.waitFor(() => {
        expect(resolveChild).toBeTypeOf("function");
      });

      // Switch viewMode to "requests" before child request completes
      const radios = el.querySelectorAll<HTMLElement>('nh-segmented [role="radio"]');
      radios[0]!.click();
      await vi.waitFor(() => {
        expect(el.querySelector("nh-turn-row")).toBeNull();
        expect(el.querySelector("nh-empty-state")).not.toBeNull();
      });

      // Resolve stale turn-children request -> turnChildren["s1::t1"] must remain undefined
      resolveChild({
        ok: true,
        json: async () => ({
          turn_totals: { cnt: 1 },
          items: [{
            request_id: "stale-r1", session_id: "s1", turn_id: "t1", timestamp: 1700000001,
            client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", model_id: "claude-sonnet",
            path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 100,
            input_tokens: 100, cached_tokens: 0, output_tokens: 50, total_tokens: 150, cost_vnd: 10,
          }],
        }),
      });
      await Promise.resolve();
      await Promise.resolve();
      await el.updateComplete;

      const logsState = el as unknown as { turnChildren: Record<string, unknown> };
      expect(logsState.turnChildren["s1::t1"]).toBeUndefined();
    });
  });

  describe("UI-08 (REM-25): Clients dropdown reverts DOM value on _stageAssign error", () => {
    it("reverts TEXT_TOOL and VISION dropdowns to effective slot template when ops returns 409", async () => {
      vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/api/clients")) {
          return {
            ok: true,
            json: async () => ({
              clients: [
                { id: "c1", name: "Cursor", token: "tok-1", token_masked: "nhc_••1", enabled: true, is_internal: false, assignments: { TEXT_TOOL: "tpl-std", VISION: null } },
              ],
            }),
          };
        }
        if (url.includes("/api/routing/state")) {
          return {
            ok: true,
            json: async () => ({
              version: 2,
              templates: [
                { id: "tpl-std", name: "Chuẩn", sort_order: 0, leg_ids: ["A-1"] },
                { id: "tpl-2", name: "Nhanh", sort_order: 1, leg_ids: ["A-1"] },
              ],
            }),
          };
        }
        if (url.includes("/api/routing/catalog")) {
          return { ok: true, json: async () => ({ providers: [], legs: [] }) };
        }
        if (url.endsWith("/api/routing/drafts") && init?.method === "POST") {
          return {
            ok: true,
            json: async () => ({
              draft_id: "dr-c1",
              base_version: 2,
              draft_revision: 1,
              state: {
                templates: [
                  { id: "tpl-std", name: "Chuẩn", sort_order: 0, leg_ids: ["A-1"] },
                  { id: "tpl-2", name: "Nhanh", sort_order: 1, leg_ids: ["A-1"] },
                ],
                leg_overrides: {},
                client_assignments: {},
              },
            }),
          };
        }
        if (url.includes("/ops")) {
          return {
            ok: false,
            status: 409,
            statusText: "Conflict",
            json: async () => ({ detail: "Version conflict" }),
          };
        }
        return { ok: true, json: async () => ({ ok: true }) };
      }));

      const el = document.createElement("nh-screen-clients") as NhScreenClients;
      document.body.appendChild(el);
      await vi.waitFor(() => {
        expect(el.querySelectorAll("nh-assign-cell").length).toBe(4);
      });

      const cells = Array.from(el.querySelectorAll<NhAssignCell>("nh-assign-cell"));
      const textCell = cells.find((c) => c.requestType === "TEXT_TOOL")!;
      const textNhSel = textCell.querySelector<NhSelect>("nh-select")!;
      const textSel = textCell.querySelector<HTMLSelectElement>("select")!;
      expect(textSel.value).toBe("tpl-std");

      // Change TEXT_TOOL to tpl-2 -> ops 409 -> must revert to tpl-std
      textSel.value = "tpl-2";
      textSel.dispatchEvent(new Event("change", { bubbles: true }));
      await vi.waitFor(() => {
        expect(textCell.value).toBe("tpl-std");
        expect(textNhSel.value).toBe("tpl-std");
        expect(textSel.value).toBe("tpl-std");
      });

      // Change optional VISION ("") to tpl-2 -> ops 409 -> must revert to ""
      const visionCell = cells.find((c) => c.requestType === "VISION")!;
      const visionNhSel = visionCell.querySelector<NhSelect>("nh-select")!;
      const visionSel = visionCell.querySelector<HTMLSelectElement>("select")!;
      expect(visionSel.value).toBe("");
      visionSel.value = "tpl-2";
      visionSel.dispatchEvent(new Event("change", { bubbles: true }));
      await vi.waitFor(() => {
        expect(visionCell.value).toBe("");
        expect(visionNhSel.value).toBe("");
        expect(visionSel.value).toBe("");
      });
    });
  });
});
