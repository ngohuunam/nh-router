import { afterEach, describe, expect, it, vi } from "vitest";
import type { NhPopover } from "../components/common/popover";
import "../components/logs/tag-chip";
import { hashTagColorIndex, type NhTagChip } from "../components/logs/tag-chip";

describe("<nh-tag-chip> (§Y)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("maps tags deterministically across 8 palette indices and supports editable bar", async () => {
    expect(hashTagColorIndex("slow-upstream")).toBe(hashTagColorIndex("slow-upstream"));
    expect(hashTagColorIndex("slow-upstream")).toBeGreaterThanOrEqual(0);
    expect(hashTagColorIndex("slow-upstream")).toBeLessThan(8);

    const el = document.createElement("nh-tag-chip") as NhTagChip;
    el.mode = "bar";
    el.tags = ["bug-502"];
    el.availableTags = ["bug-502", "cache-miss", "high-cost"];
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const onRemove = vi.fn();
    el.addEventListener("nh-tag-remove", (e) => onRemove((e as CustomEvent).detail));
    el.querySelector<HTMLButtonElement>(".nh-tag-chip__remove")?.click();
    expect(onRemove).toHaveBeenCalledWith({ tag: "bug-502" });

    const onAdd = vi.fn();
    el.addEventListener("nh-tag-add", (e) => onAdd((e as CustomEvent).detail));
    const pop = el.querySelector<NhPopover>("nh-popover")!;
    await pop.updateComplete;
    const input = pop.querySelector<HTMLInputElement>(".nh-tag-chip__create-input")!;
    input.value = "urgent";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    expect(onAdd).toHaveBeenCalledWith({ tag: "urgent" });
  });

  it("emits nh-tag-click with stopPropagation on mode=chip click", async () => {
    const parentClicks = vi.fn();
    const wrap = document.createElement("div");
    wrap.addEventListener("click", parentClicks);
    const chip = document.createElement("nh-tag-chip") as NhTagChip;
    chip.mode = "chip";
    chip.label = "wire-drift";
    wrap.appendChild(chip);
    document.body.appendChild(wrap);
    await chip.updateComplete;

    const clicked: CustomEvent[] = [];
    chip.addEventListener("nh-tag-click", (e) => clicked.push(e as CustomEvent));
    chip.querySelector<HTMLButtonElement>("button.nh-tag-chip")?.click();
    expect(clicked).toHaveLength(1);
    expect(clicked[0]?.detail).toEqual({ tag: "wire-drift" });
    expect(parentClicks).not.toHaveBeenCalled();
  });
});
