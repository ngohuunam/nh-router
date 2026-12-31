import { afterEach, describe, expect, it, vi } from "vitest";
import { render } from "lit";
import { renderWireTracePanel } from "../screens/screen-logs-views";
import { renderStudioDialogs } from "../screens/screen-studio-dialogs";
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
import { setActiveDraft } from "../lib/draft-store";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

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
          live_activity: {
            requests: [{
              request_id: "r1", timestamp: 1700000000, client_label: "Cursor", path_summary: "A-1",
              request_type: "TEXT_TOOL", src_proto: "openai", protocol: "gemini_v1beta",
              outcome_category: "success", status_code: 200,
              latency_ms: 1200, cost_vnd: 1240, input_tokens: 1000, cached_tokens: 500, output_tokens: 200,
            }],
            turns: [
              {
                session_id: "s1", turn_id: "128", started_at: 1700000000, client_id: "c1",
                client_label: "Cursor", request_count: 3, total_tokens: 12000, cost_vnd: 1250,
                turn_status: "ok", recovered_count: 1,
              },
              {
                session_id: "s2", turn_id: "single_req-4852a071b0a2462e976696446aa81d61", started_at: 1700000010,
                client_id: "c2", client_label: "telegram-auto-translate", request_count: 1,
                total_tokens: 253, cost_vnd: 0, turn_status: "error", recovered_count: 0,
              },
            ],
          },
          by_client: [{ client_id: "c1", client_label: "Cursor", requests: 40, cost_vnd: 25000, share_pct: 100 }],
          by_type: [{ request_type: "TEXT_TOOL", requests: 40, share_pct: 100, success_rate_pct: 97.5, cache_hit_pct: 48 }],
          by_provider: [{ id: "p1", name: "Anthropic", status: "active", billing_mode: "topup", cost_vnd: 25000, last_balance_vnd: 80000 }],
          top_legs: [{ leg_id: "A-1", requests: 40, errors: 1, error_rate_pct: 2.5, cache_hit_pct: 48, cost_vnd: 25000 }],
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
    if (url.includes("/api/logs/requests/req-1/diagnostics")) {
      return { ok: true, json: async () => ({ request_id: "req-1", diagnostics: [] }) };
    }
    if (url.includes("/api/logs/requests/req-1")) {
      return {
        ok: true,
        json: async () => ({
          request_id: "req-1", session_id: "s1", turn_id: "t1", timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", src_proto: "openai", protocol: "gemini_v1beta", model_id: "claude-sonnet-4", path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 210, total_tokens: 1200, cost_vnd: 300, tags: [{ tag: "bug-502" }], attempts: [{ attempt_no: 1, leg_id: "A-1", dst_proto: "gemini_v1beta", status_code: 200, latency_ms: 210 }],
        }),
      };
    }
    if (url.includes("/api/logs/requests")) {
      return {
        ok: true,
        json: async () => ({
          total: 1,
          summary: { total_requests: 1, error_rate_pct: 0, p95_latency_ms: 210, total_cost_vnd: 300, cache_hit_pct: 40 },
          items: [{ request_id: "req-1", session_id: "s1", turn_id: "t1", timestamp: 1700000000, client_id: "c1", client_label: "Cursor", request_type: "TEXT_TOOL", src_proto: "openai", protocol: "gemini_v1beta", model_id: "claude-sonnet-4", path_summary: "A-1", outcome_category: "success", status_code: 200, latency_ms: 210, input_tokens: 600, cached_tokens: 400, output_tokens: 200, total_tokens: 1200, cost_vnd: 300, cache_pct: 40, final_error_message: "", tags: [{ tag: "bug-502" }] }],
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
    setActiveDraft(null);
    document.body.innerHTML = "";
    localStorage.clear();
    sessionStorage.clear();
    resetWorkspaceConfigForTests();
  });

  it("renders Dashboard with KPIs, chart, attention alerts, and live rows", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-dashboard") as NhScreenDashboard;
    document.body.appendChild(el);
    await vi.waitFor(async () => {
      expect(el.textContent).toContain("CACHE HIT 24H");
      expect(el.textContent).toContain("48%");
      expect(el.textContent).toContain("Hoạt động trực tiếp");
      expect(el.textContent).toContain("REQUEST MỚI NHẤT");
      expect(el.textContent).toContain("LƯỢT PROMPT MỚI NHẤT");
      expect(el.textContent).toContain("Tạm dừng");
      expect(el.textContent).toContain("Theo dây");
      expect(el.textContent).toContain("Top leg");
      expect(el.textContent).toContain("Mở trong Routing Studio →");
      expect(el.querySelector("nh-chart")).not.toBeNull();
      const liveHead = el.querySelector(".nh-live-req-head");
      const liveRow = el.querySelector(".nh-live-row");
      expect(liveHead).not.toBeNull();
      expect(liveHead?.children.length).toBe(12);
      expect(liveRow).not.toBeNull();
      expect(liveRow?.children.length).toBe(12);
      expect(liveRow?.querySelector(".nh-ts-stack")).toBeNull();
      expect(liveRow?.querySelector(".nh-ts-inline")?.getAttribute("title")).toMatch(/\d{2}\/\d{2}\/\d{4}/);
      expect(liveRow?.querySelector(".nh-tok-in")).not.toBeNull();
      expect(liveRow?.querySelector(".nh-tok-out")).not.toBeNull();
      expect(liveRow?.querySelector(".nh-tok-cache")).not.toBeNull();
      expect(el.querySelector(".nh-turn-live-row")).not.toBeNull();
      expect(el.querySelector(".nh-turn-live-row .nh-turn-live-meta")).toBeNull();
      expect(el.querySelector(".nh-turn-live-row .nh-ts-inline")?.getAttribute("title")).toMatch(/\d{2}\/\d{2}\/\d{4}/);
      expect(el.textContent).toContain("Lượt 128");
      expect(el.textContent).toContain("Lượt đơn #a81d61");
      expect(el.textContent).toContain("OAI→GEM");
      expect(el.textContent).toContain("telegr…late");
    });
  });

  it("renders Studio with template lane, leg cards, and Inspector", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-leg-card")).not.toBeNull();
    });
    el.querySelector("nh-leg-card")!.dispatchEvent(new CustomEvent("nh-leg-select"));
    await el.updateComplete;
    await vi.waitFor(() => {
      const inspText = el.querySelector(".nh-studio-inspector")?.textContent || "";
      expect(inspText).toContain("Claude Sonnet");
      expect(inspText).toContain("A-1");
      expect(inspText).toContain("Sửa ở Providers →");
      expect(inspText).not.toContain("Cổng context tối đa");
    });
  });

  it("renders Providers with topup card, collapsible legs, and masked key", async () => {
    const fetchMock = mockScreenFetch();
    vi.stubGlobal("fetch", fetchMock);
    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Anthropic");
      expect(el.querySelector("nh-masked-secret")).not.toBeNull();
      expect(el.textContent).toContain("Nhân bản");
    });
    const legDlg = el.querySelector("#leg-dlg");
    expect(legDlg?.querySelectorAll("nh-segmented").length).toBe(6);
    const ms = el.querySelector("nh-masked-secret");
    ms?.dispatchEvent(new CustomEvent("nh-secret-copy-request", { bubbles: true }));
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith("/api/keys/k1/reveal", expect.anything());
    });
  });

  it("loads the model picker from the selected provider API whenever it opens", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Provider One", prefix: "P", base_url: "https://example.test", protocol: "openai", auth_mode: "api_key", billing_mode: "topup", status: "active" }],
            legs: [],
          }),
        };
      }
      if (url === "/api/providers/p1/probe") {
        return { ok: true, json: async () => ({ ok: true, models: ["provider-model-live"] }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => expect(el.textContent).toContain("Provider One"));
    const addLeg = Array.from(el.querySelectorAll("nh-button")).find((button) => button.getAttribute("label") === "+ Leg");
    addLeg!.querySelector("button")?.click();
    await el.updateComplete;

    const picker = el.querySelector("#leg-dlg nh-popover")!;
    picker.dispatchEvent(new CustomEvent("nh-popover-toggle", { bubbles: true, detail: { open: true } }));
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith("/api/providers/p1/probe", expect.anything());
      expect((picker as unknown as { items: Array<{ id: string }> }).items.map((item) => item.id)).toContain("provider-model-live");
    });
  });

  it("edits the default error scenario table and saves it with a new leg", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Provider One", prefix: "P", base_url: "https://example.test", protocol: "openai", auth_mode: "api_key", billing_mode: "topup", status: "active" }],
            legs: [],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => expect(el.textContent).toContain("Provider One"));

    const addLeg = Array.from(el.querySelectorAll("nh-button")).find((button) => button.getAttribute("label") === "+ Leg");
    addLeg!.querySelector("button")?.click();
    await el.updateComplete;

    const legDlg = el.querySelector("#leg-dlg")!;
    expect(legDlg.querySelectorAll("tbody tr")).toHaveLength(7);
    expect(legDlg.textContent).toContain("Chuẩn");
    const preset = legDlg.querySelector('nh-select[label="Preset mặc định"]')!;
    preset.dispatchEvent(new CustomEvent("nh-change", { bubbles: true, detail: { value: "fail_fast" } }));
    await el.updateComplete;
    expect(legDlg.textContent).toContain("Dừng ngay");
    expect(legDlg.textContent).toContain("Dừng");

    const editor = el.querySelector("nh-error-script-dialog")!;
    const editScript = Array.from(legDlg.querySelectorAll("nh-button")).find((button) => button.getAttribute("label") === "Sửa chi tiết từng lớp lỗi…");
    editScript!.querySelector("button")?.click();
    await el.updateComplete;
    expect(editor.hasAttribute("open")).toBe(true);
    editor.dispatchEvent(new CustomEvent("nh-save-script", {
      bubbles: true,
      detail: {
        legId: "",
        preset: "custom",
        script: {
          "5xx": [{ action: "stop" }], "429": [{ action: "stop" }], timeout: [{ action: "stop" }],
          stream_error: [{ action: "stop" }], key_exhausted: [{ action: "stop" }],
          "4xx": [{ action: "next_leg" }], turn_limit: [{ action: "next_leg" }],
        },
      },
    }));
    await el.updateComplete;

    const modelField = Array.from(legDlg.querySelectorAll("nh-form-field")).find((field) => field.getAttribute("label") === "Model ID")!;
    modelField.dispatchEvent(new CustomEvent("nh-input", { bubbles: true, detail: { value: "model-new" } }));
    await el.updateComplete;
    const saveLegButton = Array.from(legDlg.querySelectorAll("nh-button")).find((button) => button.getAttribute("label") === "Tạo Leg")!;
    saveLegButton.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await vi.waitFor(() => {
      const call = fetchMock.mock.calls.find(([url, request]) => String(url) === "/api/legs" && request?.method === "POST");
      expect(call).toBeDefined();
      const body = JSON.parse(String(call![1]!.body));
      expect(body.error_script_preset).toBe("custom");
      expect(body.error_script["4xx"]).toEqual([{ action: "next_leg" }]);
    });
  });

  it("renders Clients table with locked disabled row and assign cells", async () => {
    vi.stubGlobal("fetch", mockScreenFetch());
    const el = document.createElement("nh-screen-clients") as NhScreenClients;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Cursor");
      expect(el.textContent).toContain("Sao chép /v1");
      expect(el.textContent).toContain("/v1");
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
      expect(el.textContent).toContain("OAI→GEM");
    });
    const radios = el.querySelectorAll<HTMLElement>('nh-segmented [role="radio"]');
    radios[1]?.click();
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Cache TB");
      expect(el.textContent).toContain("300đ/lượt");
    });
  });

  it("renders visible capability labels, 4 token limit fields, and sends catalog_capabilities on leg save", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Antitools", prefix: "ANT", base_url: "http://127.0.0.1:8045", protocol: "gemini", auth_mode: "api_key", billing_mode: "subscription", status: "active" }],
            legs: [{
              id: "ANT-1", provider_id: "p1", name: "argon", model_id: "gemini-4-argon-medium", enabled: true,
              max_context: 1000000, allow_context_up_to: 128000, max_output: 8192, allow_output_up_to: 8192,
              capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "block" }, IMAGE: { supported: true, mode: "block" }, VIDEO: { supported: true, mode: "block" } },
              credentials: [{ id: "k1", cred_type: "api_key", label: "K1", masked_value: "sk-••11", status: "active" }],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("ANT-1");
    });

    const editBtn = Array.from(el.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Sửa Leg");
    expect(editBtn).toBeDefined();
    editBtn!.querySelector("button")?.click();
    await el.updateComplete;

    const legDlg = el.querySelector("#leg-dlg")!;
    const gateNames = Array.from(legDlg.querySelectorAll(".nh-cap-gate-row__name")).map((n) => n.textContent?.trim());
    expect(gateNames).toEqual(["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"]);
    expect(legDlg.textContent).toContain("Max context tối đa (token)");
    expect(legDlg.textContent).toContain("Cổng cho phép context tới");
    expect(legDlg.textContent).toContain("Max output tối đa (token)");
    expect(legDlg.textContent).toContain("Cổng cho phép output tới");

    const fields = Array.from(legDlg.querySelectorAll("nh-form-field"));
    const maxOutField = fields.find((f) => f.getAttribute("label") === "Max output tối đa (token)")!;
    const outInput = maxOutField.querySelector("input")!;
    outInput.value = "128000";
    outInput.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;

    const saveBtn = Array.from(legDlg.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Lưu Leg");
    saveBtn!.querySelector("button")?.click();

    await vi.waitFor(() => {
      const patchCall = fetchMock.mock.calls.find(([u, init]) => String(u).includes("/api/legs/ANT-1") && init?.method === "PATCH");
      expect(patchCall).toBeDefined();
      const body = JSON.parse(String(patchCall![1]!.body));
      expect(body.max_output).toBe(128000);
      expect(body.allow_output_up_to).toBe(128000);
      expect(body.max_context).toBe(1000000);
      expect(body.allow_context_up_to).toBe(128000);
      expect(body.catalog_capabilities.VISION.supported).toBe(true);
    });
  });

  it("renders all 5 visible capability labels, token limits, and unsupported lock in Studio Inspector", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 2,
            templates: [{ id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["L-1"] }],
            clients: [{ id: "c1", name: "zcode", enabled: true, is_internal: false, assignments: { TEXT_TOOL: "tpl-1", VISION: null } }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", status: "active" }],
            legs: [{
              id: "L-1", provider_id: "p1", name: "Leg 1", model_id: "m1", enabled: true,
              max_context: 200000, allow_context_up_to: 128000, max_output: 65536, allow_output_up_to: 8192,
              capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" }, IMAGE: { supported: true, mode: "block" }, VIDEO: { supported: false, mode: "block" } },
              catalog_capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" }, IMAGE: { supported: true, mode: "block" }, VIDEO: { supported: false, mode: "block" } },
              error_script_preset: "standard", error_script: {},
              credentials: [{ id: "k1", status: "active" }],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-leg-card")).not.toBeNull();
    });
    el.querySelector("nh-leg-card")!.dispatchEvent(new CustomEvent("nh-leg-select"));
    await el.updateComplete;
    await vi.waitFor(async () => {
      const insp = el.querySelector(".nh-studio-inspector");
      expect(insp).not.toBeNull();
      const gateNames = Array.from(insp!.querySelectorAll(".nh-cap-gate-row__name")).map((n) => n.textContent?.trim());
      expect(gateNames).toEqual(["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"]);
      expect(insp!.textContent).toContain("Context ≤ 128k/200k · Output ≤ 8,2k/65,5k");
      expect(insp!.textContent).toContain("Sửa ở Providers →");
      expect(insp!.textContent).not.toContain("Cổng context tối đa");
      expect(insp!.textContent).toContain("Mở ở Leg nhưng chưa nối ở Clients");
      const segs = Array.from(insp!.querySelectorAll("nh-segmented"));
      expect((segs[4] as HTMLElement & { disabled?: boolean }).disabled).toBe(true);
      expect(insp!.querySelectorAll(".nh-inspector-scopes nh-form-field")).toHaveLength(2);
      const gatesPanel = insp!.querySelector<HTMLElement>("#nh-inspector-panel-gates")!;
      const limitsPanel = insp!.querySelector<HTMLElement>("#nh-inspector-panel-limits")!;
      expect(gatesPanel.hidden).toBe(false);
      expect(limitsPanel.hidden).toBe(true);
      insp!.querySelector<HTMLElement>('[role="tab"][id="nh-inspector-tab-limits"]')!.click();
      await el.updateComplete;
      expect(gatesPanel.hidden).toBe(true);
      expect(limitsPanel.hidden).toBe(false);
    });
  });

  it("keeps Studio Inspector quiet for an optional capability the client explicitly does not use", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/routing/state")) {
        return { ok: true, json: async () => ({
          version: 2,
          templates: [{ id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["L-1"] }],
          clients: [{ id: "c1", name: "zcode", enabled: true, is_internal: false,
            unused_capabilities: ["VISION"],
            assignments: { TEXT_TOOL: "tpl-1", VISION: null, IMAGE: null, VIDEO: null } }],
        }) };
      }
      if (url.includes("/api/routing/catalog")) {
        return { ok: true, json: async () => ({
          providers: [{ id: "p1", status: "active" }],
          legs: [{ id: "L-1", provider_id: "p1", name: "Leg 1", model_id: "m1", enabled: true,
            capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" },
              VISION: { supported: true, mode: "allow" }, IMAGE: { supported: true, mode: "allow" },
              VIDEO: { supported: true, mode: "allow" } },
            catalog_capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" },
              VISION: { supported: true, mode: "allow" }, IMAGE: { supported: true, mode: "allow" },
              VIDEO: { supported: true, mode: "allow" } },
            error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }] }],
        }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector("nh-leg-card")).not.toBeNull();
    });
    el.querySelector("nh-leg-card")!.dispatchEvent(new CustomEvent("nh-leg-select"));
    await vi.waitFor(() => {
      const insp = el.querySelector(".nh-studio-inspector");
      expect(insp).not.toBeNull();
      expect(Array.from(insp!.querySelectorAll(".nh-cap-gate-row__name")).map((n) => n.textContent?.trim()))
        .toEqual(["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"]);
      expect(insp!.textContent).toContain("IMAGE chưa nối cho zcode");
      expect(insp!.textContent).not.toContain("VISION chưa nối cho zcode");
    });
  });

  it("flags cross-page mismatches on Clients screen (blocked at leg vs open at leg but unassigned at client)", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/clients")) {
        return {
          ok: true,
          json: async () => ({
            clients: [
              { id: "c1", name: "zcode", token: "tok-1", token_masked: "sk-••1", enabled: true, is_internal: false, assignments: { TEXT_TOOL: "tpl-1", VISION: null, IMAGE: "tpl-1", VIDEO: null } },
            ],
          }),
        };
      }
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 2,
            templates: [{ id: "tpl-1", name: "anti", sort_order: 0, leg_ids: ["ANT-1"] }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Antitools", status: "active" }],
            legs: [{
              id: "ANT-1", provider_id: "p1", enabled: true,
              capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" }, IMAGE: { supported: true, mode: "block" }, VIDEO: { supported: true, mode: "block" } },
              credentials: [{ status: "active" }],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-clients") as NhScreenClients;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Leg đã mở VISION — client chưa nối (422)");
      expect(el.textContent).toContain("Nối → anti");
      expect(el.textContent).toContain("Chặn 100% IMAGE ở leg (anti)");
    });
  });

  it("renders warning badge for gate_blocked_all on Dashboard live activity", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/dashboard/metrics")) {
        return {
          ok: true,
          json: async () => ({
            kpis: {
              cache_hit: { hit_rate_pct: 0, cached_tokens: 0, saved_vnd: 0, total_requests: 1, total_tokens: 0, live_rpm: 0, live_tpm: 0 },
              cost_today: { actual_cost_vnd: 0, no_cache_cost_vnd: 0, cost_per_1m_tokens_vnd: 0, cost_per_req_vnd: 0 },
              errors_24h: { total_router_errors: 0, errors_5xx: 0, errors_timeout: 0, client_4xx: 0, gate_blocked: 3, error_rate_pct: 0 },
              cost_per_turn: { avg_cost_per_turn_vnd: 0, total_turns: 1, max_turn_cost_vnd: 0 },
            },
            live_activity: {
              requests: [{ request_id: "r-gate", timestamp: 1700000000, client_label: "zcode", path_summary: "ANT-1 (gate)", request_type: "TEXT_TOOL", outcome_category: "gate_blocked_all", status_code: 503, latency_ms: 2, cost_vnd: 0, input_tokens: 0, cached_tokens: 0, output_tokens: 0 }],
              turns: [],
            },
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));
    const el = document.createElement("nh-screen-dashboard") as NhScreenDashboard;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("3 request bị cổng năng lực chặn");
      const warnBadge = el.querySelector(".nh-live-row nh-badge .nh-badge--warning");
      expect(warnBadge).not.toBeNull();
      expect(el.querySelector(".nh-live-row nh-badge .nh-badge--success")).toBeNull();
    });
  });

  it("treats an explicitly unused optional capability as intentional and keeps the Clients table compact with a sticky identity column", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/clients")) {
        return { ok: true, json: async () => ({ clients: [
          { id: "c1", name: "zcode", token: "secret-token", token_masked: "sk-••1", enabled: true, is_internal: false,
            unused_capabilities: ["VISION"],
            assignments: { TEXT_TOOL: "tpl-1", VISION: null, IMAGE: null, VIDEO: null } },
          { id: "c2", name: "aider", token: "secret-token-2", token_masked: "sk-••2", enabled: true, is_internal: false,
            unused_capabilities: [],
            assignments: { TEXT_TOOL: "tpl-1", VISION: "tpl-1", IMAGE: null, VIDEO: null } },
        ] }) };
      }
      if (url.includes("/api/routing/state")) {
        return { ok: true, json: async () => ({
          version: 2,
          templates: [{ id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["L-1"] }],
        }) };
      }
      if (url.includes("/api/routing/catalog")) {
        return { ok: true, json: async () => ({
          providers: [{ id: "p1", status: "active" }],
          legs: [{ id: "L-1", provider_id: "p1", enabled: true,
            capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" } },
            credentials: [{ status: "active" }] }],
        }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-clients") as NhScreenClients;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("zcode");
      expect(el.textContent).not.toContain("Leg đã mở VISION — client chưa nối");
      expect(el.textContent).not.toContain("Không dùng VISION cho client");
      const table = el.querySelector("nh-table") as HTMLElement & {
        compact?: boolean;
        stickyFirstCol?: boolean;
        columns?: Array<{ key: string }>;
      };
      expect(table.compact).toBe(true);
      expect(table.stickyFirstCol).toBe(true);
      expect(table.columns?.some((col) => col.key === "token")).toBe(false);
      expect(el.querySelector(".nh-clients-table-shell")).not.toBeNull();
      const assignedSelect = el.querySelector('nh-assign-cell[client-id="c2"][request-type="VISION"] select');
      expect(Array.from(assignedSelect!.querySelectorAll("option")).map((o) => o.getAttribute("value"))).not.toContain("__unused__");
    });
  });

  it("saves an optional capability as Không dùng via the client PATCH endpoint without creating a template assignment", async () => {
    let waived = false;
    const patches: Array<Record<string, unknown>> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/clients/c1") && init?.method === "PATCH") {
        patches.push(JSON.parse(String(init.body)));
        waived = true;
        return { ok: true, json: async () => ({ client: { id: "c1", unused_capabilities: ["VISION"] } }) };
      }
      if (url.includes("/api/clients")) {
        return { ok: true, json: async () => ({ clients: [
          { id: "c1", name: "zcode", token: "tok", token_masked: "sk-••1", enabled: true, is_internal: false,
            unused_capabilities: waived ? ["VISION"] : [],
            assignments: { TEXT_TOOL: "tpl-1", VISION: null, IMAGE: null, VIDEO: null } },
        ] }) };
      }
      if (url.includes("/api/routing/state")) {
        return { ok: true, json: async () => ({
          version: 2,
          templates: [{ id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["L-1"] }],
        }) };
      }
      if (url.includes("/api/routing/catalog")) {
        return { ok: true, json: async () => ({
          providers: [{ id: "p1", status: "active" }],
          legs: [{ id: "L-1", provider_id: "p1", enabled: true,
            capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" } },
            credentials: [{ status: "active" }] }],
        }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-clients") as NhScreenClients;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Leg đã mở VISION — client chưa nối (422)");
    });
    const cell = el.querySelector('nh-assign-cell[request-type="VISION"]')!;
    await vi.waitFor(() => {
      expect(cell.querySelector("select")).not.toBeNull();
    });
    const select = cell.querySelector("select")!;
    expect(Array.from(select.options).map((o) => o.value)).toContain("__unused__");
    select.value = "__unused__";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    await vi.waitFor(() => {
      expect(patches).toContainEqual({ unused_capabilities: ["VISION"] });
      expect(el.textContent).not.toContain("Leg đã mở VISION — client chưa nối (422)");
    });
    expect(el.querySelector<HTMLSelectElement>('nh-assign-cell[request-type="VISION"] select')!.value).toBe("__unused__");
  });

  it("serializes rapid capability waivers and clears the waiver before assigning a template", async () => {
    let waived: string[] = [];
    const patches: unknown[] = [];
    const events: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/clients/c1") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body)) as { unused_capabilities: string[] };
        patches.push(body);
        events.push("patch");
        waived = [...body.unused_capabilities];
        return { ok: true, json: async () => ({ client: { id: "c1", unused_capabilities: waived } }) };
      }
      if (url.includes("/api/clients")) {
        return { ok: true, json: async () => ({ clients: [
          { id: "c1", name: "zcode", token: "tok", token_masked: "sk-••1", enabled: true, is_internal: false,
            unused_capabilities: waived,
            assignments: { TEXT_TOOL: "tpl-1", VISION: null, IMAGE: null, VIDEO: null } },
        ] }) };
      }
      if (url.includes("/api/routing/state")) {
        return { ok: true, json: async () => ({
          version: 2,
          templates: [{ id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["L-1"] }],
        }) };
      }
      if (url.includes("/api/routing/catalog")) {
        return { ok: true, json: async () => ({
          providers: [{ id: "p1", status: "active" }],
          legs: [{ id: "L-1", provider_id: "p1", enabled: true,
            capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" },
              VISION: { supported: true, mode: "allow" }, IMAGE: { supported: true, mode: "allow" } },
            credentials: [{ status: "active" }] }],
        }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-clients") as NhScreenClients;
    const assignTemplate = vi.fn(async () => {
      events.push("draft");
      return true;
    });
    vi.spyOn(el as unknown as { _stageTemplateAssign: (...args: unknown[]) => Promise<boolean> }, "_stageTemplateAssign")
      .mockImplementation(assignTemplate);
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector('nh-assign-cell[request-type="VISION"] select')).not.toBeNull();
      expect(el.querySelector('nh-assign-cell[request-type="IMAGE"] select')).not.toBeNull();
    });

    const vision = el.querySelector<HTMLSelectElement>('nh-assign-cell[request-type="VISION"] select')!;
    const image = el.querySelector<HTMLSelectElement>('nh-assign-cell[request-type="IMAGE"] select')!;
    vision.value = "__unused__";
    vision.dispatchEvent(new Event("change", { bubbles: true }));
    image.value = "__unused__";
    image.dispatchEvent(new Event("change", { bubbles: true }));
    await vi.waitFor(() => {
      expect(patches).toEqual([
        { unused_capabilities: ["VISION"] },
        { unused_capabilities: ["VISION", "IMAGE"] },
      ]);
    });

    await vi.waitFor(() => {
      expect(el.querySelector<HTMLSelectElement>('nh-assign-cell[request-type="VISION"] select')!.value).toBe("__unused__");
    });
    const currentVision = el.querySelector<HTMLSelectElement>('nh-assign-cell[request-type="VISION"] select')!;
    currentVision.value = "tpl-1";
    currentVision.dispatchEvent(new Event("change", { bubbles: true }));
    await vi.waitFor(() => {
      expect(patches[2]).toEqual({ unused_capabilities: ["IMAGE"] });
      expect(events).toEqual(["patch", "patch", "patch", "draft"]);
      expect(assignTemplate).toHaveBeenCalledWith(expect.objectContaining({ id: "c1" }), "VISION", "tpl-1");
    });
  });

  it("renders Logs feature badges, token breakdown, error stage badges, enriched turns, and 4-stage wire trace modal", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/logs/tags")) {
        return { ok: true, json: async () => ({ tags: [] }) };
      }
      if (url.includes("/api/logs/requests/req-to/diagnostics")) {
        return {
          ok: true,
          json: async () => ({
            request_id: "req-to",
            diagnostics: [{
              event_code: "NH_WIRE_ANOMALY",
              severity: "WARNING",
              wire_shape: {
                mode: "stream_sse",
                src_proto: "openai",
                dst_proto: "anthropic",
                ok: false,
                healed_frames: 1,
                error_stage: { code: "upstream_timeout_pre_byte", label: "Upstream Timeout (chờ byte đầu)", source: "upstream_timeout" },
                stages: {
                  client_req: { protocol: "openai", kind: "request", schema_ok: true, message_count: 2, tool_count: 1, top_keys: ["model", "messages"] },
                  upstream_req: { protocol: "anthropic", kind: "request", schema_ok: true, message_count: 2, tool_count: 1 },
                  upstream_res: { protocol: "anthropic", kind: "stream", schema_ok: true, status_code: 504, error_class: "timeout", frame_count: 0 },
                  client_res: {
                    protocol: "openai", kind: "stream", schema_ok: false, frame_count: 2, terminal_seen: true,
                    timeline: [{ ev: "message_start", count: 1 }, { ev: "delta", count: 5 }],
                    anomalies: [{ code: "wire_outbound_missing_terminal", detail: "healed done", healed: true }],
                  },
                },
                anomalies: [{ stage: "client_res", code: "wire_outbound_missing_terminal", detail: "healed done", healed: true }],
              },
            }],
          }),
        };
      }
      if (url.includes("/api/logs/requests/req-to")) {
        return {
          ok: true,
          json: async () => ({
            request_id: "req-to", session_id: "s1", turn_id: "t-to", timestamp: 1700000010,
            client_id: "c1", client_label: "zcode", request_type: "VISION", src_proto: "openai", protocol: "anthropic",
            model_id: "claude-opus-4", path_summary: "A-1 (timeout)", outcome_category: "final_error",
            final_error_class: "timeout", final_error_message: "ReadTimeout 300s",
            status_code: 504, latency_ms: 300050, input_tokens: 1000, cached_tokens: 0, output_tokens: 0,
            total_tokens: 1000, cost_vnd: 0, cache_pct: 0, drift_count: 1, tags: [],
            attempts: [{ attempt_no: 1, leg_id: "A-1", dst_proto: "anthropic", status_code: 504, error_class: "timeout", latency_ms: 300050, error_message: "ReadTimeout 300s" }],
          }),
        };
      }
      if (url.includes("/api/logs/requests")) {
        return {
          ok: true,
          json: async () => ({
            total: 2,
            summary: { total_requests: 2, error_rate_pct: 50, p95_latency_ms: 300050, total_cost_vnd: 300, cache_hit_pct: 25 },
            items: [
              {
                request_id: "req-ok", session_id: "s1", turn_id: "t-to", timestamp: 1700000000,
                client_id: "c1", client_label: "zcode", request_type: "TEXT_TOOL", src_proto: "openai", protocol: "gemini_v1beta",
                model_id: "gemini-4", path_summary: "G-1", outcome_category: "success",
                status_code: 200, latency_ms: 210, input_tokens: 600, cached_tokens: 400, output_tokens: 200,
                total_tokens: 800, cost_vnd: 300, cache_pct: 66.7, final_error_message: "", drift_count: 0, tags: [],
              },
              {
                request_id: "req-to", session_id: "s1", turn_id: "t-to", timestamp: 1700000010,
                client_id: "c1", client_label: "zcode", request_type: "VISION", src_proto: "openai", protocol: "anthropic",
                model_id: "claude-opus-4", path_summary: "A-1 (timeout)", outcome_category: "final_error",
                final_error_class: "timeout", final_error_message: "ReadTimeout 300s",
                status_code: 504, latency_ms: 300050, input_tokens: 1000, cached_tokens: 0, output_tokens: 0,
                total_tokens: 1000, cost_vnd: 0, cache_pct: 0, drift_count: 1, tags: [],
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
            summary: { total_turns: 1, avg_cache_pct: 25, avg_cost_per_turn_vnd: 300 },
            items: [{
              session_id: "s1", turn_id: "t-to", started_at: 1700000000, client_id: "c1", client_label: "zcode",
              request_count: 2, request_types: ["TEXT_TOOL", "VISION"], src_proto: "openai", protocol: "gemini_v1beta",
              input_tokens: 1600, cached_tokens: 400, output_tokens: 200, total_tokens: 1800, latency_ms: 300260,
              cost_vnd: 300, cache_pct: 25, turn_status: "error", recovered_count: 0, drift_count: 1,
              error_classes: ["timeout"], gate_blocked_count: 0, tags: [],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-logs") as NhScreenLogs;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("TEXT + TOOL");
      expect(el.textContent).toContain("VISION");
      expect(el.textContent).toContain("In 600");
      expect(el.textContent).toContain("Out 200");
      expect(el.textContent).toContain("Cache 400");
      expect(el.textContent).toContain("66,7%");
      expect(el.textContent).toContain("Upstream Timeout");
      expect(el.textContent).toContain("⚠ Wire (1)");
      expect(el.querySelector("nh-table .nh-ts-stack")).toBeNull();
      expect(el.querySelector("nh-table .nh-ts-inline")?.getAttribute("title")).toMatch(/\d{2}\/\d{2}\/\d{4}/);
      expect(el.querySelector("nh-table .nh-tok-in")).not.toBeNull();
      expect(el.querySelector("nh-table .nh-tok-out")).not.toBeNull();
      expect(el.querySelector("nh-table .nh-tok-cache")).not.toBeNull();
    });

    const rows = el.querySelectorAll<HTMLTableRowElement>("nh-table tbody tr");
    expect(rows.length).toBe(2);
    rows[1]!.click();
    await vi.waitFor(() => {
      const dlgText = el.querySelector("#logs-detail-dlg")?.textContent || "";
      expect(dlgText).toMatch(/\d{2}\/\d{2}\/\d{4}/);
      expect(dlgText).toContain("Kiểm tra Wire 4 chặng (Zero-Content)");
      expect(dlgText).toContain("1. Client Req");
      expect(dlgText).toContain("4. Client Res");
      expect(dlgText).toContain("SSE Stream");
      expect(dlgText).toContain("message_start");
      expect(dlgText).toContain("delta ×5");
      expect(dlgText).toContain("wire_outbound_missing_terminal");
      expect(dlgText).toContain("Đã tự vá");
    });

    const reqCopyBtn = el.querySelector<HTMLButtonElement>("#logs-detail-dlg .nh-copy-id-btn")!;
    expect(reqCopyBtn).not.toBeNull();
    reqCopyBtn.click();
    await vi.waitFor(() => {
      expect(writeText).toHaveBeenCalledWith("req-to");
      expect(el.querySelector("#logs-detail-dlg .nh-copy-id-btn")?.textContent).toContain("Đã copy");
    });

    const radios = el.querySelectorAll<HTMLElement>('nh-segmented [role="radio"]');
    radios[1]?.click();
    await vi.waitFor(() => {
      const turnText = el.querySelector("nh-turn-row")?.textContent || "";
      expect(el.querySelector("nh-turn-row .nh-ts-inline")?.getAttribute("title")).toMatch(/\d{2}\/\d{2}\/\d{4}/);
      expect(turnText).toContain("TEXT + TOOL");
      expect(turnText).toContain("VISION");
      expect(turnText).toContain("OAI→GEM");
      expect(turnText).toContain("Upstream Timeout");
      expect(turnText).toContain("⚠ Wire (1)");
      expect(turnText).toContain("In 1,6k");
      expect(turnText).toContain("Out 200");
      expect(turnText).toContain("⚡25%");
    });

    const turnRowEl = el.querySelector<HTMLElement & { expanded?: boolean }>("nh-turn-row")!;
    const turnCopyBtn = turnRowEl.querySelector<HTMLButtonElement>(".nh-turn-row__copy-btn")!;
    expect(turnCopyBtn).not.toBeNull();
    turnCopyBtn.click();
    await vi.waitFor(() => {
      expect(writeText).toHaveBeenCalledWith("t-to");
    });
    expect(Boolean(turnRowEl.expanded)).toBe(false);
  });

  it("supports openai_responses, gemini_v1beta, and legacy protocol fallback in Provider edit dialog (REM-23)", async () => {
    const providers = [
      { id: "p-resp", name: "OpenAI Resp", prefix: "OR", base_url: "https://api.openai.com/v1", protocol: "openai_responses", auth_mode: "api_key", billing_mode: "topup", status: "active" },
      { id: "p-gem", name: "Gemini Beta", prefix: "GB", base_url: "https://generativelanguage.googleapis.com", protocol: "gemini_v1beta", auth_mode: "api_key", billing_mode: "topup", status: "active" },
      { id: "p-leg", name: "Legacy Anthropic", prefix: "LA", base_url: "https://api.anthropic.com", protocol: "anthropic_messages", auth_mode: "api_key", billing_mode: "topup", status: "active" },
    ];
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
        return { ok: true, json: async () => ({ providers, legs: [] }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("OpenAI Resp");
      expect(el.textContent).toContain("Gemini Beta");
      expect(el.textContent).toContain("Legacy Anthropic");
    });

    for (const p of providers) {
      const editBtns = Array.from(el.querySelectorAll<HTMLElement>("nh-button")).filter((b) => b.getAttribute("label") === "Sửa");
      const idx = providers.findIndex((x) => x.id === p.id);
      editBtns[idx]!.querySelector("button")!.click();
      await el.updateComplete;

      const provDlg = el.querySelector("#prov-dlg")! as HTMLElement & { updateComplete: Promise<boolean> };
      await provDlg.updateComplete;
      const protoSelectHost = Array.from(provDlg.querySelectorAll<HTMLElement>("nh-select")).find(
        (s) => s.getAttribute("label") === "Giao thức",
      )!;
      await (protoSelectHost as unknown as { updateComplete: Promise<boolean> }).updateComplete;
      const nativeSelect = protoSelectHost.querySelector<HTMLSelectElement>("select")!;
      expect(nativeSelect.value).toBe(p.protocol);
      const previewText = provDlg.querySelector(".nh-url-preview")?.textContent || "";
      if (p.protocol === "openai_responses") {
        expect(previewText).toContain("https://api.openai.com/v1/responses");
        expect(previewText).toContain("https://api.openai.com/v1/models");
        expect(previewText).toContain("Authorization: Bearer <key>");
      } else if (p.protocol === "gemini_v1beta") {
        expect(previewText).toContain("https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent");
        expect(previewText).toContain("x-goog-api-key: <key>");
      }

      const saveBtn = Array.from(provDlg.querySelectorAll<HTMLElement>("nh-button")).find(
        (b) => b.getAttribute("label") === "Lưu Provider",
      )! as HTMLElement & { loading?: boolean; disabled?: boolean; updateComplete: Promise<boolean> };
      await vi.waitFor(async () => {
        await saveBtn.updateComplete;
        expect(saveBtn.loading).toBe(false);
        expect(saveBtn.disabled).toBe(false);
      });
      saveBtn.querySelector("button")!.click();
      await vi.waitFor(() => {
        const patchCall = fetchMock.mock.calls.find(
          ([u, init]) => String(u).includes(`/api/providers/${p.id}`) && init?.method === "PATCH",
        );
        expect(patchCall).toBeDefined();
        const body = JSON.parse(String(patchCall![1]!.body));
        expect(body.protocol).toBe(p.protocol);
      });
      await vi.waitFor(() => {
        expect(provDlg.querySelector("dialog")?.hasAttribute("open")).toBe(false);
      });
      await el.updateComplete;
    }
  });

  it("hides unknown quota boilerplate on subscription cards without quota_limit and shows quota bar when configured", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [
              {
                id: "p-sub-empty",
                name: "Xingchi Api",
                prefix: "XING",
                base_url: "https://api.example-relay.invalid",
                protocol: "openai_responses",
                auth_mode: "api_key",
                billing_mode: "subscription",
                status: "active",
                quota_limit: 0,
                reset_day: 1,
              },
              {
                id: "p-sub-quota",
                name: "Claude Max",
                prefix: "CM",
                base_url: "https://api.anthropic.com",
                protocol: "anthropic",
                auth_mode: "api_key",
                billing_mode: "subscription",
                status: "active",
                plan_name: "Pro",
                quota_limit: 1000,
                quota_used_api: 250,
                reset_day: 15,
              },
            ],
            legs: [],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Xingchi Api");
      expect(el.textContent).toContain("Claude Max");
    });

    const cards = Array.from(el.querySelectorAll<HTMLElement>(".nh-provider-card"));
    expect(cards.length).toBe(2);

    const emptyCard = cards[0]!;
    expect(emptyCard.querySelector(".nh-provider-card__meta")?.textContent).toContain("OpenAI Responses");
    expect(emptyCard.querySelector(".nh-provider-card__meta")?.textContent).toContain("https://api.example-relay.invalid/v1/responses");
    expect(emptyCard.querySelector("nh-quota-bar")).toBeNull();
    expect(emptyCard.textContent).not.toContain("Hạn mức gói");
    expect(emptyCard.textContent).not.toContain("Không có API kiểm tra hạn mức");
    expect(emptyCard.textContent).not.toContain("Làm mới ngày 1 hàng tháng");

    const quotaCard = cards[1]!;
    expect(quotaCard.textContent).toContain("Sub · Pro");
    const qBar = quotaCard.querySelector("nh-quota-bar");
    expect(qBar).not.toBeNull();
    expect(qBar?.querySelector("progress")).not.toBeNull();
    expect(qBar?.textContent).toContain("Reset ngày 15");
  });

  it("nhóm wire timeline lặp dài (> 12 bước) thành tổng số lần và cung cấp chi tiết chuỗi gốc", () => {
    const shortBox = document.createElement("div");
    render(
      renderWireTracePanel({
        request_id: "req-wire-short",
        diagnostics: [{
          event_code: "NH_WIRE_TRACE",
          wire_shape: {
            mode: "stream_sse",
            ok: true,
            stages: {
              upstream_res: {
                protocol: "openai_responses",
                kind: "stream",
                frame_count: 3,
                timeline: [
                  { ev: "response.created", count: 1 },
                  { ev: "response.output_text.delta", count: 4 },
                  { ev: "response.completed", count: 1 },
                ],
              },
            },
          },
        }],
      }),
      shortBox,
    );
    document.body.appendChild(shortBox);
    expect(shortBox.querySelectorAll(".nh-wire-timeline .nh-wire-chip").length).toBe(3);
    expect(shortBox.querySelector(".nh-wire-timeline-raw")).toBeNull();

    const longTimeline = Array.from({ length: 8 }, () => [
      { ev: "response.reasoning_summary_part.added", count: 1 },
      { ev: "response.reasoning_summary_text.delta", count: 3 },
      { ev: "keepalive", count: 1 },
    ]).flat();

    const longBox = document.createElement("div");
    render(
      renderWireTracePanel({
        request_id: "req-wire-long",
        diagnostics: [{
          event_code: "NH_WIRE_TRACE",
          wire_shape: {
            mode: "stream_sse",
            ok: true,
            stages: {
              upstream_res: {
                protocol: "openai_responses",
                kind: "stream",
                frame_count: 40,
                timeline: longTimeline,
              },
            },
          },
        }],
      }),
      longBox,
    );
    document.body.appendChild(longBox);

    const primaryChips = Array.from(
      longBox.querySelectorAll<HTMLElement>(".nh-wire-stage > .nh-wire-timeline .nh-wire-chip"),
    ).map((n) => n.textContent?.trim());
    expect(primaryChips).toEqual([
      "response.reasoning_summary_part.added ×8",
      "response.reasoning_summary_text.delta ×24",
      "keepalive ×8",
    ]);

    const rawDetails = longBox.querySelector(".nh-wire-timeline-raw");
    expect(rawDetails).not.toBeNull();
    expect(rawDetails?.querySelector("summary")?.textContent).toContain("Gộp 3 loại · Xem chuỗi gốc (24 bước)");
    expect(rawDetails?.querySelectorAll(".nh-wire-timeline--raw .nh-wire-chip").length).toBe(24);
  });

  it("renderStudioDialogs styles skipped simulate steps with --text-secondary", async () => {
    const box = document.createElement("div");
    render(
      renderStudioDialogs({
        createName: "",
        cloneSourceId: "",
        renameName: "",
        draft: null,
        clients: [{ id: "c1", name: "Claude" }],
        simClient: "Claude",
        simType: "TEXT_TOOL",
        simHasTool: false,
        simMaxContext: "",
        simMaxOutput: "",
        simResult: {
          final_status: 200,
          outcome_category: "success",
          leg_id: "FAN-1",
          path_summary: "FAN-1",
          path_full: "FAN-1",
          gate_blocked: false,
          steps: [
            { leg_id: "ANT-2", result: "skipped", reason: "Leg/Provider đang tạm dừng" },
            { leg_id: "FAN-1", result: "200", reason: "OK" },
          ],
        },
        busy: false,
        onCreateName: () => {},
        onCreateSubmit: () => {},
        onCreateClose: () => {},
        onRenameInput: () => {},
        onRenameSubmit: () => {},
        onRenameClose: () => {},
        onDiffClose: () => {},
        onCommitFromDiff: () => {},
        onSimClient: () => {},
        onSimType: () => {},
        onSimHasTool: () => {},
        onSimMaxContext: () => {},
        onSimMaxOutput: () => {},
        onSimRun: () => {},
        onSimClose: () => {},
      }),
      box,
    );
    document.body.appendChild(box);
    const dlg = box.querySelector("#studio-sim-dlg") as unknown as { updateComplete?: Promise<unknown> } | null;
    await dlg?.updateComplete;
    const items = Array.from(box.querySelectorAll("#studio-sim-dlg li"));
    expect(items.length).toBe(2);
    expect(items[0]?.textContent).toContain("ANT-2 (skipped): Leg/Provider đang tạm dừng");
    expect(items[0]?.getAttribute("style")).toContain("--text-secondary");
    expect(items[1]?.textContent).toContain("FAN-1 (200): OK");
    expect(items[1]?.getAttribute("style") || "").toBe("");
  });

  it("avoids double-rendered empty tables/skeletons during cold loading in Clients, Studio, and Logs", async () => {
    const pendingFetch = vi.fn(() => new Promise(() => {}));
    vi.stubGlobal("fetch", pendingFetch);

    const cliEl = document.createElement("nh-screen-clients") as NhScreenClients;
    document.body.appendChild(cliEl);
    await cliEl.updateComplete;
    expect(cliEl.querySelector("nh-loading[variant='skeleton']")).not.toBeNull();
    expect(cliEl.querySelector("nh-table")).toBeNull();
    cliEl.remove();

    const stuEl = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(stuEl);
    await stuEl.updateComplete;
    const grid = stuEl.querySelector(".nh-grid-main-side")!;
    expect(grid.previousElementSibling?.tagName).not.toBe("NH-LOADING");
    expect(grid.querySelector("nh-loading[variant='skeleton']")).not.toBeNull();
    expect(grid.querySelector(".nh-studio-add-lane")).toBeNull();
    stuEl.remove();

    const logsEl = document.createElement("nh-screen-logs") as NhScreenLogs;
    logsEl.initialView = "diagnostics";
    document.body.appendChild(logsEl);
    await logsEl.updateComplete;
    expect(logsEl.querySelector(".nh-logs-stage")).not.toBeNull();
    expect(logsEl.querySelectorAll("nh-loading[variant='skeleton']").length).toBe(1);
    expect(logsEl.querySelector("nh-table")).toBeNull();
  });

  describe("provider buffered stream recovery", () => {
    async function mountProvider(extra?: Record<string, unknown>, legacy_stream_warning?: string) {
      const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
          return {
            ok: true,
            json: async () => ({
              providers: [{
                id: "p-buffer", name: "Buffered Provider", prefix: "BUF", base_url: "https://api.example.test/v1",
                protocol: "openai_responses", auth_mode: "api_key", billing_mode: "topup", status: "active", extra,
              }],
              legs: [],
            }),
          };
        }
        return { ok: true, json: async () => ({ ok: true, legacy_stream_warning }) };
      });
      vi.stubGlobal("fetch", fetchMock);
      const el = document.createElement("nh-screen-providers") as NhScreenProviders;
      document.body.appendChild(el);
      await el.whenReady;
      await el.updateComplete;
      return { el, fetchMock };
    }

    function clickButton(scope: ParentNode, label: string) {
      const button = scope.querySelector<HTMLButtonElement>(`nh-button[label="${label}"] button`);
      expect(button).not.toBeNull();
      button!.click();
    }

    async function streamNotice(el: NhScreenProviders) {
      await el.updateComplete;
      const dialog = el.querySelector("#prov-dlg")!;
      await (dialog as unknown as { updateComplete: Promise<boolean> }).updateComplete;
      expect(dialog.querySelector('nh-form-field[label="Phục hồi stream bằng bộ đệm"], input[name="buffered_stream_max_duration_s"]')).toBeNull();
      expect(dialog.textContent).toContain("Clients → Bảo vệ phiên");
      return dialog;
    }

    it("creates providers without any legacy stream keys", async () => {
      const { el, fetchMock } = await mountProvider();
      clickButton(el, "Thêm Provider");
      const dialog = await streamNotice(el);
      for (const [label, value] of [["Tên Provider", "New Provider"], ["Base URL", "https://api.example.test/v1"]]) {
        dialog.querySelector(`nh-form-field[label="${label}"]`)!.dispatchEvent(
          new CustomEvent("nh-input", { detail: { value }, bubbles: true }),
        );
      }
      await el.updateComplete;
      await (dialog as unknown as { updateComplete: Promise<boolean> }).updateComplete;
      clickButton(dialog, "Tạo Provider");
      await vi.waitFor(() => {
        const call = fetchMock.mock.calls.find(([url, init]) => url.endsWith("/api/providers") && init?.method === "POST");
        expect(call).toBeDefined();
        expect(call![1]!.body).not.toContain("buffered_stream_");
      });
      await vi.waitFor(() => expect((el as unknown as { busy: boolean }).busy).toBe(false));
    });

    it.each([true, false])("leaves legacy fields to the server and relays its warning (stored=%s)", async (stored) => {
      const warning = "Cấu hình đệm cũ vẫn còn";
      const { el, fetchMock } = await mountProvider({ buffered_stream_recovery: stored, buffered_stream_max_duration_s: 360, custom: "kept" }, warning);
      clickButton(el, "Sửa");
      const dialog = await streamNotice(el);
      expect(dialog.textContent).toContain("360 giây");
      const toast = vi.fn();
      window.addEventListener("nh-toast-push", toast, { once: true });
      clickButton(el.querySelector("#prov-dlg")!, "Lưu Provider");
      await vi.waitFor(() => {
        const call = fetchMock.mock.calls.find(([url, init]) => url.endsWith("/api/providers/p-buffer") && init?.method === "PATCH");
        expect(call).toBeDefined();
        expect(JSON.parse(String(call![1]!.body)).extra).toEqual({ ua_mode: "passthrough", custom: "kept" });
        expect(toast.mock.calls[0][0].detail.description).toContain(warning);
      });
      await vi.waitFor(() => expect((el as unknown as { busy: boolean }).busy).toBe(false));
    });

    it("directs the user to Clients without saving the Provider", async () => {
      const { el, fetchMock } = await mountProvider({ buffered_stream_recovery: true });
      clickButton(el, "Sửa");
      const dialog = await streamNotice(el);
      expect(dialog.querySelector('a[href="#clients"][target="_blank"]')).not.toBeNull();
      expect(dialog.textContent).toContain("240 giây");
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(false);
    });

    const hydrationCases: Array<[string, Record<string, unknown> | undefined, boolean]> = [
      ["missing extra", undefined, false],
      ["missing flag", { custom: "kept" }, false],
      ["false", { buffered_stream_recovery: false }, false],
      ["true", { buffered_stream_recovery: true }, true],
      ["string true", { buffered_stream_recovery: "true" }, false],
      ["number 1", { buffered_stream_recovery: 1 }, false],
      ["null", { buffered_stream_recovery: null }, false],
    ];
    it.each(hydrationCases)("reports %s strictly and preserves unrelated extra", async (_name, rawExtra, initial) => {
      const extra = rawExtra === undefined ? undefined : {
        ...rawExtra, ua_mode: "override", user_agent: "Agent/1.0", extra_headers: { "X-Custom": "keep" },
        recovery_budget: { max_bytes: 12345 }, custom: "kept",
      };
      const { el, fetchMock } = await mountProvider(extra);
      clickButton(el, "Sửa");
      const notice = await streamNotice(el);
      expect(notice.textContent!.includes("Cấu hình cũ đang bật")).toBe(initial);
      clickButton(el.querySelector("#prov-dlg")!, "Lưu Provider");
      await vi.waitFor(() => {
        const call = fetchMock.mock.calls.find(([url, init]) => url.endsWith("/api/providers/p-buffer") && init?.method === "PATCH");
        expect(call).toBeDefined();
        const expected: Record<string, unknown> = { ...extra, ua_mode: extra?.ua_mode ?? "passthrough" };
        delete expected.buffered_stream_recovery;
        expect(JSON.parse(String(call![1]!.body)).extra).toEqual(expected);
      });
      await vi.waitFor(() => expect((el as unknown as { busy: boolean }).busy).toBe(false));
    });

    it("hydrates prompt replacement rules, sends edits and clears them with an empty field", async () => {
      const rules = [{ id: "nag", find: "Always use emoji.", replace: "", scope: "system", enabled: true }];
      const { el, fetchMock } = await mountProvider({ prompt_replacements: rules, custom: "kept" });
      clickButton(el, "Sửa");
      const dialog = await streamNotice(el);
      const field = dialog.querySelector('nh-form-field[label="Thay câu prompt (JSON)"]') as HTMLElement & { value: string };
      expect(field.getAttribute("hint")).toContain("deduplicate");
      expect(JSON.parse(field.value)).toEqual(rules);
      const patches = () => fetchMock.mock.calls.filter(([url, init]) => url.endsWith("/api/providers/p-buffer") && init?.method === "PATCH");
      const edit = async (value: string) => {
        field.dispatchEvent(new CustomEvent("nh-input", { detail: { value }, bubbles: true }));
        await el.updateComplete;
        await (dialog as unknown as { updateComplete: Promise<boolean> }).updateComplete;
      };
      await edit("[{");
      expect(field.getAttribute("error") || (field as unknown as { error: string }).error).toContain("JSON");
      await edit('[{"find": "Be terse.", "replace": "Be clear.", "deduplicate": true}]');
      clickButton(el.querySelector("#prov-dlg")!, "Lưu Provider");
      await vi.waitFor(() => expect(patches()).toHaveLength(1));
      expect(JSON.parse(String(patches()[0][1]!.body)).extra.prompt_replacements).toEqual([{ find: "Be terse.", replace: "Be clear.", deduplicate: true }]);
      await vi.waitFor(() => expect((el as unknown as { busy: boolean }).busy).toBe(false));
      (el as unknown as { provForm: { prompt_rules_text: string } }).provForm = {
        ...(el as unknown as { provForm: Record<string, unknown> }).provForm, prompt_rules_text: "",
      } as never;
      await el.updateComplete;
      clickButton(el.querySelector("#prov-dlg")!, "Lưu Provider");
      await vi.waitFor(() => expect(patches()).toHaveLength(2));
      expect(JSON.parse(String(patches()[1][1]!.body)).extra).toEqual({ ua_mode: "passthrough", custom: "kept", prompt_replacements: [] });
      await vi.waitFor(() => expect((el as unknown as { busy: boolean }).busy).toBe(false));
    });

    it("resets recovery and unrelated extra when opening a fresh provider form", async () => {
      const { el } = await mountProvider({ buffered_stream_recovery: true, custom: "existing-provider" });
      clickButton(el, "Sửa");
      expect((await streamNotice(el)).textContent).toContain("Cấu hình cũ đang bật");
      clickButton(el.querySelector("#prov-dlg")!, "Hủy");
      await el.updateComplete;
      clickButton(el, "Thêm Provider");
      expect((await streamNotice(el)).textContent).not.toContain("Cấu hình cũ");
      expect((el as unknown as { provForm: { raw_extra: unknown } }).provForm.raw_extra).toEqual({});
    });
  });

  it("exposes Reasoning kèm Tools (Chat API) in Provider and Leg dialogs and persists protocol_capabilities", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{
              id: "prov-cline", name: "Cline", prefix: "CLI", base_url: "https://api.cline.bot/api/v1",
              protocol: "openai", auth_mode: "api_key", billing_mode: "subscription", status: "active",
              protocol_capabilities: { supports_chat_tools_with_reasoning: false, supports_auto_caching: true },
            }],
            legs: [{
              id: "CLI-1", provider_id: "prov-cline", name: "DeepSeek", model_id: "cline-pass/deepseek-v4.1-flash-1017",
              enabled: true, max_context: 200000, allow_context_up_to: 200000, max_output: 65536, allow_output_up_to: 65536,
              capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" } },
              protocol_capabilities: { reasoning_min_max_tokens: 1024 },
              credentials: [{ id: "k1", cred_type: "api_key", label: "K1", masked_value: "sk-••11", status: "active" }],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("CLI-1");
    });

    const editProvBtn = Array.from(el.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Sửa");
    expect(editProvBtn).toBeDefined();
    editProvBtn!.querySelector("button")?.click();
    await el.updateComplete;

    const provDlg = el.querySelector("#prov-dlg")!;
    const provSelect = provDlg.querySelector('nh-select[label="Reasoning kèm Tools (Chat API)"]') as HTMLElement & { value?: string };
    expect(provSelect).not.toBeNull();
    expect(provSelect.value).toBe("false");
    provSelect.dispatchEvent(new CustomEvent("nh-change", { detail: { value: "" }, bubbles: true }));
    await el.updateComplete;
    const saveProvBtn = Array.from(provDlg.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Lưu Provider");
    saveProvBtn!.querySelector("button")?.click();

    await vi.waitFor(() => {
      const patchProv = fetchMock.mock.calls.find(([u, init]) => String(u).includes("/api/providers/prov-cline") && init?.method === "PATCH");
      expect(patchProv).toBeDefined();
      const body = JSON.parse(String(patchProv![1]!.body));
      expect(body.protocol_capabilities).toEqual({ supports_auto_caching: true });
    });
    await vi.waitFor(() => {
      expect((el as unknown as { busy: boolean }).busy).toBe(false);
    });
    await el.updateComplete;

    const editLegBtn = Array.from(el.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Sửa Leg");
    expect(editLegBtn).toBeDefined();
    editLegBtn!.querySelector("button")?.click();
    await el.updateComplete;

    const legDlg = el.querySelector("#leg-dlg")!;
    const legSelect = legDlg.querySelector('nh-select[label="Reasoning kèm Tools (Chat API)"]') as HTMLElement & { value?: string };
    expect(legSelect).not.toBeNull();
    expect(legSelect.value).toBe("");
    legSelect.dispatchEvent(new CustomEvent("nh-change", { detail: { value: "true" }, bubbles: true }));
    await el.updateComplete;
    const saveLegBtn = Array.from(legDlg.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Lưu Leg");
    saveLegBtn!.querySelector("button")?.click();

    await vi.waitFor(() => {
      const patchLeg = fetchMock.mock.calls.find(([u, init]) => String(u).includes("/api/legs/CLI-1") && init?.method === "PATCH");
      expect(patchLeg).toBeDefined();
      const body = JSON.parse(String(patchLeg![1]!.body));
      expect(body.protocol_capabilities).toEqual({ reasoning_min_max_tokens: 1024, supports_chat_tools_with_reasoning: true });
    });
  });
});
