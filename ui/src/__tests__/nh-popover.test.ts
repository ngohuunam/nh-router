import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/common/popover";
import type { NhPopover, NhPopoverItem } from "../components/common/popover";

const MENU_ITEMS: NhPopoverItem[] = [
  { id: "clone", label: "Nhân bản" },
  { id: "rename", label: "Đổi tên" },
  { id: "sep-1", label: "", separator: true },
  { id: "delete", label: "Xóa template", danger: true },
  { id: "locked", label: "Xóa bị khóa", disabled: true, disabledReason: "Đang gán cho 2 ô" },
];

describe("<nh-popover> (§J)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders into Light DOM with commandfor/command and immediate sibling popover", async () => {
    const el = document.createElement("nh-popover") as NhPopover;
    el.mode = "menu";
    el.triggerLabel = "Thao tác";
    el.items = MENU_ITEMS;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const trigger = el.querySelector<HTMLButtonElement>(".nh-popover__trigger")!;
    const panel = el.querySelector<HTMLElement>("[popover]")!;
    expect(trigger.getAttribute("command")).toBe("toggle-popover");
    expect(trigger.getAttribute("popovertarget")).toBeNull();
    expect(trigger.getAttribute("commandfor")).toBe(panel.id);
    expect(trigger.nextElementSibling).toBe(panel);
    expect(panel.querySelector("hr.nh-popover__separator")).not.toBeNull();
  });

  it("opens, filters disabled items, emits nh-popover-select, and closes on Esc", async () => {
    const el = document.createElement("nh-popover") as NhPopover;
    el.mode = "menu";
    el.triggerLabel = "Menu";
    el.items = MENU_ITEMS;
    document.body.appendChild(el);
    await el.updateComplete;

    const selected = vi.fn();
    el.addEventListener("nh-popover-select", (e) => selected((e as CustomEvent).detail));

    const trigger = el.querySelector<HTMLButtonElement>(".nh-popover__trigger")!;
    trigger.click();
    await el.updateComplete;
    expect(trigger.getAttribute("aria-expanded")).toBe("true");

    const disabledBtn = Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-popover__item")).find(
      (b) => b.getAttribute("aria-disabled") === "true",
    )!;
    disabledBtn.click();
    expect(selected).not.toHaveBeenCalled();

    const cloneBtn = el.querySelector<HTMLButtonElement>(".nh-popover__item")!;
    cloneBtn.click();
    expect(selected).toHaveBeenCalledWith(expect.objectContaining({ id: "clone" }));

    trigger.click();
    await el.updateComplete;
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await el.updateComplete;
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
  });

  it("auto-shows <search> when dropdown has > 8 items and filters items", async () => {
    const el = document.createElement("nh-popover") as NhPopover;
    el.mode = "dropdown";
    el.triggerLabel = "Lấy từ API";
    el.items = Array.from({ length: 10 }, (_, i) => ({
      id: `m-${i}`,
      label: `claude-model-${i}`,
      description: i === 5 ? "special vision" : "text",
    }));
    document.body.appendChild(el);
    await el.updateComplete;

    const input = el.querySelector<HTMLInputElement>("search input[type='search']")!;
    expect(input).not.toBeNull();
    input.value = "vision";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;

    const visibleItems = el.querySelectorAll(".nh-popover__item");
    expect(visibleItems.length).toBe(1);
    expect(visibleItems[0].textContent).toContain("claude-model-5");
  });

  it("renders tooltip mode with popover='hint', interestfor, and aria-describedby", async () => {
    const el = document.createElement("nh-popover") as NhPopover;
    el.mode = "tooltip";
    el.triggerLabel = "Giải thích";
    el.tooltipText = "Cổng AND kiểm tra toàn bộ điều kiện.";
    document.body.appendChild(el);
    await el.updateComplete;

    const trigger = el.querySelector<HTMLButtonElement>(".nh-popover__trigger")!;
    const panel = el.querySelector<HTMLElement>("[popover]")!;
    expect(panel.getAttribute("popover")).toBe("hint");
    expect(panel.getAttribute("role")).toBe("tooltip");
    expect(trigger.getAttribute("interestfor")).toBe(panel.id);
    expect(trigger.getAttribute("aria-describedby")).toBe(panel.id);
  });
});
