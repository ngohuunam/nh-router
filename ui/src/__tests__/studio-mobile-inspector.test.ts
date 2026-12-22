import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-studio";
import type { NhScreenStudio } from "../screens/screen-studio";
import { setActiveDraft } from "../lib/draft-store";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

const templates = [
  { id: "a", name: "Chính", sort_order: 0, leg_ids: ["L1", "L2"] },
  { id: "b", name: "Dự phòng", sort_order: 1, leg_ids: ["L3"] },
  { id: "c", name: "Thử nghiệm", sort_order: 2, leg_ids: ["L1"] },
];

function stubMobileMatch() {
  vi.stubGlobal("matchMedia", vi.fn((query: string) => ({
    matches: true, media: query, onchange: null,
    addEventListener: vi.fn(), removeEventListener: vi.fn(), addListener: vi.fn(), removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })));
}

async function mount(mobile = true) {
  if (mobile) stubMobileMatch();
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const payload = url.endsWith("/state") ? { version: 4, templates: structuredClone(templates), clients: [] }
      : url.endsWith("/catalog") ? { providers: [{ id: "p", name: "Provider Alpha" }], legs: [1, 2, 3].map((n) => ({
        id: `L${n}`, name: `Leg ${n}`, provider_id: "p", model_id: `model-${n}`, enabled: true,
        capabilities: {}, credentials: [{ status: "active" }], error_script: {},
      })) }
      : { ok: true };
    return { ok: true, json: async () => payload };
  });
  vi.stubGlobal("fetch", fetch);
  const el = document.createElement("nh-screen-studio") as NhScreenStudio;
  document.body.append(el);
  await el.whenReady;
  await el.updateComplete;
  return { el, fetch };
}

function selectLeg(el: NhScreenStudio, legId: string) {
  el.querySelector(`nh-leg-card[leg-id="${legId}"]`)!.dispatchEvent(new CustomEvent("nh-leg-select", { bubbles: true }));
}
function dock(el: NhScreenStudio) {
  return el.querySelector<HTMLButtonElement>(".nh-studio-inspector-dock")!;
}
function panel(el: NhScreenStudio) {
  return el.querySelector<HTMLElement>("#nh-studio-inspector-panel")!;
}
async function choose(el: NhScreenStudio, selector: string, value: string) {
  const select = el.querySelector<HTMLSelectElement>(selector)!;
  select.value = value;
  select.dispatchEvent(new Event("change", { bubbles: true }));
  await el.updateComplete;
}

afterEach(() => {
  document.body.replaceChildren();
  setActiveDraft(null);
  localStorage.clear();
  sessionStorage.clear();
  document.documentElement.style.overflow = "";
  resetWorkspaceConfigForTests();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Inspector mobile dạng dock + drawer", () => {
  it("thanh dock luôn có nút mở; mở drawer thì focus vào nút đóng, Escape đóng và trả focus về dock", async () => {
    const { el } = await mount();
    expect(dock(el).getAttribute("aria-expanded")).toBe("false");
    expect(panel(el).classList.contains("is-open")).toBe(false);
    expect(panel(el).getAttribute("aria-modal")).toBeNull();
    expect(document.documentElement.style.overflow).toBe("");

    dock(el).click();
    await el.updateComplete;
    expect(dock(el).getAttribute("aria-expanded")).toBe("true");
    expect(panel(el).classList.contains("is-open")).toBe(true);
    expect(panel(el).getAttribute("role")).toBe("dialog");
    expect(panel(el).getAttribute("aria-modal")).toBe("true");
    expect(document.documentElement.style.overflow).toBe("hidden");
    expect(document.activeElement).toBe(panel(el).querySelector(".nh-studio-sheet-close"));

    panel(el).dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await el.updateComplete;
    expect(panel(el).classList.contains("is-open")).toBe(false);
    expect(dock(el).getAttribute("aria-expanded")).toBe("false");
    expect(document.documentElement.style.overflow).toBe("");
    await vi.waitFor(() => expect(document.activeElement).toBe(dock(el)));
  });

  it("dùng chung panel trên desktop: không có role dialog và không khóa cuộn nền", async () => {
    const { el } = await mount(false);
    dock(el).click();
    await el.updateComplete;
    expect(panel(el).classList.contains("is-open")).toBe(true);
    expect(panel(el).getAttribute("role")).toBeNull();
    expect(panel(el).getAttribute("aria-modal")).toBeNull();
    expect(document.documentElement.style.overflow).toBe("");
  });

  it("dock hiển thị leg đang chọn; đổi leg và đổi dây ngay trong drawer, drawer vẫn mở", async () => {
    const { el } = await mount();
    expect(dock(el).textContent).toContain("Chưa chọn leg");
    selectLeg(el, "L2");
    await el.updateComplete;
    expect(dock(el).textContent).toContain("Leg 2");
    expect(dock(el).textContent).toContain("Provider Alpha · model-2");
    dock(el).click();
    await el.updateComplete;

    const quickLeg = () => el.querySelector<HTMLSelectElement>("select[data-quick-leg]")!;
    expect(quickLeg().value).toBe("L2");
    expect(Array.from(quickLeg().options).map((o) => o.value)).toEqual(["L1", "L2"]);
    await choose(el, "select[data-quick-leg]", "L1");
    expect(el.querySelector('nh-leg-card[leg-id="L1"][selected]')).not.toBeNull();
    expect(dock(el).textContent).toContain("Leg 1");
    expect(panel(el).classList.contains("is-open")).toBe(true);

    const quickTpl = el.querySelector<HTMLSelectElement>("select[data-quick-template]")!;
    await choose(el, "select[data-quick-template]", "b");
    expect(quickTpl.value).toBe("b");
    expect(el.querySelector('nh-leg-card[leg-id="L3"][selected]')).not.toBeNull();
    expect(quickLeg().value).toBe("L3");
    expect(quickLeg().options).toHaveLength(1);
    expect(dock(el).textContent).toContain("Dự phòng");
    expect(panel(el).classList.contains("is-open")).toBe(true);
    expect(document.documentElement.style.overflow).toBe("hidden");

    await choose(el, "select[data-quick-template]", "c");
    expect(quickLeg().value).toBe("L1");
    expect(dock(el).textContent).toContain("Thử nghiệm");
    expect(dock(el).textContent).not.toContain("Chính");
  });

  it("nhãn nút kịch bản lỗi gọn lại và mở dialog từ tab Chẩn đoán", async () => {
    const { el } = await mount();
    selectLeg(el, "L1");
    await el.updateComplete;
    el.querySelector<HTMLButtonElement>("#nh-inspector-tab-diagnostics")!.click();
    await el.updateComplete;
    const buttons = Array.from(el.querySelectorAll<HTMLElement>(".nh-inspector-actions nh-button"));
    const scriptBtn = buttons.find((b) => b.getAttribute("label") === "Kịch bản lỗi 7 lớp…")!;
    expect(scriptBtn).toBeTruthy();
    expect(el.querySelector(".nh-inspector-actions")!.textContent).not.toContain("Cấu hình kịch bản lỗi 7 lớp");
    expect(buttons.find((b) => b.getAttribute("label") === "Xem Logs leg này →")!.classList.contains("nh-inspector-actions__logs")).toBe(true);
    scriptBtn.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await el.updateComplete;
    expect(el.querySelector("nh-error-script-dialog")!.hasAttribute("open")).toBe(true);
  });

  it("model picker đóng bằng Escape nhưng không đóng drawer", async () => {
    const { el } = await mount();
    selectLeg(el, "L1");
    await el.updateComplete;
    el.querySelector<HTMLButtonElement>("#nh-inspector-tab-diagnostics")!.click();
    await el.updateComplete;
    dock(el).click();
    await el.updateComplete;
    expect(panel(el).classList.contains("is-open")).toBe(true);
    el.querySelector<HTMLButtonElement>(".nh-studio-model-toggle")!.click();
    await el.updateComplete;
    expect(el.querySelector(".nh-studio-model-list")).not.toBeNull();
    const input = el.querySelector<HTMLInputElement>('.nh-studio-model-picker input[type="search"]')!;
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await el.updateComplete;
    expect(panel(el).classList.contains("is-open")).toBe(true);
  });
});
