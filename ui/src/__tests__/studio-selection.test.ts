import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-studio";
import type { NhScreenStudio } from "../screens/screen-studio";
import { getActiveDraft, setActiveDraft } from "../lib/draft-store";
import { ACTIVE_USER_STORAGE_KEY, patchUserUiState, readUserUiState, resetWorkspaceConfigForTests, setActiveUserId, UI_STATE_PREFIX } from "../lib/ui-state";

const templates = [
  { id: "first", name: "First", sort_order: 0, leg_ids: ["ANT-1"] },
  { id: "last", name: "Last", sort_order: 1, leg_ids: ["L2"], items: [
    { type: "leg", leg_id: "L2" },
    { type: "hook", id: "h1", hook_type: "override_ua", ua_mode: "override", user_agent: "Saved-UA" },
    { type: "template", template_id: "first" },
  ] },
];
function mockData(pending = false) {
  let release!: () => void;
  const gate = pending ? new Promise<void>((resolve) => { release = resolve; }) : Promise.resolve();
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    await gate;
    return { ok: true, json: async () => url.includes("/state")
      ? { version: 2, templates: structuredClone(templates), clients: [] }
      : { providers: [{ id: "p1", name: "Provider", status: "active" }], legs: ["ANT-1", "L2"].map((id) => ({
          id, name: id, provider_id: "p1", model_id: id === "L2" ? "model-two" : "model-one", enabled: true,
          capabilities: {}, error_script: {}, credentials: [{ status: "active" }],
        })) } };
  }));
  return () => release();
}
async function mount(parent: HTMLElement = document.body, focus = "", cacheScope?: Element) {
  const el = document.createElement("nh-screen-studio") as NhScreenStudio;
  if (cacheScope) {
    const closest = Element.prototype.closest.bind(el);
    vi.spyOn(el, "closest").mockImplementation((selector) => selector === "nh-app" ? cacheScope : closest(selector));
  }
  el.focusLegId = focus;
  parent.appendChild(el);
  await el.whenReady;
  await el.updateComplete;
  return el;
}
async function select(el: NhScreenStudio, id = "L2") {
  el.querySelector(`nh-leg-card[leg-id="${id}"]`)!.dispatchEvent(new CustomEvent("nh-leg-select"));
  await el.updateComplete;
}
function empty(el: NhScreenStudio) {
  expect(el.querySelector(".nh-studio-inspector .nh-empty-state__heading")?.textContent).toBe("Chọn 1 Leg");
  expect(el.querySelector("nh-leg-card[selected]")).toBeNull();
}
afterEach(() => {
  document.body.replaceChildren();
  setActiveDraft(null);
  localStorage.clear();
  sessionStorage.clear();
  resetWorkspaceConfigForTests();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Studio Inspector selection", () => {
  it("starts empty without saved state, including cached re-entry", async () => {
    mockData();
    const app = document.createElement("div");
    document.body.appendChild(app);
    const el = await mount(app, "", app);
    empty(el);
    expect(el.querySelector("[data-tpl-header]")).toBeNull();
    el.remove();
    empty(await mount(app, "", app));
  });

  it("persists the clicked leg and lane across remounts", async () => {
    mockData();
    patchUserUiState({ tab: "studio", logs: { since: "1h" } });
    const el = await mount();
    await select(el);
    expect(readUserUiState().studio).toEqual({ legId: "L2", tplId: "last", chainNode: null });
    el.remove();
    const restored = await mount();
    expect(restored.querySelector('nh-leg-card[leg-id="L2"][selected]')).not.toBeNull();
    expect(restored.querySelector('[data-tpl-header="last"]')).not.toBeNull();
    expect(readUserUiState().logs).toEqual({ since: "1h" });
  });

  it("loads provider API models in Inspector, filters and keeps per-user recents", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      calls.push(url);
      if (url.includes("/api/providers/p1/probe")) {
        return { ok: true, json: async () => ({ ok: true, models: ["provider-live-one", "provider-live-two"] }) };
      }
      return { ok: true, json: async () => url.includes("/state")
        ? { version: 2, templates: structuredClone(templates), clients: [] }
        : { providers: [{ id: "p1", name: "Provider", status: "active" }], legs: ["ANT-1", "L2"].map((id) => ({
            id, name: id, provider_id: "p1", model_id: id === "L2" ? "model-two" : "model-one", enabled: true,
            capabilities: {}, error_script: {}, credentials: [{ status: "active" }],
          })) } };
    }));
    patchUserUiState({ studio: { recentModelsByProvider: { p1: ["provider-live-one"] } } });
    const el = await mount(document.body, "L2");
    const picker = el.querySelector(".nh-studio-model-picker")!;
    expect(picker.textContent).toContain("model-two");
    expect(picker.querySelector(".nh-studio-model-chip")).toBeNull();
    picker.querySelector<HTMLButtonElement>(".nh-studio-model-toggle")!.click();
    await vi.waitFor(() => expect(calls).toContain("/api/providers/p1/probe"));
    await vi.waitFor(() => expect(picker.textContent).toContain("provider-live-one"));
    await el.updateComplete;
    const search = el.querySelector<HTMLInputElement>(".nh-studio-model-list input")!;
    search.value = "live-one";
    search.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-studio-model-list li > button")).toHaveLength(1);
    expect(el.querySelector(".nh-studio-model-list li > button")?.textContent).toContain("provider-live-one");
    expect(el.querySelector(".nh-studio-model-list p")?.textContent).toContain("chỉ áp dụng sau khi bấm Áp dụng");
    expect(readUserUiState().studio?.recentModelsByProvider?.p1).toEqual(["provider-live-one"]);
    await select(el, "ANT-1");
    expect(el.querySelector(".nh-studio-model-list")).toBeNull();
    el.querySelector<HTMLButtonElement>(".nh-studio-model-toggle")!.click();
    await vi.waitFor(() => expect(calls.filter((url) => url === "/api/providers/p1/probe")).toHaveLength(2));
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-model-list")?.textContent).toContain("provider-live-one"));
    await el.updateComplete;
    expect(el.querySelector<HTMLInputElement>(".nh-studio-model-list input")?.value).toBe("");
  });

  it.each(["empty", "provider-error", "http-error"])("clears old API models on reload and reports %s without falling back to local models", async (outcome) => {
    mockData();
    const el = await mount(document.body, "L2");
    let finish!: () => void;
    const pending = new Promise<void>((resolve) => { finish = resolve; });
    let requests = 0;
    vi.stubGlobal("fetch", vi.fn(async () => {
      requests += 1;
      if (requests === 1) return { ok: true, json: async () => ({ ok: true, models: ["api-only-model"] }) };
      await pending;
      if (outcome === "http-error") throw new Error("Network unavailable");
      return { ok: true, json: async () => outcome === "empty"
        ? { ok: true, models: [] }
        : { ok: false, models: [], error: "Probe unavailable" } };
    }));
    const toggle = () => el.querySelector<HTMLButtonElement>(".nh-studio-model-toggle")!.click();
    toggle();
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-model-list")?.textContent).toContain("api-only-model"));
    toggle();
    await el.updateComplete;
    toggle();
    await el.updateComplete;
    expect(el.querySelector(".nh-studio-model-list")?.textContent).toContain("Đang tải danh sách model từ provider");
    expect(el.querySelectorAll(".nh-studio-model-list li > button")).toHaveLength(0);
    finish();
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-model-list")?.textContent).toContain(
      outcome === "empty" ? "Provider chưa trả về model nào" : "Không tải được model",
    ));
    expect(el.querySelectorAll(".nh-studio-model-list li > button")).toHaveLength(0);
    expect(el.querySelector(".nh-studio-model-list")?.textContent).not.toContain("model-one");
    expect(getActiveDraft()).toBeNull();
  });

  it("changes a leg model in the draft and records it as the latest user recent", async () => {
    mockData();
    const el = await mount(document.body, "L2");
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/providers/p1/probe")) {
        return { ok: true, json: async () => ({ ok: true, models: ["model-one", "model-two"] }) };
      }
      const data = url.endsWith("/drafts")
        ? { draft_id: "d1", base_version: 2, draft_revision: 0, state: { templates: structuredClone(templates), leg_overrides: {}, client_assignments: {} } }
        : url.endsWith("/ops")
          ? { draft_revision: 1 }
          : { draft_revision: 1, changes_count: 1, summary_lines: ["Đổi model"], is_destructive: false };
      return { ok: true, json: async () => data };
    }));
    el.querySelector<HTMLButtonElement>(".nh-studio-model-toggle")!.click();
    await vi.waitFor(() => expect(el.querySelector<HTMLButtonElement>('.nh-studio-model-list li > button[aria-current="false"]')).not.toBeNull());
    await el.updateComplete;
    el.querySelector<HTMLButtonElement>('.nh-studio-model-list li > button[aria-current="false"]')!.click();
    await vi.waitFor(() => expect(getActiveDraft()?.state.leg_overrides.L2?.fields.model_id).toBe("model-one"));
    await el.updateComplete;
    expect(el.querySelector(".nh-studio-model-picker > .nh-kpi-sub")?.textContent).toContain("model-one");
    expect(readUserUiState().studio?.recentModelsByProvider?.p1).toEqual(["model-one"]);
  });

  it.each([[1, "hook"], [2, "subchain"]] as const)("restores node %i (%s) after remount", async (index, kind) => {
    mockData();
    const el = await mount();
    el.querySelector<HTMLElement>(`[data-chain-index="${index}"]`)!.click();
    await el.updateComplete;
    el.remove();
    const restored = await mount();
    expect(restored.querySelector(`[data-inspector-kind="${kind}"]`)).not.toBeNull();
    expect(restored.querySelector("nh-leg-card[selected]")).toBeNull();
  });

  it("switches selection per user and clears unsaved hook input", async () => {
    mockData();
    const el = await mount();
    await select(el);
    el.querySelector<HTMLElement>('[data-chain-index="1"]')!.click();
    await el.updateComplete;
    const ua = el.querySelector<HTMLElement>('nh-form-field[label="User-Agent"]')!;
    ua.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "Unsaved-UA" } }));
    await el.updateComplete;
    setActiveUserId("other");
    await el.updateComplete;
    empty(el);
    await select(el, "ANT-1");
    setActiveUserId("all");
    await el.updateComplete;
    expect(el.querySelector('[data-inspector-kind="hook"]')).not.toBeNull();
    expect((el.querySelector('nh-form-field[label="User-Agent"]') as HTMLElement & { value: string }).value).toBe("Saved-UA");
    expect(readUserUiState("other").studio?.legId).toBe("ANT-1");
  });

  it("restores user state on cross-tab user changes", async () => {
    mockData();
    patchUserUiState({ studio: { legId: "L2", tplId: "last" } }, "other");
    const el = await mount();
    localStorage.setItem(ACTIVE_USER_STORAGE_KEY, "other");
    window.dispatchEvent(new StorageEvent("storage", { storageArea: localStorage, key: ACTIVE_USER_STORAGE_KEY, oldValue: null, newValue: "other" }));
    await el.updateComplete;
    expect(el.querySelector('nh-leg-card[leg-id="L2"][selected]')).not.toBeNull();
  });

  it("explicit leg navigation overrides a saved hook and lane", async () => {
    mockData();
    patchUserUiState({ studio: { legId: "L2", tplId: "last", chainNode: { tplId: "last", index: 1 } } });
    const el = await mount(document.body, "ANT-1");
    expect(el.querySelector('[data-inspector-kind="hook"]')).toBeNull();
    expect(el.querySelector('nh-leg-card[leg-id="ANT-1"][selected]')).not.toBeNull();
    expect(el.querySelector('[data-tpl-header="first"]')).not.toBeNull();
    setActiveUserId("other");
    await el.updateComplete;
    empty(el);
  });

  it.each([
    { legId: "removed", tplId: "removed", chainNode: { tplId: "removed", index: 1 } },
    { legId: 123, tplId: {}, chainNode: { tplId: "last", index: "1" } },
    { chainNode: { tplId: "last", index: -1 } },
    { chainNode: { tplId: "last", index: 0 } },
  ])("ignores unavailable or malformed selection %j", async (studio) => {
    mockData();
    localStorage.setItem(`${UI_STATE_PREFIX}all`, JSON.stringify({ studio }));
    const el = await mount();
    empty(el);
    expect(el.querySelector('[data-inspector-kind="hook"]')).toBeNull();
  });

  it("does not overwrite saved selection while cold data is pending", async () => {
    const release = mockData(true);
    patchUserUiState({ studio: { legId: "L2", tplId: "last" } });
    const el = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(el);
    await el.updateComplete;
    expect(readUserUiState().studio?.legId).toBe("L2");
    release();
    await el.whenReady;
    await el.updateComplete;
    expect(el.querySelector('nh-leg-card[leg-id="L2"][selected]')).not.toBeNull();
  });
});
