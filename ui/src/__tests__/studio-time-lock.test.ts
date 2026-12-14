import { afterEach, describe, expect, it, vi } from "vitest";
import { getActiveDraft, setActiveDraft, type ChainItem, type DraftTemplate } from "../lib/draft-store";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";
import "../screens/screen-studio";
import type { NhScreenStudio } from "../screens/screen-studio";

const defaultWindows = [
  { start_hour: 9, end_hour: 11, tz_offset: 7 },
  { start_hour: 13, end_hour: 17, tz_offset: 7 },
];
const lock = (windows = defaultWindows) => ({
  type: "hook", id: "clock", hook_type: "time_lock", mode: "allow", time_windows: windows,
}) as ChainItem;

async function mount(items: ChainItem[] = [{ type: "leg", leg_id: "L1" }]) {
  const tpl: DraftTemplate = { id: "main", name: "Main", sort_order: 0, leg_ids: ["L1"], items };
  const ops: Array<{ args: { value: Array<Record<string, unknown>> } }> = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    let payload: unknown = {};
    if (url.includes("/state")) payload = { version: 12, templates: [tpl], clients: [] };
    else if (url.includes("/catalog")) payload = {
      providers: [{ id: "p", name: "Provider", status: "active" }],
      legs: [{ id: "L1", name: "Leg 1", provider_id: "p", enabled: true, capabilities: {}, credentials: [] }],
    };
    else if (url.includes("/ops")) {
      ops.push(JSON.parse(String(init?.body)));
      payload = { draft_revision: ops.length + 1 };
    } else if (url.includes("/diff")) payload = { draft_revision: ops.length + 1, changes_count: ops.length, summary_lines: ["Hook"] };
    else if (url.endsWith("/drafts") && init?.method === "POST") payload = {
      draft_id: "time-draft", base_version: 12, draft_revision: 1,
      state: { templates: [structuredClone(tpl)], leg_overrides: {}, client_assignments: {} },
    };
    return { ok: true, json: async () => payload };
  }));
  const el = document.createElement("nh-screen-studio") as NhScreenStudio;
  document.body.appendChild(el);
  await el.whenReady;
  await el.updateComplete;
  const pop = await vi.waitFor(() => {
    const menu = Array.from(el.querySelectorAll("nh-popover")).find((p) => p.getAttribute("trigger-label") === "+ Hook");
    expect(menu).toBeDefined();
    return menu as HTMLElement & { items: Array<{ id: string; label: string }> };
  });
  return { el, ops, pop };
}
const field = (el: Element, label: string) => el.querySelector(`nh-form-field[label="${label}"]`)!;
const select = (el: Element, label: string, value: string) => el.querySelector(`nh-select[label="${label}"]`)!
  .dispatchEvent(new CustomEvent("nh-change", { detail: { value } }));
const input = (el: Element, label: string, value: string) => field(el, label)
  .dispatchEvent(new CustomEvent("nh-input", { detail: { value } }));
async function click(el: Element, label: string) {
  const button = el.querySelector(`nh-button[label="${label}"]`)! as HTMLElement & { updateComplete: Promise<boolean> };
  await button.updateComplete;
  button.querySelector("button")!.click();
}
async function openHook(el: NhScreenStudio) {
  el.querySelector<HTMLElement>('[data-chain-type="hook"]')!.click();
  await el.updateComplete;
}

afterEach(() => {
  document.body.innerHTML = "";
  setActiveDraft(null);
  localStorage.clear();
  sessionStorage.clear();
  resetWorkspaceConfigForTests();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Studio time-lock hook", () => {
  it("appends the third menu choice with two UTC+7 defaults, edits numeric wire hours and restores its form", async () => {
    const { el, ops, pop } = await mount();
    expect(pop.items.map((item) => item.id)).toEqual(["override_ua", "set_headers", "time_lock", "cache_hit_guard"]);
    expect(pop.items[2]?.label).toBe("Khóa thời gian");
    pop.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "time_lock" } }));
    await vi.waitFor(() => expect(ops).toHaveLength(1));
    expect(ops[0]?.args.value).toEqual([
      { type: "leg", leg_id: "L1" },
      expect.objectContaining({ hook_type: "time_lock", mode: "allow", time_windows: defaultWindows }),
    ]);
    await el.updateComplete;
    expect((field(el, "Bắt đầu 1 (HH:MM)") as HTMLElement & { value: string }).value).toBe("09:00");
    expect((field(el, "Độ lệch UTC 1") as HTMLElement & { value: string }).value).toBe("7");
    select(el, "Chế độ khóa thời gian", "block");
    input(el, "Bắt đầu 1 (HH:MM)", "22:30");
    await el.updateComplete;
    input(el, "Kết thúc 1 (HH:MM)", "00:00");
    await el.updateComplete;
    await click(el, "Lưu Hook");
    await vi.waitFor(() => expect(ops).toHaveLength(2));
    expect(ops[1]?.args.value[1]).toMatchObject({
      mode: "block", time_windows: [{ start_hour: 22.5, end_hour: 0, tz_offset: 7 }, defaultWindows[1]],
    });
    await vi.waitFor(() => expect(el.querySelector('[data-chain-type="hook"]')?.textContent).toContain("Block"));
    const node = el.querySelector('[data-chain-type="hook"]')!;
    expect(node.textContent).toContain("Block");
    expect(node.textContent).toContain("22:30–00:00 UTC+7");
    expect(node.textContent).toContain("13:00–17:00 UTC+7");
    el.remove();
    const restored = document.createElement("nh-screen-studio") as NhScreenStudio;
    document.body.appendChild(restored);
    await restored.whenReady;
    await restored.updateComplete;
    expect((field(restored, "Bắt đầu 1 (HH:MM)") as HTMLElement & { value: string }).value).toBe("22:30");
    expect(getActiveDraft()?.state.templates[0]?.items?.[1]).toMatchObject({ mode: "block" });
  });

  it("supports multiple ranges and validates after blur/save without saving equal, empty or malformed hours", async () => {
    const { el, ops } = await mount([lock(), { type: "leg", leg_id: "L1" }]);
    await openHook(el);
    await click(el, "Xóa khoảng giờ 2");
    await el.updateComplete;
    const removeLast = el.querySelector('nh-button[label="Xóa khoảng giờ 1"]') as HTMLElement & { disabled: boolean };
    expect(removeLast.disabled).toBe(true);
    await click(el, "Thêm khoảng giờ");
    await el.updateComplete;
    expect(field(el, "Bắt đầu 2 (HH:MM)")).not.toBeNull();
    await click(el, "Xóa khoảng giờ 2");
    await el.updateComplete;
    input(el, "Kết thúc 1 (HH:MM)", "09:00");
    await el.updateComplete;
    expect(field(el, "Kết thúc 1 (HH:MM)").getAttribute("error")).toBe("");
    field(el, "Kết thúc 1 (HH:MM)").querySelector("input")!.dispatchEvent(new FocusEvent("focusout", { bubbles: true }));
    await el.updateComplete;
    expect(field(el, "Kết thúc 1 (HH:MM)").getAttribute("error")).toContain("khác");
    await click(el, "Lưu Hook");
    expect(ops).toHaveLength(0);
    await vi.waitFor(() => expect(document.activeElement === field(el, "Kết thúc 1 (HH:MM)").querySelector("input")).toBe(true));
    for (const invalid of ["", "24:01", "9:00", "10:60", "bad"]) {
      input(el, "Kết thúc 1 (HH:MM)", invalid);
      await el.updateComplete;
      await click(el, "Lưu Hook");
      expect(ops).toHaveLength(0);
    }
    input(el, "Kết thúc 1 (HH:MM)", "11:15");
    await el.updateComplete;
    await click(el, "Lưu Hook");
    await vi.waitFor(() => expect(ops).toHaveLength(1));
    expect(ops[0]?.args.value[0]).toMatchObject({ time_windows: [{ start_hour: 9, end_hour: 11.25, tz_offset: 7 }] });
  });

  it("explains next expanded leg/inverse/tail scope and cleans unrelated data on type switches", async () => {
    const { el, ops } = await mount([{ type: "leg", leg_id: "L1" }, lock([{ start_hour: 22, end_hour: 24, tz_offset: 7 }])]);
    await openHook(el);
    const inspector = el.querySelector('[data-inspector-kind="hook"]')!;
    expect(inspector.textContent).toContain("leg kế tiếp sau khi mở rộng");
    expect(inspector.textContent).toContain("Ngoài các khoảng giờ: chặn");
    expect(inspector.textContent).toContain("kể cả leg đã tắt");
    expect(inspector.textContent).toContain("AND");
    expect(inspector.querySelector('nh-note-box[heading="Hook ở cuối template này"]')?.getAttribute("message")).toContain("leg tiếp theo trong dây cha");
    expect((field(el, "Kết thúc 1 (HH:MM)") as HTMLElement & { value: string }).value).toBe("24:00");
    await click(el, "Lưu Hook");
    await vi.waitFor(() => expect(ops).toHaveLength(1));
    expect(ops[0]?.args.value[1]).toMatchObject({ time_windows: [{ start_hour: 22, end_hour: 24, tz_offset: 7 }] });
    select(el, "Loại Hook", "set_headers");
    await el.updateComplete;
    input(el, "Headers tùy chỉnh (Tên: giá trị)", "X-Test: keep");
    await el.updateComplete;
    await click(el, "Lưu Hook");
    await vi.waitFor(() => expect(ops).toHaveLength(2));
    expect(ops[1]?.args.value[1]).toEqual({ type: "hook", id: "clock", hook_type: "set_headers", headers: { "X-Test": "keep" } });
    select(el, "Loại Hook", "time_lock");
    await el.updateComplete;
    expect(el.querySelector('nh-form-field[label="Headers tùy chỉnh (Tên: giá trị)"]')).toBeNull();
    select(el, "Chế độ khóa thời gian", "block");
    await el.updateComplete;
    expect(inspector.textContent).toContain("Ngoài các khoảng giờ: cho phép");
    await click(el, "Lưu Hook");
    await vi.waitFor(() => expect(ops).toHaveLength(3));
    expect(ops[2]?.args.value[1]).toEqual({ type: "hook", id: "clock", hook_type: "time_lock", mode: "block", time_windows: defaultWindows });
  });
});

describe("Studio cache-hit guard", () => {
  it("appends a fixed hook, explains both rules and follows the selected node when moved", async () => {
    const { el, ops, pop } = await mount();
    expect(pop.items[3]).toMatchObject({ id: "cache_hit_guard", label: "Chặn khi cache hit thấp" });
    pop.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "cache_hit_guard" } }));
    await vi.waitFor(() => expect(el.querySelector('[data-chain-type="hook"][aria-pressed="true"]')).not.toBeNull());
    const leg = { type: "leg", leg_id: "L1" };
    const hook = { type: "hook", id: expect.stringMatching(/^hook-\d+$/), hook_type: "cache_hit_guard" };
    expect(ops[0]?.args.value).toEqual([leg, hook]);
    const node = el.querySelector('[data-chain-type="hook"]')!;
    expect(node.textContent).toContain("Chặn khi cache hit thấp");
    expect(node.textContent).toMatch(/30%.*40%/);
    const inspector = el.querySelector('[data-inspector-kind="hook"]')!;
    expect(inspector.querySelector("nh-form-field, [data-time-window]")).toBeNull();
    expect(inspector.querySelectorAll("nh-select")).toHaveLength(1);
    expect(inspector.textContent).toContain("leg kế tiếp sau khi mở rộng dây con");
    expect(inspector.textContent).toContain("tổng token đầu vào");
    expect(inspector.textContent).toMatch(/dưới 30%.*5 request.*8 request liên tiếp/);
    expect(inspector.textContent).toMatch(/dưới 40%.*8 request.*10 request liên tiếp/);
    expect(inspector.textContent).toContain("trên 50%");
    expect(inspector.textContent).toContain("fallback");
    expect(inspector.textContent).toContain("độc lập");
    expect(inspector.querySelector("nh-note-box")?.getAttribute("message")).toContain("leg tiếp theo trong dây cha");
    node.querySelector<HTMLButtonElement>('[aria-label="Đưa Hook sang trái"]')!.click();
    await vi.waitFor(() => expect(el.querySelector('[data-inspector-kind="hook"]')?.textContent).toContain("Hook bước #1"));
    expect(ops[1]?.args.value).toEqual([ops[0]?.args.value[1], leg]);
    expect(el.querySelector('[data-inspector-kind="hook"] nh-note-box')).toBeNull();
  });

  it("keeps identity and label but discards UA, headers and schedules across type changes", async () => {
    const identity = { type: "hook", id: "guard", label: "Dự phòng" } as const;
    const { el, ops } = await mount([
      { ...identity, hook_type: "override_ua", ua_mode: "fallback", user_agent: "UA", headers: { "X-Test": "1" } },
      { type: "leg", leg_id: "L1" },
    ]);
    await openHook(el);
    const picker = el.querySelector('nh-select[label="Loại Hook"]')! as HTMLElement & { options: Array<{ value: string }> };
    expect(picker.options.map((o) => o.value)).toContain("cache_hit_guard");
    input(el, "Headers tùy chỉnh (Tên: giá trị)", "invalid");
    const changeAndSave = async (value: string, expected: Record<string, unknown>) => {
      const count = ops.length;
      select(el, "Loại Hook", value);
      await el.updateComplete;
      await click(el, "Lưu Hook");
      await vi.waitFor(() => expect(ops).toHaveLength(count + 1));
      expect(ops[count]?.args.value[0]).toEqual({ ...identity, hook_type: value, ...expected });
    };
    await changeAndSave("cache_hit_guard", {});
    await changeAndSave("time_lock", { mode: "allow", time_windows: defaultWindows });
    await changeAndSave("cache_hit_guard", {});
    await changeAndSave("override_ua", { ua_mode: "override" });
  });
});
