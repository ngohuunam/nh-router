import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-providers";
import "../screens/screen-studio";
import type { NhScreenProviders } from "../screens/screen-providers";
import type { NhScreenStudio } from "../screens/screen-studio";
import { syncTurnLimitPair, validateTurnLimitPair } from "../screens/screen-providers-dialogs";
import { formatErrorStageBadge, formatTurnErrorStageBadge } from "../lib/format-vi";

afterEach(() => {
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("turn-limit UI & helpers (v0.4.0)", () => {
  it("syncTurnLimitPair auto-buffers M -> max(1, M-2), clears on empty, and validates bounds", () => {
    expect(syncTurnLimitPair("", "", "20")).toBe("18");
    expect(syncTurnLimitPair("20", "18", "30")).toBe("28");
    expect(syncTurnLimitPair("20", "15", "30")).toBe("15");
    expect(syncTurnLimitPair("20", "15", "10")).toBe("8");
    expect(syncTurnLimitPair("", "", "2")).toBe("1");
    expect(syncTurnLimitPair("", "", "1")).toBe("1");
    expect(syncTurnLimitPair("20", "18", "")).toBe("");

    expect(validateTurnLimitPair("", "")).toEqual({ maxErr: "", allowErr: "" });
    expect(validateTurnLimitPair("20", "18")).toEqual({ maxErr: "", allowErr: "" });
    expect(validateTurnLimitPair("0", "1").maxErr).not.toBe("");
    expect(validateTurnLimitPair("10", "11").allowErr).toContain("10");
  });

  it("formatErrorStageBadge & formatTurnErrorStageBadge label turn limit exhaustion in Vietnamese", () => {
    const b1 = formatErrorStageBadge({ outcome_category: "gate_blocked_all", final_error_message: "Hết lượt prompt Leg (18/20)" });
    expect(b1?.label).toBe("Hết lượt prompt");
    const bGate = formatErrorStageBadge({ outcome_category: "gate_blocked_all", final_error_message: "VISION Block" });
    expect(bGate?.label).toBe("AND-Gate chặn");
    const b2 = formatErrorStageBadge({ final_error_class: "turn_limit", final_error_message: "provider cap exceeded" });
    expect(b2?.label).toBe("Hết lượt prompt");
    const b3 = formatErrorStageBadge({ outcome_category: "final_error", final_error_message: "Hết lượt prompt trên mọi key khả dụng" });
    expect(b3?.label).toBe("Hết lượt prompt");
    const bTurn = formatTurnErrorStageBadge({ error_classes: ["turn_limit"] });
    expect(bTurn).toEqual({ label: "Hết lượt prompt", variant: "warning", title: "Trong lượt có request chạm giới hạn lượt/prompt" });
    const b400 = formatErrorStageBadge({ outcome_category: "client_4xx", status_code: 400, final_error_class: "turn_limit", final_error_message: "Dừng định tuyến" });
    expect(b400?.label).toBe("Hết lượt prompt");
  });

  it("nh-screen-providers renders 3-level turn-limit badges and edits key via PATCH /api/keys/{id}", async () => {
    const patchCalls: Array<{ url: string; body: unknown }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "PATCH") {
        patchCalls.push({ url, body: JSON.parse(String(init.body || "{}")) });
        return { ok: true, json: async () => ({ ok: true, credential: { id: "cred-1", label: "Key #1 v2", max_requests_per_turn: 6, allow_requests_per_turn: 4 } }) };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{
              id: "p1", name: "Prov One", prefix: "A", base_url: "https://api.example.com",
              protocol: "openai", auth_mode: "api_key", billing_mode: "topup", status: "active",
              max_requests_per_turn: 20, allow_requests_per_turn: 18, turn_limit_error_patterns: ["max turns"],
            }],
            legs: [{
              id: "A-1", provider_id: "p1", name: "GPT-5", model_id: "gpt-5", enabled: true,
              max_context: 200000, allow_context_up_to: 200000, max_output: 16384, allow_output_up_to: 16384,
              max_requests_per_turn: 12, allow_requests_per_turn: 10,
              capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" } },
              credentials: [{ id: "cred-1", cred_type: "api_key", label: "Key #1", masked_value: "sk-••1111", status: "active", max_requests_per_turn: 6, allow_requests_per_turn: 4 }],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({}) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await el.updateComplete;
    await new Promise((r) => setTimeout(r, 15));
    await el.updateComplete;

    const text = el.textContent || "";
    expect(text).toContain("≤18/20 lượt");
    expect(text).toContain("≤6/6 lượt".replace("6/6", "4/6"));

    const coll = el.querySelector("nh-collapsible");
    expect(coll?.getAttribute("summary-meta") || "").toContain("≤10/12 lượt");

    // Trigger key edit button & save
    const btns = Array.from(el.querySelectorAll("nh-button"));
    const editKeyBtn = btns.find((b) => b.getAttribute("label") === "Sửa" && b.parentElement?.textContent?.includes("Test"));
    expect(editKeyBtn).toBeTruthy();
    editKeyBtn!.dispatchEvent(new CustomEvent("nh-click"));
    await el.updateComplete;

    const dlg = el.querySelector<HTMLElement>("#key-dlg");
    expect(dlg?.getAttribute("heading")).toBe("Sửa API Key");
    const saveBtn = Array.from(dlg!.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Lưu thay đổi");
    expect(saveBtn).toBeTruthy();
    saveBtn!.dispatchEvent(new CustomEvent("nh-click"));
    await new Promise((r) => setTimeout(r, 15));

    expect(patchCalls.some((c) => c.url.includes("/api/keys/cred-1") && (c.body as { max_requests_per_turn?: number }).max_requests_per_turn === 6)).toBe(true);
  });

  it("nh-screen-studio Inspector shows turn limit and Simulate forwards turn_request_count", async () => {
    const simBodies: Array<Record<string, unknown>> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({ version: 2, templates: [{ id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["A-1"] }], clients: [{ id: "c1", name: "Bot" }] }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "ProvA", status: "active", max_requests_per_turn: 20, allow_requests_per_turn: 18 }],
            legs: [{
              id: "A-1", name: "LegA1", provider_id: "p1", model_id: "gpt-5", enabled: true,
              max_context: 200000, allow_context_up_to: 200000, max_output: 8192, allow_output_up_to: 8192,
              max_requests_per_turn: 10, allow_requests_per_turn: 8,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
            }],
          }),
        };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/simulate")) {
        return { ok: true, json: async () => ({ draft_id: "d-sim-1", base_version: 2, draft_revision: 1, state: { templates: [{ id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["A-1"] }], leg_overrides: {}, client_assignments: {}, client_renames: {}, deleted_client_ids: [] } }) };
      }
      if (url.includes("/simulate")) {
        simBodies.push(JSON.parse(String(init?.body || "{}")));
        return { ok: true, json: async () => ({ final_status: 200, leg_id: "A-1", path_summary: "A-1", steps: [] }) };
      }
      return { ok: true, json: async () => ({}) };
    }));

    const el = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(el);
    await el.updateComplete;
    await new Promise((r) => setTimeout(r, 15));
    await el.updateComplete;

    expect(el.textContent || "").toContain("≤ 8/10 lượt");
    const simDlg = el.querySelector<HTMLElement>("#studio-sim-dlg");
    const turnField = Array.from(simDlg!.querySelectorAll("nh-form-field")).find((f) => f.getAttribute("label")?.includes("Số lượt đã gọi"));
    expect(turnField).toBeTruthy();
    turnField!.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "18" } }));
    await el.updateComplete;

    const runBtn = Array.from(simDlg!.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Chạy mô phỏng");
    runBtn!.dispatchEvent(new CustomEvent("nh-click"));
    await new Promise((r) => setTimeout(r, 15));

    expect(simBodies.length).toBe(1);
    expect(simBodies[0].turn_request_count).toBe(18);
  });

  it("nh-screen-studio Inspector toggles per-template stop_on_turn_limit via set_attribute", async () => {
    const opCalls: Array<{ tool: string; args: Record<string, unknown> }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 5,
            templates: [
              { id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["A-1"], stop_on_turn_limit: false },
              { id: "tpl-2", name: "Strict", sort_order: 1, leg_ids: ["B-1"], stop_on_turn_limit: true },
            ],
            clients: [{ id: "c1", name: "Bot" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "ProvA", status: "active" }],
            legs: [
              {
                id: "A-1", name: "LegA1", provider_id: "p1", model_id: "gpt-5", enabled: true,
                max_context: 200000, allow_context_up_to: 200000, max_output: 8192, allow_output_up_to: 8192,
                capabilities: { TEXT: { supported: true, mode: "allow" } },
                error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
              },
              {
                id: "B-1", name: "LegB1", provider_id: "p1", model_id: "gpt-5-mini", enabled: true,
                max_context: 200000, allow_context_up_to: 200000, max_output: 8192, allow_output_up_to: 8192,
                capabilities: { TEXT: { supported: true, mode: "allow" } },
                error_script_preset: "standard", error_script: {}, credentials: [{ id: "k2", status: "active" }],
              },
            ],
          }),
        };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && url.endsWith("/ops")) {
        const body = JSON.parse(String(init.body || "{}"));
        opCalls.push(body);
        return { ok: true, json: async () => ({ draft_revision: 2, template_id: "tpl-1" }) };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/diff")) {
        return {
          ok: true,
          json: async () => ({
            draft_id: "d-tpl-1", base_version: 5, draft_revision: 1,
            state: {
              templates: [
                { id: "tpl-1", name: "Main", sort_order: 0, leg_ids: ["A-1"], stop_on_turn_limit: false },
                { id: "tpl-2", name: "Strict", sort_order: 1, leg_ids: ["B-1"], stop_on_turn_limit: true },
              ],
              leg_overrides: {}, client_assignments: {}, client_renames: {}, deleted_client_ids: [],
            },
          }),
        };
      }
      if (url.includes("/diff")) {
        return { ok: true, json: async () => ({ draft_revision: 2, changes_count: 1, summary_lines: ["Dừng 400"] }) };
      }
      return { ok: true, json: async () => ({}) };
    }));

    const el = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(el);
    await el.updateComplete;
    await new Promise((r) => setTimeout(r, 15));
    await el.updateComplete;

    const insp = el.querySelector(".nh-studio-inspector")!;
    const sw1 = insp.querySelector('nh-form-field[label="Trả HTTP 400 khi hết lượt (dừng dây)"]') as HTMLElement & { checked: boolean };
    expect(sw1).toBeTruthy();
    expect(sw1.checked).toBe(false);

    // Selecting template 2 updates Inspector switch to checked=true
    const sel = insp.querySelector('select[aria-label="Chọn dây định tuyến"]') as HTMLSelectElement;
    expect(sel).toBeTruthy();
    sel.value = "tpl-2";
    sel.dispatchEvent(new Event("change"));
    await el.updateComplete;
    const sw2 = insp.querySelector('nh-form-field[label="Trả HTTP 400 khi hết lượt (dừng dây)"]') as HTMLElement & { checked: boolean };
    expect(sw2.checked).toBe(true);

    // Switch back to tpl-1 and toggle ON
    sel.value = "tpl-1";
    sel.dispatchEvent(new Event("change"));
    await el.updateComplete;
    const swToggle = insp.querySelector('nh-form-field[label="Trả HTTP 400 khi hết lượt (dừng dây)"]')!;
    swToggle.dispatchEvent(new CustomEvent("nh-change", { detail: { checked: true } }));
    await new Promise((r) => setTimeout(r, 15));
    await el.updateComplete;

    expect(opCalls.length).toBe(1);
    expect(opCalls[0]).toEqual({
      tool: "set_attribute",
      args: { template_id: "tpl-1", attr: "stop_on_turn_limit", value: true },
    });
  });
});
