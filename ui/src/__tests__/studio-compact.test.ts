import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-studio";
import type { NhScreenStudio } from "../screens/screen-studio";
import { setActiveDraft } from "../lib/draft-store";
import { readUserUiState, resetWorkspaceConfigForTests, setActiveUserId } from "../lib/ui-state";

const templates = [
  { id: "a", name: "Chính", sort_order: 0, leg_ids: ["L1"] },
  { id: "b", name: "Dự phòng", sort_order: 1, leg_ids: ["L2"] },
  { id: "c", name: "Thử nghiệm", sort_order: 2, leg_ids: ["L3"] },
];
async function mount() {
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const payload = url.endsWith("/state") ? { version: 4, templates: structuredClone(templates), clients: [] }
      : url.endsWith("/catalog") ? { providers: [{ id: "p", name: "Provider Alpha" }], legs: [1, 2, 3].map((n) => ({
        id: `L${n}`, name: `Leg ${n}`, provider_id: "p", model_id: `model-${n}`, enabled: true,
        capabilities: {}, credentials: [{ status: "active" }], error_script: {},
      })) }
      : url.endsWith("/drafts") && init?.method === "POST" ? { draft_id: "draft-compact", base_version: 4, draft_revision: 0, state: { templates: structuredClone(templates), leg_overrides: {}, client_assignments: {} } }
      : url.endsWith("/diff") ? { draft_revision: 1, changes_count: 1, summary_lines: ["Đổi thứ tự dây"], is_destructive: false }
      : url.endsWith("/ops") && init?.method === "POST" ? { draft_revision: 1 }
      : { ok: true, ...(init?.body ? {} : {}) };
    return { ok: true, json: async () => payload };
  });
  vi.stubGlobal("fetch", fetch);
  const el = document.createElement("nh-screen-studio") as NhScreenStudio;
  document.body.append(el);
  await el.whenReady;
  await el.updateComplete;
  return { el, fetch };
}
async function search(el: HTMLElement, q: string) {
  const input = el.querySelector<HTMLInputElement>('[data-studio-search]')!;
  input.value = q;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  await (el as NhScreenStudio).updateComplete;
}
afterEach(() => {
  document.body.replaceChildren(); setActiveDraft(null); localStorage.clear(); sessionStorage.clear();
  resetWorkspaceConfigForTests(); vi.unstubAllGlobals(); vi.restoreAllMocks();
});
describe("Studio hướng A", () => {
  it("chỉ mở dây đầu và chuyển độc quyền khi chọn dây khác", async () => {
    const { el } = await mount();
    expect(el.querySelectorAll("nh-collapsible[open]")).toHaveLength(1);
    const lane = el.querySelector('[data-tpl-id="b"] nh-collapsible')!;
    lane.dispatchEvent(new CustomEvent("nh-toggle", { detail: { open: true } }));
    await el.updateComplete;
    expect(el.querySelector('[data-tpl-id="b"] nh-collapsible[open]')).not.toBeNull();
    expect(el.querySelectorAll("nh-collapsible[open]")).toHaveLength(1);
  });
  it.each(["model-2", "L2", "Leg 2", "Provider Alpha", "Dự phòng"])("tìm toàn bộ dây bằng %s mà không tạo nháp", async (q) => {
    const { el, fetch } = await mount();
    await search(el, q);
    expect(el.querySelectorAll("[data-search-leg]").length).toBeGreaterThan(0);
    expect(fetch.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });
  it("kết quả chọn đúng leg, mở dây chứa nó và xóa tìm kiếm", async () => {
    const { el } = await mount(); await search(el, "model-2");
    el.querySelector<HTMLButtonElement>('[data-search-leg="L2"]')!.click(); await el.updateComplete;
    expect(el.querySelector('[data-tpl-id="b"] nh-collapsible[open]')).not.toBeNull();
    expect(el.querySelector('nh-leg-card[leg-id="L2"][selected]')).not.toBeNull();
    expect(el.querySelector<HTMLInputElement>('[data-studio-search]')!.value).toBe("");
  });
  it("báo không tìm thấy và có thể xóa tìm", async () => {
    const { el } = await mount(); await search(el, "không-tồn-tại");
    expect(el.textContent).toContain("Không tìm thấy");
    el.querySelector<HTMLButtonElement>('[data-clear-search]')!.click(); await el.updateComplete;
    expect(el.querySelector<HTMLInputElement>('[data-studio-search]')!.value).toBe("");
  });
  it("ghim yêu thích cá nhân, đổi thứ tự DOM và phục hồi theo user", async () => {
    const { el, fetch } = await mount();
    el.querySelector<HTMLButtonElement>('[data-favorite="c"]')!.click(); await el.updateComplete;
    expect(el.querySelector("[data-tpl-id]")!.getAttribute("data-tpl-id")).toBe("c");
    expect(readUserUiState().studio?.favoriteTplIds).toEqual(["c"]);
    setActiveUserId("other"); await el.updateComplete;
    expect(el.querySelector("[data-tpl-id]")!.getAttribute("data-tpl-id")).toBe("a");
    setActiveUserId("all"); await el.updateComplete;
    expect(el.querySelector('[data-favorite="c"]')!.getAttribute("aria-pressed")).toBe("true");
    expect(fetch.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });
  it("đổi thứ tự dây qua draft op sẵn có", async () => {
    const { el, fetch } = await mount();
    el.querySelector<HTMLButtonElement>('[data-lane-next="a"]')!.click();
    await vi.waitFor(() => expect(fetch.mock.calls.some(([, init]) => String(init?.body).includes("reorder_templates"))).toBe(true));
    await vi.waitFor(() => expect(el.querySelector("[data-tpl-id]")!.getAttribute("data-tpl-id")).toBe("b"));
    const call = fetch.mock.calls.find(([, init]) => String(init?.body).includes("reorder_templates"))!;
    expect(JSON.parse(String(call[1]?.body))).toMatchObject({ tool: "reorder_templates", args: { template_ids: ["b", "a", "c"] } });
  });
});
