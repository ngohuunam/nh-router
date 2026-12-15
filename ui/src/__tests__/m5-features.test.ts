import { afterEach, describe, expect, it, vi } from "vitest";
import { render } from "lit";
import { hookToFormDraft, renderHookInspector } from "../screens/screen-studio-chain";
import {
  expandTemplateLegIds,
  extractLegIds,
  getChainItems,
  setActiveDraft,
  wouldSubchainCreateCycle,
  type DraftTemplate,
} from "../lib/draft-store";
import "../screens/screen-clients";
import { analyzeClientSlotGate } from "../screens/screen-clients";
import "../screens/screen-providers";
import type { NhScreenProviders } from "../screens/screen-providers";
import { formatExtraHeadersText, parseExtraHeadersText } from "../screens/screen-providers-dialogs";
import "../screens/screen-studio";
import type { NhScreenStudio } from "../screens/screen-studio";
import { handleChainItemPointerDown } from "../screens/screen-studio-drag";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  setActiveDraft(null);
  document.body.innerHTML = "";
  localStorage.clear();
  sessionStorage.clear();
  resetWorkspaceConfigForTests();
});

describe("M5 Feature Suite (Items 1, 2, 3, 5)", () => {
  it("explains terminal hook scope locally and preserves the parent-chain exception", () => {
    const tpl: DraftTemplate = {
      id: "child", name: "Child", sort_order: 0, leg_ids: ["A-1"],
      items: [
        { type: "leg", leg_id: "A-1" },
        { type: "hook", id: "tail", hook_type: "set_headers", headers: { "X-Child": "1" } },
      ],
    };
    const hook = getChainItems(tpl)[1]!;
    if (hook.type !== "hook") throw new Error("Expected terminal hook fixture");
    const host = document.createElement("div");
    document.body.appendChild(host);
    const inspector = (index: number) => renderHookInspector({
      tpl, index, hookDraft: hookToFormDraft(hook), busy: false,
      onChange: () => {}, onSave: () => {}, onRemove: () => {},
    });
    render(inspector(1), host);
    const note = host.querySelector('nh-note-box[heading="Hook ở cuối template này"]');
    expect(note).not.toBeNull();
    expect(note!.getAttribute("variant")).toBe("info");
    const message = note!.getAttribute("message")!;
    expect(message).toContain("Khi chạy riêng template này");
    expect(message).toContain("leg tiếp theo trong dây cha");
    expect(message).toContain("Chỉ di chuyển");
    expect(host.querySelector('nh-note-box[variant="warning"]')).toBeNull();
    tpl.items = [hook, { type: "leg", leg_id: "A-1" }];
    render(inspector(0), host);
    expect(host.querySelector("nh-note-box")).toBeNull();
  });
  it("Item 1: Provider UA 3-mode & custom headers parse/validate cleanly and preserve raw_extra keys like issuer_scope", async () => {
    expect(parseExtraHeadersText("")).toEqual({ headers: {}, error: "" });
    expect(parseExtraHeadersText("X-Test: a:b\nAccept-Language: vi")).toEqual({
      headers: { "X-Test": "a:b", "Accept-Language": "vi" },
      error: "",
    });
    expect(parseExtraHeadersText('{"X-Json":"123"}')).toEqual({
      headers: { "X-Json": "123" },
      error: "",
    });
    expect(parseExtraHeadersText("InvalidLineNoColon").error).not.toBe("");
    expect(parseExtraHeadersText("Bad Name: 1").error).not.toBe("");
    expect(formatExtraHeadersText({ "X-A": "1", "X-B": 2 })).toBe("X-A: 1\nX-B: 2");

    const patchCalls: Array<{ url: string; body: Record<string, unknown> }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{
              id: "prov-xingchi",
              name: "Xingchi",
              prefix: "XING",
              base_url: "https://api.example-relay.invalid",
              protocol: "openai_responses",
              auth_mode: "api_key",
              billing_mode: "subscription",
              status: "active",
              extra: {
                issuer_scope: "enterprise-vip",
                ua_mode: "fallback",
                user_agent: "OldUA/1.0",
                headers: { "X-Legacy": "old" },
              },
            }],
            legs: [],
          }),
        };
      }
      if (init?.method === "PATCH") {
        patchCalls.push({ url, body: JSON.parse(String(init.body || "{}")) });
        return { ok: true, json: async () => ({ ok: true }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Xingchi");
    });

    const editBtn = Array.from(el.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Sửa")!;
    editBtn.querySelector("button")!.click();
    await el.updateComplete;

    const dlg = el.querySelector("#prov-dlg")!;
    const uaSelect = Array.from(dlg.querySelectorAll("nh-select")).find((s) => s.getAttribute("label") === "Chế độ User-Agent")!;
    uaSelect.dispatchEvent(new CustomEvent("nh-change", { detail: { value: "override" } }));

    const uaField = Array.from(dlg.querySelectorAll("nh-form-field")).find((f) => f.getAttribute("label") === "User-Agent cấu hình")!;
    uaField.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "HermesAgent/1.0" } }));

    const hdrField = Array.from(dlg.querySelectorAll("nh-form-field")).find((f) => f.getAttribute("label")?.includes("Headers tùy chỉnh"))!;
    // First set invalid header -> save button disabled
    hdrField.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "bad-header-line" } }));
    await el.updateComplete;
    const saveBtn = Array.from(dlg.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Lưu Provider")! as HTMLElement & { disabled?: boolean };
    expect(saveBtn.disabled).toBe(true);

    // Fix to valid header -> save enabled and sends merged extra preserving issuer_scope & stripping legacy headers
    hdrField.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "X-Client: hermes\nX-Region: ap-sg" } }));
    await el.updateComplete;
    await (saveBtn as unknown as { updateComplete: Promise<boolean> }).updateComplete;
    expect(saveBtn.disabled).toBe(false);
    saveBtn.querySelector("button")!.click();

    await vi.waitFor(() => {
      expect(patchCalls.length).toBe(1);
    });
    expect(patchCalls[0].url).toContain("/api/providers/prov-xingchi");
    expect(patchCalls[0].body.extra).toEqual({
      issuer_scope: "enterprise-vip",
      ua_mode: "override",
      user_agent: "HermesAgent/1.0",
      extra_headers: { "X-Client": "hermes", "X-Region": "ap-sg" },
    });
  });

  it.each(["headers", "extra_headers"])("clears saved Provider UA and %s while keeping override", async (key) => {
    const provider = {
      id: "p-clear", name: "ClearUA", prefix: "CU", base_url: "https://provider.invalid",
      protocol: "openai", auth_mode: "api_key", billing_mode: "subscription", status: "active",
      extra: { ua_mode: "override", user_agent: "Old/1", [key]: { "X-Old": "old" }, issuer_scope: "keep" },
    };
    const patches: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "PATCH") patches.push(JSON.parse(String(init.body)).extra);
      return { ok: true, json: async () => url.includes("/api/routing/catalog") ? { providers: [provider], legs: [] } : {} };
    }));
    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => expect(el.textContent).toContain(provider.name));
    el.querySelector<HTMLButtonElement>('nh-button[label="Sửa"] button')!.click();
    await el.updateComplete;
    const dialog = el.querySelector("#prov-dlg")!;
    for (const label of ["User-Agent cấu hình", "Headers tùy chỉnh"]) {
      const field = dialog.querySelector(`nh-form-field[label^="${label}"]`)!;
      field.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "  " } }));
    }
    await el.updateComplete;
    dialog.querySelector<HTMLButtonElement>('nh-button[label="Lưu Provider"] button')!.click();
    await vi.waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toEqual({ ua_mode: "override", user_agent: null, extra_headers: {}, issuer_scope: "keep" });
  });

  it("Item 2: Key status badges (active/cooldown/dead/disabled), last_error, Kích hoạt lại button, and _testKey reload", async () => {
    let credsState = [
      { id: "c-act", cred_type: "api_key", label: "Key Active", masked_value: "sk-••1111", status: "active" },
      { id: "c-dead", cred_type: "api_key", label: "Key Dead", masked_value: "sk-••2222", status: "dead", last_error: "403 client_not_allowed" },
      { id: "c-cd", cred_type: "api_key", label: "Key Cooldown", masked_value: "sk-••3333", status: "cooldown", cooldown_until: null, last_error: "429 rate limited" },
      { id: "c-dis", cred_type: "api_key", label: "Key Disabled", masked_value: "sk-••4444", status: "disabled" },
    ];
    let catalogLoads = 0;
    const patchCalls: Array<{ url: string; body: Record<string, unknown> }> = [];
    const testCalls: string[] = [];

    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog") && (!init?.method || init.method === "GET")) {
        catalogLoads += 1;
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", prefix: "X", base_url: "https://api.example.com", protocol: "openai", auth_mode: "api_key", billing_mode: "topup", status: "active" }],
            legs: [{
              id: "X-1", provider_id: "p1", name: "X-1", model_id: "gpt-5", enabled: true, max_context: 200000,
              credentials: credsState,
            }],
          }),
        };
      }
      if (url.includes("/api/keys/c-dead") && init?.method === "PATCH") {
        patchCalls.push({ url, body: JSON.parse(String(init.body || "{}")) });
        credsState = credsState.map((c) => (c.id === "c-dead" ? { ...c, status: "active", last_error: "" } : c));
        return { ok: true, json: async () => ({ ok: true }) };
      }
      if (url.includes("/api/keys/c-cd/test") && init?.method === "POST") {
        testCalls.push(url);
        credsState = credsState.map((c) => (c.id === "c-cd" ? { ...c, status: "active", last_error: "" } : c));
        return { ok: true, json: async () => ({ ok: true, reactivated: true, latency_ms: 120 }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector('[data-cred-id="c-dead"]')).not.toBeNull();
    });

    const deadRow = el.querySelector('[data-cred-id="c-dead"]')!;
    expect(deadRow.textContent).toContain("Dead");
    expect(deadRow.querySelector(".nh-key-item__error")?.textContent).toContain("403 client_not_allowed");
    const reactivateBtn = Array.from(deadRow.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Kích hoạt lại")!;
    expect(reactivateBtn).toBeTruthy();
    // Sibling invariant in .nh-row-wrap
    expect(reactivateBtn.parentElement?.textContent).toContain("Sửa");
    expect(reactivateBtn.parentElement?.textContent).toContain("Test");

    const actRow = el.querySelector('[data-cred-id="c-act"]')!;
    expect(actRow.textContent).toContain("Active");
    expect(Array.from(actRow.querySelectorAll("nh-button")).some((b) => b.getAttribute("label") === "Kích hoạt lại")).toBe(false);

    const disRow = el.querySelector('[data-cred-id="c-dis"]')!;
    expect(disRow.textContent).toContain("Đã tắt");

    // Click "Kích hoạt lại" on c-dead -> PATCH { status: "active" } + reload
    const loadsBeforeReactivate = catalogLoads;
    reactivateBtn.querySelector("button")!.click();
    await vi.waitFor(() => {
      expect(patchCalls.length).toBe(1);
      expect(catalogLoads).toBeGreaterThan(loadsBeforeReactivate);
    });
    expect(patchCalls[0]).toEqual({ url: "/api/keys/c-dead", body: { status: "active" } });
    await vi.waitFor(() => {
      expect(el.querySelector('[data-cred-id="c-dead"]')?.getAttribute("data-cred-status")).toBe("active");
      expect(el.querySelector('[data-cred-id="c-dead"] .nh-key-item__error')).toBeNull();
    });

    // Click "Test" on c-cd -> POST /api/keys/c-cd/test -> reloads catalog and clears cooldown/error
    const loadsBeforeTest = catalogLoads;
    const cdRow = el.querySelector('[data-cred-id="c-cd"]')!;
    const testBtn = Array.from(cdRow.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Test")!;
    testBtn.querySelector("button")!.click();
    await vi.waitFor(() => {
      expect(testCalls.length).toBe(1);
      expect(catalogLoads).toBeGreaterThan(loadsBeforeTest);
      expect(el.querySelector('[data-cred-id="c-cd"]')?.getAttribute("data-cred-status")).toBe("active");
    });
  });

  it("Items 3 & 5 helpers: backward-compatible getChainItems, cycle detection (including diamond DAG allowance), and Clients slot gate", () => {
    const legacyTpl: DraftTemplate = { id: "t-leg", name: "Legacy", sort_order: 0, leg_ids: ["L1", "L2"] };
    expect(getChainItems(legacyTpl)).toEqual([
      { type: "leg", leg_id: "L1" },
      { type: "leg", leg_id: "L2" },
    ]);
    expect(extractLegIds(getChainItems(legacyTpl))).toEqual(["L1", "L2"]);

    // Cycle & diamond DAG tests
    const templates: DraftTemplate[] = [
      { id: "A", name: "Main", sort_order: 0, leg_ids: ["L1"], items: [{ type: "leg", leg_id: "L1" }, { type: "template", template_id: "B" }] },
      { id: "B", name: "SubB", sort_order: 1, leg_ids: ["L2"], items: [{ type: "template", template_id: "Shared" }, { type: "leg", leg_id: "L2" }] },
      { id: "C", name: "SubC", sort_order: 2, leg_ids: [], items: [{ type: "template", template_id: "Shared" }] },
      { id: "Shared", name: "Shared", sort_order: 3, leg_ids: ["L3"], items: [{ type: "hook", hook_type: "override_ua", ua_mode: "override", user_agent: "X/1" }, { type: "leg", leg_id: "L3" }] },
    ];
    expect(wouldSubchainCreateCycle(templates, "A", "A")).toBe(true);
    expect(wouldSubchainCreateCycle(templates, "B", "A")).toBe(true);
    expect(wouldSubchainCreateCycle(templates, "Shared", "A")).toBe(true);
    expect(wouldSubchainCreateCycle(templates, "Shared", "B")).toBe(true);
    // Diamond: A already has B->Shared, adding C (which also uses Shared) is NOT a cycle
    expect(wouldSubchainCreateCycle(templates, "A", "C")).toBe(false);

    expect(expandTemplateLegIds("A", templates)).toEqual(["L1", "L3", "L2"]);

    // Cycle safety in malformed circular graph
    const cyclic: DraftTemplate[] = [
      { id: "X", name: "X", sort_order: 0, leg_ids: ["LX"], items: [{ type: "leg", leg_id: "LX" }, { type: "template", template_id: "Y" }] },
      { id: "Y", name: "Y", sort_order: 1, leg_ids: [], items: [{ type: "template", template_id: "X" }] },
    ];
    expect(expandTemplateLegIds("X", cyclic)).toEqual(["LX"]);

    // analyzeClientSlotGate with nested sub-chain + hook + cycle protection
    const gateOk = analyzeClientSlotGate(
      true,
      "VISION",
      "A",
      "A",
      templates,
      [
        { id: "L1", provider_id: "p1", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "block" } }, credentials: [{ status: "active" }] },
        { id: "L2", provider_id: "p1", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "block" } }, credentials: [{ status: "active" }] },
        { id: "L3", provider_id: "p1", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" } }, credentials: [{ status: "active" }] },
      ],
      { p1: "active" },
    );
    expect(gateOk.kind).toBe("ok");

    const gateUnassigned = analyzeClientSlotGate(
      true,
      "VISION",
      "",
      "A",
      templates,
      [
        { id: "L1", provider_id: "p1", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "block" } }, credentials: [{ status: "active" }] },
        { id: "L3", provider_id: "p1", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" } }, credentials: [{ status: "active" }] },
      ],
      { p1: "active" },
    );
    expect(gateUnassigned.kind).toBe("unassigned_but_leg_allows");
    expect(gateUnassigned.suggestedTemplateId).toBe("A");
  });

  it("Items 3 & 5 Studio UI: add/edit/reorder/delete Hook & Sub-chain nodes, cycle exclusion in picker, and mixed drag", async () => {
    const opCalls: Array<{ tool: string; args: Record<string, unknown> }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 3,
            templates: [
              { id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"] },
              { id: "tpl-sub", name: "BackupSub", sort_order: 1, leg_ids: ["B-1"] },
            ],
            clients: [{ id: "c1", name: "Bot" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", status: "active" }],
            legs: [
              { id: "A-1", name: "LegA", provider_id: "p1", model_id: "m1", enabled: true, max_context: 200000, allow_context_up_to: 200000, capabilities: { TEXT: { supported: true, mode: "allow" } }, error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }] },
              { id: "B-1", name: "LegB", provider_id: "p1", model_id: "m2", enabled: true, max_context: 200000, allow_context_up_to: 200000, capabilities: { TEXT: { supported: true, mode: "allow" } }, error_script_preset: "standard", error_script: {}, credentials: [{ id: "k2", status: "active" }] },
            ],
          }),
        };
      }
      if (url.includes("/ops")) {
        opCalls.push(JSON.parse(String(init?.body || "{}")));
        return { ok: true, json: async () => ({ draft_revision: opCalls.length + 1 }) };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/diff")) {
        return {
          ok: true,
          json: async () => ({
            draft_id: "d-chain",
            base_version: 3,
            draft_revision: 1,
            state: {
              templates: [
                { id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"] },
                { id: "tpl-sub", name: "BackupSub", sort_order: 1, leg_ids: ["B-1"] },
              ],
              leg_overrides: {},
              client_assignments: {},
              client_renames: {},
              deleted_client_ids: [],
            },
          }),
        };
      }
      if (url.includes("/diff")) {
        return { ok: true, json: async () => ({ draft_revision: opCalls.length + 1, changes_count: opCalls.length, summary_lines: ["Updated chain"] }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => {
      expect(studio.querySelectorAll("nh-collapsible").length).toBe(2);
      const hasHookPop = Array.from(studio.querySelectorAll("nh-popover")).some(
        (p) => p.getAttribute("trigger-label") === "+ Hook",
      );
      expect(hasHookPop).toBe(true);
    });

    const lanes = Array.from(studio.querySelectorAll("nh-collapsible"));
    const mainLane = lanes[0]!;
    const subLane = lanes[1]!;

    // 1. Hooks append like legs, then move freely through the mixed chain.
    const hookPopover = Array.from(mainLane.querySelectorAll("nh-popover")).find(
      (p) => p.getAttribute("trigger-label") === "+ Hook",
    )! as HTMLElement & { items: Array<{ id: string; label: string; description: string }> };
    expect(hookPopover.items.map((item) => item.id)).toEqual(["override_ua", "set_headers", "time_lock", "cache_hit_guard"]);
    expect(hookPopover.items.every((item) => item.description.includes("Thêm cuối dây"))).toBe(true);
    hookPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "override_ua" }, bubbles: true }));
    await vi.waitFor(() => {
      expect(mainLane.querySelector('[data-chain-type="hook"]')?.getAttribute("data-chain-index")).toBe("1");
    });
    expect(studio.querySelector('[data-inspector-kind="hook"]')).not.toBeNull();
    expect(studio.querySelector('nh-note-box[heading="Hook ở cuối template này"]')).not.toBeNull();
    expect(mainLane.querySelector<HTMLButtonElement>('[aria-label="Đưa Hook sang phải"]')!.disabled).toBe(true);
    expect(opCalls.at(-1)?.args.value).toEqual([
      { type: "leg", leg_id: "A-1" },
      expect.objectContaining({ type: "hook", hook_type: "override_ua" }),
    ]);
    mainLane.querySelector<HTMLButtonElement>('[aria-label="Đưa Hook sang trái"]')!.click();
    await vi.waitFor(() => {
      expect(mainLane.querySelector('[data-chain-type="hook"]')?.getAttribute("data-chain-index")).toBe("0");
    });
    expect(mainLane.querySelector<HTMLButtonElement>('[aria-label="Đưa Hook sang trái"]')!.disabled).toBe(true);
    expect(studio.querySelector('nh-note-box[heading="Hook ở cuối template này"]')).toBeNull();

    // Edit Hook UA & headers in Inspector and save
    const insp = studio.querySelector(".nh-studio-inspector")!;
    const uaInput = Array.from(insp.querySelectorAll("nh-form-field")).find((f) => f.getAttribute("label") === "User-Agent")!;
    uaInput.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "codex_cli_rs/0.39.0" } }));
    const hdrInput = Array.from(insp.querySelectorAll("nh-form-field")).find((f) => f.getAttribute("label")?.includes("Headers"))!;
    hdrInput.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "X-Hook: active" } }));
    await studio.updateComplete;
    const saveHookBtn = Array.from(insp.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Lưu Hook")! as HTMLElement & { disabled?: boolean; updateComplete: Promise<boolean> };
    await saveHookBtn.updateComplete;
    saveHookBtn.querySelector("button")!.click();
    await vi.waitFor(() => {
      expect(mainLane.querySelector('[data-chain-type="hook"]')?.textContent).toContain("codex_cli_rs/0.39.0");
    });

    // 2. Add Sub-chain BackupSub to Main lane
    const subPopover = Array.from(mainLane.querySelectorAll("nh-popover")).find(
      (p) => p.getAttribute("trigger-label") === "+ Dây con",
    )! as HTMLElement & { items: Array<{ id: string }> };
    // Self (tpl-main) must be excluded from Main's + Dây con picker
    expect(subPopover.items.map((x) => x.id)).toEqual(["tpl-sub"]);
    subPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "tpl-sub" }, bubbles: true }));
    await vi.waitFor(() => {
      expect(mainLane.querySelector('[data-chain-type="template"]')).not.toBeNull();
    });
    expect(mainLane.querySelector('[data-chain-type="template"]')?.textContent).toContain("BackupSub");
    expect(mainLane.querySelector('[data-chain-type="template"]')?.textContent).toContain("1 leg");

    // Now BackupSub's + Dây con picker MUST exclude both self (tpl-sub) AND tpl-main (would create cycle!)
    await studio.updateComplete;
    const subLanePicker = Array.from(subLane.querySelectorAll("nh-popover")).find(
      (p) => p.getAttribute("trigger-label") === "+ Dây con",
    )! as HTMLElement & { items: Array<{ id: string }>; disabled: boolean };
    expect(subLanePicker.items.length).toBe(0);

    // 3. Native buttons must receive Enter/Space without the card cancelling activation.
    const moveRightBtn = mainLane.querySelector<HTMLButtonElement>('[data-chain-type="hook"] button[aria-label="Đưa Hook sang phải"]')!;
    const subMoveBtn = mainLane.querySelector<HTMLButtonElement>('[data-chain-type="template"] button[aria-label="Đưa Dây con sang trái"]')!;
    for (const button of [moveRightBtn, subMoveBtn]) {
      for (const key of ["Enter", " "]) {
        const event = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
        button.dispatchEvent(event);
        expect(event.defaultPrevented).toBe(false);
      }
    }
    moveRightBtn.click();
    await vi.waitFor(() => {
      const types = Array.from(mainLane.querySelectorAll(".nh-studio-chain-item")).map((el) =>
        el.querySelector("[data-chain-type]")?.getAttribute("data-chain-type") ?? "leg",
      );
      expect(types).toEqual(["leg", "hook", "template"]);
    });

    // 4. Open sub-template via Inspector button
    mainLane.querySelector<HTMLElement>('[data-chain-type="template"]')!.click();
    await studio.updateComplete;
    const subInsp = studio.querySelector('[data-inspector-kind="subchain"]')!;
    expect(subInsp).not.toBeNull();
    const openSubBtn = Array.from(subInsp.querySelectorAll("nh-button")).find((b) => b.getAttribute("label")?.includes("Mở dây này"))!;
    openSubBtn.querySelector("button")!.click();
    await studio.updateComplete;
    expect(studio.querySelector('[data-tpl-header="tpl-sub"]')).not.toBeNull();

    // 5. Delete Hook node
    const delHookBtn = mainLane.querySelector<HTMLButtonElement>('[data-chain-type="hook"] button[aria-label="Xóa Hook"]')!;
    delHookBtn.click();
    await vi.waitFor(() => {
      expect(mainLane.querySelector('[data-chain-type="hook"]')).toBeNull();
    });

    // Headers also append while an earlier node is selected; arrows cross sub-chains too.
    mainLane.querySelector('nh-leg-card')!.dispatchEvent(new CustomEvent("nh-leg-select", { bubbles: true }));
    hookPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "set_headers" }, bubbles: true }));
    await vi.waitFor(() => {
      expect(mainLane.querySelector('[data-chain-type="hook"]')?.getAttribute("data-chain-index")).toBe("2");
    });
    expect(opCalls.at(-1)?.args.value).toEqual([
      { type: "leg", leg_id: "A-1" },
      { type: "template", template_id: "tpl-sub" },
      expect.objectContaining({ type: "hook", hook_type: "set_headers", headers: {} }),
    ]);
    mainLane.querySelector<HTMLButtonElement>('[aria-label="Đưa Hook sang trái"]')!.click();
    await vi.waitFor(() => {
      expect(mainLane.querySelector('[data-chain-type="hook"]')?.getAttribute("data-chain-index")).toBe("1");
    });
    expect(opCalls.at(-1)?.args.value).toEqual([
      { type: "leg", leg_id: "A-1" },
      expect.objectContaining({ type: "hook", hook_type: "set_headers" }),
      { type: "template", template_id: "tpl-sub" },
    ]);

    // 6. Test mixed drag helper handleChainItemPointerDown directly
    const chainEl = document.createElement("div");
    const mkNode = (cls: string, left: number) => {
      const wrap = document.createElement("div");
      wrap.className = "nh-studio-chain-item";
      wrap.getBoundingClientRect = () => ({ top: 0, bottom: 80, left, right: left + 100, width: 100, height: 80, x: left, y: 0, toJSON: () => ({}) } as DOMRect);
      const h = document.createElement("button");
      h.className = cls;
      wrap.appendChild(h);
      chainEl.appendChild(wrap);
      return h;
    };
    const hHook = mkNode("nh-chain-node__handle", 0);
    mkNode("nh-leg-card__handle", 100);
    const dragged: Array<[number, number]> = [];
    handleChainItemPointerDown(
      { target: hHook, clientX: 20, clientY: 20, preventDefault() {} } as unknown as PointerEvent,
      chainEl,
      (fromIdx, toIdx) => dragged.push([fromIdx, toIdx]),
    );
    window.dispatchEvent(new MouseEvent("pointerup", { clientX: 180, clientY: 20 }) as unknown as PointerEvent);
    expect(dragged).toEqual([[0, 1]]);
  });

  it("Regression (Finding 1 - move drift): moving h0 right while h1 is selected & edited keeps h1 selected at index 0 and saves without overwriting h0", async () => {
    const initialItems = [
      { type: "hook", hook_type: "override_ua", id: "h0", ua_mode: "override", user_agent: "UA-0" },
      { type: "hook", hook_type: "set_headers", id: "h1", headers: { "X-Init": "1" } },
      { type: "leg", leg_id: "A-1" },
    ];
    const opCalls: Array<{ tool: string; args: Record<string, unknown> }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 4,
            templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"], items: structuredClone(initialItems) }],
            clients: [{ id: "c1", name: "Bot" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", status: "active" }],
            legs: [{
              id: "A-1", name: "LegA", provider_id: "p1", model_id: "m1", enabled: true,
              max_context: 200000, allow_context_up_to: 200000,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
            }],
          }),
        };
      }
      if (url.includes("/ops")) {
        opCalls.push(JSON.parse(String(init?.body || "{}")));
        return { ok: true, json: async () => ({ draft_revision: opCalls.length + 1 }) };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/diff")) {
        return {
          ok: true,
          json: async () => ({
            draft_id: "d-move-drift",
            base_version: 4,
            draft_revision: 1,
            state: {
              templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"], items: structuredClone(initialItems) }],
              leg_overrides: {},
              client_assignments: {},
              client_renames: {},
              deleted_client_ids: [],
            },
          }),
        };
      }
      if (url.includes("/diff")) {
        return { ok: true, json: async () => ({ draft_revision: opCalls.length + 1, changes_count: opCalls.length, summary_lines: ["Moved"] }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => {
      expect(studio.querySelectorAll('[data-chain-type="hook"]').length).toBe(2);
    });

    // Select h1 (index 1) and edit its headers in hookDraft without saving yet
    const h1Node = studio.querySelector<HTMLElement>('[data-chain-type="hook"][data-chain-index="1"]')!;
    h1Node.click();
    await studio.updateComplete;

    const insp = studio.querySelector(".nh-studio-inspector")!;
    const hdrField = Array.from(insp.querySelectorAll("nh-form-field")).find((f) => f.getAttribute("label")?.includes("Headers"))!;
    hdrField.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "X-Updated: 2" } }));
    await studio.updateComplete;

    // Move h0 (index 0) right -> chain becomes [h1, h0, A-1]
    const h0MoveRight = studio.querySelector<HTMLButtonElement>('[data-chain-type="hook"][data-chain-index="0"] button[aria-label="Đưa Hook sang phải"]')!;
    h0MoveRight.click();
    await vi.waitFor(() => {
      expect(opCalls.length).toBe(1);
    });
    await studio.updateComplete;

    // h1 must now be selected at index 0, h0 unselected at index 1, and Inspector still holds h1's draft
    const movedNodes = studio.querySelectorAll('[data-chain-type="hook"]');
    expect(movedNodes[0]?.getAttribute("aria-pressed")).toBe("true");
    expect(movedNodes[0]?.textContent).toContain("X-Init");
    expect(movedNodes[1]?.getAttribute("aria-pressed")).toBe("false");
    expect(movedNodes[1]?.textContent).toContain("UA-0");
    expect(studio.querySelector('[data-inspector-kind="hook"]')?.textContent).toContain("Hook bước #1");

    // Click "Lưu Hook" -> must update h1 (index 0) with X-Updated: 2 and leave h0 (UA-0) untouched!
    const saveHookBtn = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-button")).find(
      (b) => b.getAttribute("label") === "Lưu Hook",
    )! as HTMLElement & { updateComplete: Promise<boolean> };
    await saveHookBtn.updateComplete;
    saveHookBtn.querySelector("button")!.click();
    await vi.waitFor(() => {
      expect(opCalls.length).toBe(2);
    });

    const savedItems = opCalls[1]!.args.value as Array<Record<string, unknown>>;
    expect(savedItems).toEqual([
      { type: "hook", hook_type: "set_headers", id: "h1", headers: { "X-Updated": "2" } },
      { type: "hook", hook_type: "override_ua", id: "h0", ua_mode: "override", user_agent: "UA-0" },
      { type: "leg", leg_id: "A-1" },
    ]);
  });

  it("Regression (Finding 1 - delete drift): deleting earlier hook or leg decrements selectedChainNode.index, and deleting selected node clears Hook Inspector", async () => {
    const initialItems = [
      { type: "hook", hook_type: "override_ua", id: "h0", ua_mode: "override", user_agent: "UA-0" },
      { type: "leg", leg_id: "A-1" },
      { type: "hook", hook_type: "set_headers", id: "h1", headers: { "X-Keep": "yes" } },
    ];
    const opCalls: Array<{ tool: string; args: Record<string, unknown> }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 5,
            templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"], items: structuredClone(initialItems) }],
            clients: [{ id: "c1", name: "Bot" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", status: "active" }],
            legs: [{
              id: "A-1", name: "LegA", provider_id: "p1", model_id: "m1", enabled: true,
              max_context: 200000, allow_context_up_to: 200000,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
            }],
          }),
        };
      }
      if (url.includes("/ops")) {
        opCalls.push(JSON.parse(String(init?.body || "{}")));
        return { ok: true, json: async () => ({ draft_revision: opCalls.length + 1 }) };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/diff")) {
        return {
          ok: true,
          json: async () => ({
            draft_id: "d-del-drift",
            base_version: 5,
            draft_revision: 1,
            state: {
              templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"], items: structuredClone(initialItems) }],
              leg_overrides: {},
              client_assignments: {},
              client_renames: {},
              deleted_client_ids: [],
            },
          }),
        };
      }
      if (url.includes("/diff")) {
        return { ok: true, json: async () => ({ draft_revision: opCalls.length + 1, changes_count: opCalls.length, summary_lines: ["Removed"] }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => {
      expect(studio.querySelectorAll('[data-chain-type="hook"]').length).toBe(2);
    });

    // Select h1 (index 2) and edit its headers in hookDraft
    studio.querySelector<HTMLElement>('[data-chain-type="hook"][data-chain-index="2"]')!.click();
    await studio.updateComplete;
    const hdrField = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
      (f) => f.getAttribute("label")?.includes("Headers"),
    )!;
    hdrField.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "X-Edited: preserved" } }));
    await studio.updateComplete;

    // 1. Delete earlier hook h0 (index 0) -> h1 shifts from index 2 -> 1, Hook Inspector stays on h1 with edited draft!
    studio.querySelector<HTMLButtonElement>('[data-chain-type="hook"][data-chain-index="0"] button[aria-label="Xóa Hook"]')!.click();
    await vi.waitFor(() => {
      expect(opCalls.length).toBe(1);
    });
    await studio.updateComplete;

    expect(studio.querySelector('[data-inspector-kind="hook"]')?.textContent).toContain("Hook bước #2");
    const hdrAfterHookDel = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
      (f) => f.getAttribute("label")?.includes("Headers"),
    ) as HTMLElement & { value: string };
    expect(hdrAfterHookDel.value).toBe("X-Edited: preserved");

    // 2. Remove earlier leg A-1 (now at index 0) via nh-leg-card remove event (_removeLeg) -> h1 shifts 1 -> 0!
    const legCard = studio.querySelector("nh-leg-card")!;
    legCard.dispatchEvent(new CustomEvent("nh-leg-remove", { bubbles: true }));
    await vi.waitFor(() => {
      expect(opCalls.length).toBe(2);
    });
    await studio.updateComplete;

    expect(studio.querySelector('[data-inspector-kind="hook"]')?.textContent).toContain("Hook bước #1");
    const hdrAfterLegDel = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
      (f) => f.getAttribute("label")?.includes("Headers"),
    ) as HTMLElement & { value: string };
    expect(hdrAfterLegDel.value).toBe("X-Edited: preserved");

    // 3. Delete the selected hook h1 itself via Inspector -> clears selectedChainNode & hookDraft
    const delSelectedBtn = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-button")).find(
      (b) => b.getAttribute("label") === "Xóa Hook",
    )!;
    delSelectedBtn.querySelector("button")!.click();
    await vi.waitFor(() => {
      expect(opCalls.length).toBe(3);
    });
    await studio.updateComplete;

    expect(studio.querySelector('[data-inspector-kind="hook"]')).toBeNull();
    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).selectedChainNode).toBeNull();
    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).hookDraft).toBeNull();
  });

  it("Regression (Finding 2 - _commitChainItems error handling): failed /ops emits only error toast (no false success) and keeps selection untouched", async () => {
    const initialItems = [
      { type: "hook", hook_type: "override_ua", id: "h0", ua_mode: "override", user_agent: "UA-0" },
      { type: "leg", leg_id: "A-1" },
    ];
    const toasts: Array<{ variant?: string; title?: string; description?: string }> = [];
    const onToast = (e: Event) => {
      toasts.push((e as CustomEvent<{ variant?: string; title?: string; description?: string }>).detail);
    };
    window.addEventListener("nh-toast-push", onToast);

    try {
      vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/api/routing/state")) {
          return {
            ok: true,
            json: async () => ({
              version: 6,
              templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"], items: structuredClone(initialItems) }],
              clients: [{ id: "c1", name: "Bot" }],
            }),
          };
        }
        if (url.includes("/api/routing/catalog")) {
          return {
            ok: true,
            json: async () => ({
              providers: [{ id: "p1", name: "Prov", status: "active" }],
              legs: [{
                id: "A-1", name: "LegA", provider_id: "p1", model_id: "m1", enabled: true,
                max_context: 200000, allow_context_up_to: 200000,
                capabilities: { TEXT: { supported: true, mode: "allow" } },
                error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
              }],
            }),
          };
        }
        if (url.includes("/ops")) {
          return { ok: false, status: 500, json: async () => ({ detail: "boom" }) };
        }
        if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/diff")) {
          return {
            ok: true,
            json: async () => ({
              draft_id: "d-ops-fail",
              base_version: 6,
              draft_revision: 1,
              state: {
                templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["A-1"], items: structuredClone(initialItems) }],
                leg_overrides: {},
                client_assignments: {},
                client_renames: {},
                deleted_client_ids: [],
              },
            }),
          };
        }
        return { ok: true, json: async () => ({ ok: true }) };
      }));

      const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
      document.body.appendChild(studio);
      await vi.waitFor(() => {
        expect(studio.querySelector('[data-chain-type="hook"]')).not.toBeNull();
      });

      // Select h0 (index 0) and attempt to save while /ops returns HTTP 500
      studio.querySelector<HTMLElement>('[data-chain-type="hook"][data-chain-index="0"]')!.click();
      await studio.updateComplete;

      const saveHookBtn = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-button")).find(
        (b) => b.getAttribute("label") === "Lưu Hook",
      )! as HTMLElement & { updateComplete: Promise<boolean> };
      await saveHookBtn.updateComplete;
      saveHookBtn.querySelector("button")!.click();

      await vi.waitFor(() => {
        expect(toasts.some((t) => t.title === "Lưu Hook thất bại")).toBe(true);
      });
      expect(toasts.some((t) => t.title === "Đã lưu Hook vào bản nháp")).toBe(false);

      // Attempt _addHook while /ops returns HTTP 500 -> must emit error toast and NOT mutate selectedChainNode to index 2
      const hookPopover = Array.from(studio.querySelectorAll("nh-popover")).find(
        (p) => p.getAttribute("trigger-label") === "+ Hook",
      )!;
      hookPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "set_headers" }, bubbles: true }));
      await vi.waitFor(() => {
        expect(toasts.some((t) => t.title === "Không thêm được Hook")).toBe(true);
      });
      await studio.updateComplete;
      expect((studio as unknown as { selectedChainNode: { tplId: string; index: number } | null }).selectedChainNode).toEqual({
        tplId: "tpl-main",
        index: 0,
      });
    } finally {
      window.removeEventListener("nh-toast-push", onToast);
    }
  });

  it("Regression (Finding 3 - discard draft): clicking Hủy thay đổi clears selectedChainNode & hookDraft, restores leg selected, and re-selecting h0 shows live UA-Live", async () => {
    const liveItems = [
      { type: "hook", hook_type: "override_ua", id: "h0", ua_mode: "override", user_agent: "UA-Live" },
      { type: "leg", leg_id: "L1" },
    ];
    let opCount = 0;
    let discardCalled = false;

    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 7,
            templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["L1"], items: structuredClone(liveItems) }],
            clients: [{ id: "c1", name: "Bot" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", status: "active" }],
            legs: [{
              id: "L1", name: "Leg1", provider_id: "p1", model_id: "m1", enabled: true,
              max_context: 200000, allow_context_up_to: 200000,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
            }],
          }),
        };
      }
      if (url.includes("/ops")) {
        opCount += 1;
        return { ok: true, json: async () => ({ draft_revision: opCount + 1 }) };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/diff")) {
        return {
          ok: true,
          json: async () => ({
            draft_id: "d-discard",
            base_version: 7,
            draft_revision: 1,
            state: {
              templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["L1"], items: structuredClone(liveItems) }],
              leg_overrides: {},
              client_assignments: {},
              client_renames: {},
              deleted_client_ids: [],
            },
          }),
        };
      }
      if (url.includes("/diff")) {
        return { ok: true, json: async () => ({ draft_revision: opCount + 1, changes_count: opCount, summary_lines: ["Added hook"] }) };
      }
      if (url.includes("/api/routing/drafts/d-discard") && init?.method === "DELETE") {
        discardCalled = true;
        return { ok: true, json: async () => ({ ok: true }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => {
      expect(studio.querySelector('[data-chain-type="hook"]')).not.toBeNull();
      expect(studio.querySelector('nh-leg-card[leg-id="L1"]')).not.toBeNull();
    });

    studio.querySelector("nh-leg-card")!.dispatchEvent(new CustomEvent("nh-leg-select"));
    await studio.updateComplete;

    // Add a draft hook so draft bar ("Hủy thay đổi") appears
    const hookPopover = Array.from(studio.querySelectorAll("nh-popover")).find(
      (p) => p.getAttribute("trigger-label") === "+ Hook",
    )!;
    hookPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "set_headers" }, bubbles: true }));
    await vi.waitFor(() => {
      expect(studio.querySelectorAll('[data-chain-type="hook"]').length).toBe(2);
      expect(studio.querySelector("nh-process-bar")).not.toBeNull();
    });

    // Select h0 (index 0) and edit headers_text in Hook Inspector without saving
    studio.querySelector<HTMLElement>('[data-chain-type="hook"][data-chain-index="0"]')!.click();
    await studio.updateComplete;
    const hdrField = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
      (f) => f.getAttribute("label")?.includes("Headers"),
    )!;
    hdrField.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "X-Discarded-Leak: yes" } }));
    await studio.updateComplete;
    expect(studio.querySelector('nh-leg-card[leg-id="L1"]')?.hasAttribute("selected")).toBe(false);

    // Click "Hủy thay đổi"
    const discardBtn = Array.from(studio.querySelectorAll("nh-process-bar nh-button")).find(
      (b) => b.getAttribute("label") === "Hủy thay đổi",
    )! as HTMLElement & { updateComplete: Promise<boolean> };
    await discardBtn.updateComplete;
    discardBtn.querySelector("button")!.click();

    await vi.waitFor(() => {
      expect(discardCalled).toBe(true);
      expect(studio.querySelector('[data-inspector-kind="hook"]')).toBeNull();
    });
    await studio.updateComplete;

    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).selectedChainNode).toBeNull();
    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).hookDraft).toBeNull();
    expect(studio.querySelector('nh-leg-card[leg-id="L1"]')?.hasAttribute("selected")).toBe(true);

    // Re-select h0 -> must show live UA-Live and empty headers (no "X-Discarded-Leak")
    studio.querySelector<HTMLElement>('[data-chain-type="hook"][data-chain-index="0"]')!.click();
    await studio.updateComplete;

    const insp = studio.querySelector('[data-inspector-kind="hook"]')!;
    expect(insp).not.toBeNull();
    const uaAfter = Array.from(insp.querySelectorAll("nh-form-field")).find(
      (f) => f.getAttribute("label") === "User-Agent",
    ) as HTMLElement & { value: string };
    const hdrAfter = Array.from(insp.querySelectorAll("nh-form-field")).find(
      (f) => f.getAttribute("label")?.includes("Headers"),
    ) as HTMLElement & { value: string };
    expect(uaAfter.value).toBe("UA-Live");
    expect(hdrAfter.value).toBe("");
    expect(insp.textContent).not.toContain("X-Discarded-Leak");
  });

  it("Regression (Finding 3 - delete template & undo): deleting selected template tpl-b or running undo clears selectedChainNode & hookDraft and restores L1 selected", async () => {
    const templatesLive = [
      { id: "tpl-a", name: "Main", sort_order: 0, leg_ids: ["L1"], items: [{ type: "leg", leg_id: "L1" }] },
      {
        id: "tpl-b",
        name: "Second",
        sort_order: 1,
        leg_ids: ["L1"],
        items: [{ type: "hook", hook_type: "override_ua", id: "hB", ua_mode: "override", user_agent: "UA-B" }, { type: "leg", leg_id: "L1" }],
      },
    ];
    let opCount = 0;
    let undoCalled = false;

    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 8,
            templates: structuredClone(templatesLive),
            clients: [{ id: "c1", name: "Bot" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", status: "active" }],
            legs: [{
              id: "L1", name: "Leg1", provider_id: "p1", model_id: "m1", enabled: true,
              max_context: 200000, allow_context_up_to: 200000,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
            }],
          }),
        };
      }
      if (url.includes("/ops")) {
        opCount += 1;
        return { ok: true, json: async () => ({ draft_revision: opCount + 1 }) };
      }
      if (url.includes("/api/routing/drafts") && init?.method === "POST" && !url.includes("/diff")) {
        return {
          ok: true,
          json: async () => ({
            draft_id: "d-del-tpl",
            base_version: 8,
            draft_revision: 1,
            state: {
              templates: structuredClone(templatesLive),
              leg_overrides: {},
              client_assignments: {},
              client_renames: {},
              deleted_client_ids: [],
            },
          }),
        };
      }
      if (url.includes("/diff")) {
        return { ok: true, json: async () => ({ draft_revision: opCount + 1, changes_count: opCount, summary_lines: ["Deleted template"] }) };
      }
      if (url.includes("/api/routing/undo") && init?.method === "POST") {
        undoCalled = true;
        return { ok: true, json: async () => ({ version: 7 }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => {
      expect(studio.querySelectorAll("nh-collapsible").length).toBe(2);
    });

    studio.querySelector("nh-leg-card")!.dispatchEvent(new CustomEvent("nh-leg-select"));
    await studio.updateComplete;

    // Select hook hB in second template tpl-b and edit hookDraft
    const lanes = Array.from(studio.querySelectorAll("nh-collapsible"));
    const laneB = lanes[1]!;
    laneB.querySelector<HTMLElement>('[data-chain-type="hook"][data-chain-index="0"]')!.click();
    await studio.updateComplete;
    const uaField = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
      (f) => f.getAttribute("label") === "User-Agent",
    )!;
    uaField.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "UA-B-Dirty" } }));
    await studio.updateComplete;
    expect(studio.querySelector('[data-inspector-kind="hook"]')).not.toBeNull();

    // Open delete template dialog on tpl-b and confirm deletion
    const delBtn = Array.from(laneB.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Xóa")!;
    delBtn.querySelector("button")!.click();
    await studio.updateComplete;

    const confirmBtn = Array.from(studio.querySelectorAll("#studio-del-tpl-dlg nh-button")).find(
      (b) => b.getAttribute("label") === "Xóa Template",
    )! as HTMLElement & { updateComplete: Promise<boolean> };
    await confirmBtn.updateComplete;
    confirmBtn.querySelector("button")!.click();

    await vi.waitFor(() => {
      expect(studio.querySelectorAll("nh-collapsible").length).toBe(1);
      expect(studio.querySelector('[data-inspector-kind="hook"]')).toBeNull();
    });
    await studio.updateComplete;

    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).selectedChainNode).toBeNull();
    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).hookDraft).toBeNull();
    expect(studio.querySelector('nh-leg-card[leg-id="L1"]')?.hasAttribute("selected")).toBe(true);

    // Also verify _undo clears selectedChainNode & hookDraft cleanly
    const addHookPop = Array.from(studio.querySelectorAll("nh-popover")).find(
      (p) => p.getAttribute("trigger-label") === "+ Hook",
    )!;
    addHookPop.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "override_ua" }, bubbles: true }));
    await vi.waitFor(() => {
      expect(studio.querySelector('[data-inspector-kind="hook"]')).not.toBeNull();
    });
    const undoBtn = Array.from(studio.querySelectorAll("nh-button")).find(
      (b) => b.getAttribute("label") === "Hoàn tác",
    )! as HTMLElement & { updateComplete: Promise<boolean> };
    await undoBtn.updateComplete;
    undoBtn.querySelector("button")!.click();

    await vi.waitFor(() => {
      expect(undoCalled).toBe(true);
      expect(studio.querySelector('[data-inspector-kind="hook"]')).toBeNull();
    });
    await studio.updateComplete;
    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).selectedChainNode).toBeNull();
    expect((studio as unknown as { selectedChainNode: unknown; hookDraft: unknown }).hookDraft).toBeNull();
    expect(studio.querySelector('nh-leg-card[leg-id="L1"]')?.hasAttribute("selected")).toBe(true);
  });

  it("Regression (A6 - SSE hook refresh): remote routing_committed updates selected hookDraft when hook item at same index changed", async () => {
    let remoteUpdated = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/routing/state")) {
        const hookItem = remoteUpdated
          ? { type: "hook", hook_type: "override_ua", id: "h0", ua_mode: "override", user_agent: "RemoteUpdatedUA/2.0", headers: { "X-Remote": "new" } }
          : { type: "hook", hook_type: "override_ua", id: "h0", ua_mode: "override", user_agent: "InitialUA/1.0", headers: { "X-Remote": "old" } };
        return {
          ok: true,
          json: async () => ({
            version: remoteUpdated ? 10 : 9,
            templates: [{ id: "tpl-main", name: "Main", sort_order: 0, leg_ids: ["L1"], items: [hookItem, { type: "leg", leg_id: "L1" }] }],
            clients: [{ id: "c1", name: "Bot" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov", status: "active" }],
            legs: [{
              id: "L1", name: "Leg1", provider_id: "p1", model_id: "m1", enabled: true,
              max_context: 200000, allow_context_up_to: 200000,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }],
            }],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => {
      expect(studio.querySelector('[data-chain-type="hook"]')).not.toBeNull();
    });

    studio.querySelector<HTMLElement>('[data-chain-type="hook"][data-chain-index="0"]')!.click();
    await studio.updateComplete;

    const uaBefore = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
      (f) => f.getAttribute("label") === "User-Agent",
    ) as HTMLElement & { value: string };
    expect(uaBefore.value).toBe("InitialUA/1.0");

    // Simulate remote SSE routing_committed mutating hook at index 0
    remoteUpdated = true;
    window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "routing_committed" } }));

    await vi.waitFor(() => {
      const uaAfter = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
        (f) => f.getAttribute("label") === "User-Agent",
      ) as HTMLElement & { value: string } | undefined;
      expect(uaAfter?.value).toBe("RemoteUpdatedUA/2.0");
      const hdrAfter = Array.from(studio.querySelectorAll(".nh-studio-inspector nh-form-field")).find(
        (f) => f.getAttribute("label")?.includes("Headers"),
      ) as HTMLElement & { value: string } | undefined;
      expect(hdrAfter?.value).toBe("X-Remote: new");
    });
  });

  it("Providers auto-expands legs with blocked keys, shows locked badges, and Edit Key dialog switch saves status=active", async () => {
    let credsState = [{ id: "c-xing3", label: "zalo-agent", masked_value: "sk-••••d531", status: "dead", last_error: "403 client_not_allowed", cred_type: "api_key" }];
    const patchCalls: Array<{ url: string; body: unknown }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p-xing", name: "Xingchi Api", prefix: "XING", base_url: "https://api.example-relay.invalid", protocol: "openai_responses", auth_mode: "api_key", billing_mode: "topup", status: "active" }],
            legs: [{
              id: "XING-3", provider_id: "p-xing", name: "zalo-agent", model_id: "gpt-6.1-sol",
              enabled: true, max_context: 200000, allow_context_up_to: 200000, max_output: 65536, allow_output_up_to: 65536,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              credentials: credsState,
            }],
          }),
        };
      }
      if (url.includes("/api/keys/c-xing3") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body || "{}"));
        patchCalls.push({ url, body });
        credsState = credsState.map((c) => ({ ...c, status: body.status || c.status, last_error: body.status === "active" ? "" : c.last_error }));
        return { ok: true, json: async () => ({ ok: true }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector('[data-cred-id="c-xing3"]')).not.toBeNull();
    });

    const provCard = el.querySelector(".nh-provider-card")!;
    expect(provCard.textContent).toContain("1 key bị khóa");
    const legCol = el.querySelector("nh-collapsible")!;
    expect(legCol.hasAttribute("open")).toBe(true);
    expect(legCol.getAttribute("badge-text")).toBe("Key bị khóa");
    expect(legCol.getAttribute("summary-meta")).toContain("0/1 key hoạt động");

    // Open Sửa key dialog and toggle active switch ON -> Save
    const credRow = el.querySelector('[data-cred-id="c-xing3"]')!;
    const editBtn = Array.from(credRow.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Sửa")!;
    editBtn.querySelector("button")!.click();
    await el.updateComplete;

    const keyDlg = el.querySelector("#key-dlg")!;
    const statusField = Array.from(keyDlg.querySelectorAll("nh-form-field")).find(
      (f) => f.getAttribute("kind") === "switch",
    ) as HTMLElement & { checked: boolean; updateComplete: Promise<boolean> };
    expect(statusField).toBeTruthy();
    expect(statusField.checked).toBe(false);
    await statusField.updateComplete;
    statusField.querySelector<HTMLInputElement>('input[type="checkbox"]')!.click();
    await el.updateComplete;

    const saveBtn = Array.from(keyDlg.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Lưu thay đổi")!;
    saveBtn.querySelector("button")!.click();

    await vi.waitFor(() => {
      expect(patchCalls.length).toBe(1);
    });
    expect(patchCalls[0]).toEqual({
      url: "/api/keys/c-xing3",
      body: {
        label: "zalo-agent",
        turn_limit_scope: "turn",
        status: "active",
        max_requests_per_turn: null,
        allow_requests_per_turn: null,
      },
    });
  });

  it("Studio Inspector shows blocked keys and reactivates dead key via PATCH /api/keys/{id}", async () => {
    let keyStatus = "dead";
    const patchCalls: Array<{ url: string; body: unknown }> = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/routing/state")) {
        return {
          ok: true,
          json: async () => ({
            version: 24,
            templates: [{ id: "tpl-zalo", name: "Zalo", sort_order: 0, leg_ids: ["XING-3"], items: [{ type: "leg", leg_id: "XING-3" }] }],
            clients: [{ id: "c-zalo", name: "zalo-agent" }],
          }),
        };
      }
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p-xing", name: "Xingchi Api", status: "active" }],
            legs: [{
              id: "XING-3", name: "zalo-agent", provider_id: "p-xing", model_id: "gpt-6.1-sol",
              enabled: true, max_context: 200000, allow_context_up_to: 200000,
              capabilities: { TEXT: { supported: true, mode: "allow" } },
              error_script_preset: "standard", error_script: {},
              credentials: [{ id: "c-xing3", label: "zalo-agent", masked_value: "sk-••••d531", status: keyStatus, last_error: keyStatus === "dead" ? "403 client_not_allowed" : "" }],
            }],
          }),
        };
      }
      if (url.includes("/api/keys/c-xing3") && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body || "{}"));
        patchCalls.push({ url, body });
        keyStatus = body.status || keyStatus;
        return { ok: true, json: async () => ({ ok: true }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => expect(studio.querySelector("nh-leg-card")).not.toBeNull());
    studio.querySelector("nh-leg-card")!.dispatchEvent(new CustomEvent("nh-leg-select"));
    await studio.updateComplete;
    expect(studio.querySelector('[data-inspector-blocked-keys="XING-3"]')).not.toBeNull();

    const blockedBox = studio.querySelector('[data-inspector-blocked-keys="XING-3"]')!;
    expect(blockedBox.textContent).toContain("Dead");
    expect(blockedBox.textContent).toContain("403 client_not_allowed");
    const reactivateBtn = Array.from(blockedBox.querySelectorAll("nh-button")).find((b) => b.getAttribute("label") === "Kích hoạt lại")!;
    reactivateBtn.querySelector("button")!.click();

    await vi.waitFor(() => {
      expect(patchCalls.length).toBe(1);
      expect(studio.querySelector('[data-inspector-blocked-keys="XING-3"]')).toBeNull();
    });
    expect(patchCalls[0]).toEqual({ url: "/api/keys/c-xing3", body: { status: "active" } });
  });

  it("Provider cards start collapsed with rich summary when healthy, toggle via click & Mở hết/Thu gọn, and auto-expand when blocked keys exist", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [
              {
                id: "p-fan", name: "Apikey.fan", prefix: "FAN", base_url: "https://api.example-relay.invalid",
                protocol: "openai_responses", auth_mode: "api_key", billing_mode: "topup", status: "active",
                last_ping_ms: 529.38, last_ping_status: "ok", extra: {},
              },
              {
                id: "p-xing", name: "Xingchi Api", prefix: "XING", base_url: "https://api.example-relay.invalid",
                protocol: "openai_responses", auth_mode: "api_key", billing_mode: "subscription", status: "active",
                last_ping_ms: 1062.64, last_ping_status: "ok", extra: { ua_mode: "override", user_agent: "codex_cli_rs/0.39.0" },
              },
            ],
            legs: [
              {
                id: "FAN-1", provider_id: "p-fan", name: "Báo cáo", model_id: "deepseek-flash-economy",
                enabled: true, max_context: 512000, allow_context_up_to: 512000,
                capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" }, VISION: { supported: true, mode: "allow" } },
                credentials: [{ id: "k-fan-1", label: "K1", masked_value: "sk-••••1111", status: "active", cred_type: "api_key" }],
              },
              {
                id: "XING-3", provider_id: "p-xing", name: "zalo-agent", model_id: "gpt-6.1-sol",
                enabled: true, max_context: 200000, allow_context_up_to: 200000,
                capabilities: { TEXT: { supported: true, mode: "allow" } },
                credentials: [{ id: "k-xing-3", label: "zalo-agent", masked_value: "sk-••••d531", status: "dead", cred_type: "api_key" }],
              },
            ],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector('[data-provider-id="p-fan"]')).not.toBeNull();
    });

    const fanCard = el.querySelector<HTMLElement>('[data-provider-id="p-fan"]')!;
    const fanToggle = fanCard.querySelector<HTMLButtonElement>(".nh-provider-card__toggle")!;
    const fanBody = fanCard.querySelector<HTMLElement>(".nh-provider-card__body")!;
    expect(fanToggle.getAttribute("aria-expanded")).toBe("false");
    expect(fanBody.getAttribute("hidden")).toBe("until-found");
    // Rich collapsed summary info visible
    expect(fanToggle.textContent).toContain("Ping 529 ms");
    expect(fanToggle.textContent).toContain("1/1 leg");
    expect(fanToggle.textContent).toContain("1/1 key");
    expect(fanToggle.textContent).toContain("TEXT+TOOL+VISION");
    expect(fanToggle.textContent).toContain("deepseek-flash-economy");

    // Blocked provider auto-expands
    const xingCard = el.querySelector<HTMLElement>('[data-provider-id="p-xing"]')!;
    expect(xingCard.querySelector(".nh-provider-card__toggle")?.getAttribute("aria-expanded")).toBe("true");
    expect(xingCard.querySelector(".nh-provider-card__toggle")?.textContent).toContain("UA: override (codex_cli_rs/0.39.0)");
    expect(xingCard.querySelector(".nh-provider-card__body")?.hasAttribute("hidden")).toBe(false);

    // Click healthy provider toggle -> expands
    fanToggle.click();
    await el.updateComplete;
    expect(fanToggle.getAttribute("aria-expanded")).toBe("true");
    expect(fanBody.hasAttribute("hidden")).toBe(false);

    // Click "Thu gọn" button -> collapses both
    const collapseAllBtn = Array.from(el.querySelectorAll(".nh-page-header nh-button")).find(
      (b) => b.getAttribute("label") === "Thu gọn",
    )!;
    collapseAllBtn.querySelector("button")!.click();
    await el.updateComplete;
    expect(fanToggle.getAttribute("aria-expanded")).toBe("false");
    expect(xingCard.querySelector(".nh-provider-card__toggle")?.getAttribute("aria-expanded")).toBe("false");
  });

  it("hides last_error box on active or expired-cooldown keys and clears on nh-cooldown-end while keeping dead errors visible", async () => {
    const nowSec = Math.floor(Date.now() / 1000);
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/routing/catalog")) {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p-ant", name: "antitools", prefix: "ANT", base_url: "http://127.0.0.1:8045", protocol: "gemini_v1beta", auth_mode: "api_key", billing_mode: "topup", status: "active" }],
            legs: [
              {
                id: "ANT-1", provider_id: "p-ant", name: "argon", model_id: "gemini-4-argon-medium",
                enabled: true, max_context: 115200, allow_context_up_to: 115200,
                capabilities: { TEXT: { supported: true, mode: "allow" } },
                credentials: [
                  { id: "c-act-stale", cred_type: "api_key", label: "ActiveStale", masked_value: "sk-••1111", status: "active", last_error: "429 RESOURCE_EXHAUSTED" },
                  { id: "c-cd-past", cred_type: "api_key", label: "PastCD", masked_value: "sk-••2222", status: "cooldown", cooldown_until: nowSec - 30, last_error: "429 old" },
                  { id: "c-cd-future", cred_type: "api_key", label: "FutureCD", masked_value: "sk-••3333", status: "cooldown", cooldown_until: nowSec + 5, last_error: "429 active cooldown" },
                  { id: "c-dead", cred_type: "api_key", label: "DeadKey", masked_value: "sk-••4444", status: "dead", last_error: "401 unauthorized" },
                ],
              },
            ],
          }),
        };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector('[data-cred-id="c-act-stale"]')).not.toBeNull();
    });

    const actStale = el.querySelector('[data-cred-id="c-act-stale"]')!;
    expect(actStale.getAttribute("data-cred-status")).toBe("active");
    expect(actStale.querySelector(".nh-key-item__error")).toBeNull();

    const cdPast = el.querySelector('[data-cred-id="c-cd-past"]')!;
    expect(cdPast.getAttribute("data-cred-status")).toBe("active");
    expect(cdPast.textContent).toContain("Active");
    expect(cdPast.querySelector(".nh-key-item__error")).toBeNull();
    expect(Array.from(cdPast.querySelectorAll("nh-button")).some((b) => b.getAttribute("label") === "Kích hoạt lại")).toBe(false);

    const cdFuture = el.querySelector('[data-cred-id="c-cd-future"]')!;
    expect(cdFuture.getAttribute("data-cred-status")).toBe("cooldown");
    expect(cdFuture.querySelector(".nh-key-item__error")?.textContent).toContain("429 active cooldown");
    expect(Array.from(cdFuture.querySelectorAll("nh-button")).some((b) => b.getAttribute("label") === "Kích hoạt lại")).toBe(true);

    // Trigger nh-cooldown-end on FutureCD badge -> clears error box and reactivate button immediately
    cdFuture.querySelector("nh-badge")!.dispatchEvent(new CustomEvent("nh-cooldown-end", { bubbles: true, detail: { previousSeconds: 5 } }));
    await el.updateComplete;
    expect(cdFuture.getAttribute("data-cred-status")).toBe("active");
    expect(cdFuture.querySelector(".nh-key-item__error")).toBeNull();
    expect(Array.from(cdFuture.querySelectorAll("nh-button")).some((b) => b.getAttribute("label") === "Kích hoạt lại")).toBe(false);

    const deadKey = el.querySelector('[data-cred-id="c-dead"]')!;
    expect(deadKey.getAttribute("data-cred-status")).toBe("dead");
    expect(deadKey.querySelector(".nh-key-item__error")?.textContent).toContain("401 unauthorized");
    expect(Array.from(deadKey.querySelectorAll("nh-button")).some((b) => b.getAttribute("label") === "Kích hoạt lại")).toBe(true);
  });

  it("keeps Provider card and Leg collapsible pinned open after cooldown expiration and key reactivation", async () => {
    const nowSec = Math.floor(Date.now() / 1000);
    let keysState = [
      { id: "c-only", cred_type: "api_key", label: "PinKey", masked_value: "sk-••9999", status: "cooldown", cooldown_until: nowSec + 5, last_error: "429" },
    ];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/routing/catalog") {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p-pin", name: "Pin Prov", prefix: "PN", base_url: "https://api.example.com", protocol: "openai", auth_mode: "api_key", billing_mode: "topup", status: "active" }],
            legs: [{ id: "PN-1", name: "PN-1", provider_id: "p-pin", model_id: "gpt-4o", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" } }, credentials: keysState }],
          }),
        };
      }
      if (url === "/api/keys/c-only" && init?.method === "PATCH") {
        keysState = [{ ...keysState[0]!, status: "active", cooldown_until: 0 as unknown as number, last_error: "" }];
        return { ok: true, json: async () => ({ ok: true }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const el = document.createElement("nh-screen-providers") as NhScreenProviders;
    document.body.appendChild(el);
    await vi.waitFor(() => {
      expect(el.querySelector('[data-cred-id="c-only"]')).not.toBeNull();
    });

    const cardBody = el.querySelector<HTMLElement>(".nh-provider-card__body")!;
    const legCol = el.querySelector<any>("nh-collapsible")!;
    expect(cardBody.hasAttribute("hidden")).toBe(false);
    expect(legCol.open).toBe(true);

    // Click "Kích hoạt lại" -> reloads active key (0 blocked keys) -> cardBody & legCol MUST stay open!
    const reactBtn = Array.from(el.querySelectorAll<HTMLElement>("nh-button")).find((b) => b.getAttribute("label") === "Kích hoạt lại")!;
    reactBtn.querySelector("button")!.click();
    await vi.waitFor(() => {
      expect(el.querySelector('[data-cred-id="c-only"]')?.getAttribute("data-cred-status")).toBe("active");
    });
    expect(cardBody.hasAttribute("hidden")).toBe(false);
    expect(legCol.open).toBe(true);
  });

  it("Studio per-chain leg toggle isolates shared leg across templates, survives move, and locks when globally disabled", async () => {
    const opsSent: Array<{ tool: string; args: Record<string, unknown> }> = [];
    const baseTemplates = [
      { id: "tpl-a", name: "Dây A", sort_order: 0, leg_ids: ["L1", "L2"], items: [{ type: "leg", leg_id: "L1" }, { type: "leg", leg_id: "L2" }] },
      { id: "tpl-b", name: "Dây B", sort_order: 1, leg_ids: ["L1"], items: [{ type: "leg", leg_id: "L1" }] },
    ];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/routing/state") {
        return { ok: true, json: async () => ({ version: 2, templates: baseTemplates, clients: [] }) };
      }
      if (url === "/api/routing/catalog") {
        return {
          ok: true,
          json: async () => ({
            providers: [{ id: "p1", name: "Prov 1", status: "active" }],
            legs: [
              { id: "L1", name: "Shared L1", provider_id: "p1", model_id: "gpt-4o", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" } }, max_context: 128000, allow_context_up_to: 128000, error_script_preset: "standard", error_script: {}, credentials: [{ id: "k1", status: "active" }] },
              { id: "L2", name: "Backup L2", provider_id: "p1", model_id: "gpt-4o-mini", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" } }, max_context: 128000, allow_context_up_to: 128000, error_script_preset: "standard", error_script: {}, credentials: [{ id: "k2", status: "active" }] },
            ],
          }),
        };
      }
      if (url === "/api/routing/drafts" && init?.method === "POST") {
        return {
          ok: true,
          json: async () => ({
            draft_id: "d-chain-tog",
            base_version: 2,
            draft_revision: 1,
            state: { templates: structuredClone(baseTemplates), leg_overrides: {}, client_assignments: {} },
          }),
        };
      }
      if (url.includes("/ops") && init?.method === "POST") {
        const body = JSON.parse(String(init.body || "{}")) as { tool: string; args: Record<string, unknown> };
        opsSent.push(body);
        return { ok: true, json: async () => ({ draft_revision: opsSent.length + 1 }) };
      }
      if (url.includes("/diff")) {
        return { ok: true, json: async () => ({ draft_revision: opsSent.length + 1, changes_count: opsSent.length, summary_lines: ["toggle L1"], is_destructive: true }) };
      }
      return { ok: true, json: async () => ({ ok: true }) };
    }));

    const studio = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(studio);
    await vi.waitFor(() => {
      expect(studio.querySelectorAll('nh-leg-card[leg-id="L1"]').length).toBe(2);
    });

    const cardsL1 = Array.from(studio.querySelectorAll<HTMLElement>('nh-leg-card[leg-id="L1"]'));
    const cardA = cardsL1[0]!;
    const cardB = cardsL1[1]!;

    cardA.dispatchEvent(new CustomEvent("nh-leg-select"));
    await studio.updateComplete;

    // Toggle L1 OFF on Dây A via inline switch
    cardA.querySelector<HTMLInputElement>('input[role="switch"]')!.click();
    await vi.waitFor(() => {
      expect(opsSent.length).toBe(1);
      expect(cardA.hasAttribute("chain-disabled")).toBe(true);
    });
    expect(opsSent[0]).toEqual({ tool: "set_attribute", args: { template_id: "tpl-a", leg_id: "L1", attr: "enabled", value: false } });
    // Dây B card for L1 stays enabled!
    expect(cardB.hasAttribute("chain-disabled")).toBe(false);
    expect(cardB.querySelector<HTMLInputElement>('input[role="switch"]')!.checked).toBe(true);
    expect(studio.textContent).toContain("2 leg (1 tắt)");

    // Inspector renders both switches (per-chain + global)
    const inspSwitches = Array.from(studio.querySelectorAll<HTMLElement>('.nh-studio-inspector nh-form-field[kind="switch"]'));
    expect(inspSwitches.map((s) => s.getAttribute("label"))).toEqual([
      'Bật leg trên dây "Dây A"',
      "Cho phép tham gia định tuyến",
    ]);

    // Move disabled L1 right -> preserves enabled: false on Dây A
    cardA.dispatchEvent(new CustomEvent("nh-leg-move", { bubbles: true, detail: { legId: "L1", direction: "next" } }));
    await vi.waitFor(() => {
      expect(opsSent.length).toBe(2);
    });
    const movedCardA = studio.querySelectorAll<HTMLElement>('nh-leg-card[leg-id="L1"]')[0]!;
    expect(movedCardA.hasAttribute("chain-disabled")).toBe(true);

    // Global disable locks per-chain switch on card & Inspector
    const globalSwitch = inspSwitches[1]!;
    globalSwitch.dispatchEvent(new CustomEvent("nh-change", { bubbles: true, detail: { checked: false } }));
    await vi.waitFor(() => {
      expect(opsSent.length).toBe(3);
      expect(studio.querySelector<HTMLInputElement>('nh-leg-card[leg-id="L1"] input[role="switch"]')!.disabled).toBe(true);
    });

    // Clients gate analyzer treats template with all legs chain-disabled as blocked_all_legs
    const slotRes = analyzeClientSlotGate(
      true,
      "TEXT_TOOL",
      "tpl-off",
      "tpl-off",
      [{ id: "tpl-off", name: "OffChain", items: [{ type: "leg", leg_id: "L1", enabled: false }] }],
      [{ id: "L1", provider_id: "p1", enabled: true, capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" } }, credentials: [{ status: "active" }] }],
      { p1: "active" },
    );
    expect(slotRes.kind).toBe("blocked_all_legs");
  });
});
