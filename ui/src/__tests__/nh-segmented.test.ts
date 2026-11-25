import { afterEach, describe, expect, it } from "vitest";
import "../components/common/segmented";
import type { NhSegmented, NhSegmentedOption } from "../components/common/segmented";

const TIME_OPTIONS: NhSegmentedOption[] = [
  { value: "1h", label: "1H" },
  { value: "24h", label: "24H" },
  { value: "7d", label: "7D" },
  { value: "30d", label: "30D" },
];

describe("nh-segmented (§D)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders into Light DOM with role=radiogroup and always keeps 1 selected item", async () => {
    const el = document.createElement("nh-segmented") as NhSegmented;
    el.options = TIME_OPTIONS;
    el.label = "Khoảng thời gian";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const group = el.querySelector('[role="radiogroup"]');
    expect(group).not.toBeNull();
    expect(group?.getAttribute("aria-label")).toBe("Khoảng thời gian");

    const radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    expect(radios).toHaveLength(4);
    expect(radios[0]?.getAttribute("aria-checked")).toBe("true");
    expect(radios[0]?.tabIndex).toBe(0);
    expect(radios[1]?.getAttribute("aria-checked")).toBe("false");
    expect(radios[1]?.tabIndex).toBe(-1);
  });

  it("auto-populates Allow/Block options in allow-block variant with non-color cues and hint", async () => {
    const el = document.createElement("nh-segmented") as NhSegmented;
    el.variant = "allow-block";
    el.value = "block";
    el.hint = "đang chặn (khác mặc định)";
    document.body.appendChild(el);
    await el.updateComplete;

    const radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    expect(radios).toHaveLength(2);
    expect(radios[0]?.getAttribute("aria-checked")).toBe("false");
    expect(radios[0]?.textContent?.trim()).toBe("Allow");

    expect(radios[1]?.getAttribute("aria-checked")).toBe("true");
    expect(radios[1]?.classList.contains("nh-segmented__item--block")).toBe(true);
    const cue = radios[1]?.querySelector(".nh-segmented__cue");
    expect(cue?.getAttribute("aria-hidden")).toBe("true");
    expect(cue?.textContent?.trim()).toBe("✕");

    el.value = "allow";
    await el.updateComplete;
    expect(radios[0]?.getAttribute("aria-checked")).toBe("true");
    expect(radios[0]?.classList.contains("nh-segmented__item--allow")).toBe(true);
    expect(radios[0]?.querySelector(".nh-segmented__cue")?.textContent?.trim()).toBe("✓");

    const hint = el.querySelector(".nh-segmented__hint");
    expect(hint?.textContent?.trim()).toBe("đang chặn (khác mặc định)");
  });

  it("dispatches nh-change when selecting another option and ignores re-clicking selected", async () => {
    const el = document.createElement("nh-segmented") as NhSegmented;
    el.options = TIME_OPTIONS;
    el.value = "24h";
    document.body.appendChild(el);
    await el.updateComplete;

    const events: CustomEvent[] = [];
    el.addEventListener("nh-change", (e) => events.push(e as CustomEvent));

    const radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    radios[1]?.click();
    await el.updateComplete;
    expect(events).toHaveLength(0);

    radios[2]?.click();
    await el.updateComplete;
    expect(events).toHaveLength(1);
    expect(events[0]?.bubbles).toBe(true);
    expect(events[0]?.detail).toEqual({
      value: "7d",
      previousValue: "24h",
      option: TIME_OPTIONS[2],
    });
    expect(el.value).toBe("7d");
  });

  it("supports ArrowRight, ArrowLeft, Home, End keyboard navigation skipping disabled options", async () => {
    const opts: NhSegmentedOption[] = [
      { value: "1h", label: "1H" },
      { value: "24h", label: "24H", disabled: true },
      { value: "7d", label: "7D" },
      { value: "30d", label: "30D" },
    ];
    const el = document.createElement("nh-segmented") as NhSegmented;
    el.options = opts;
    el.value = "1h";
    document.body.appendChild(el);
    await el.updateComplete;

    const radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    radios[0]?.focus();
    radios[0]?.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    await el.updateComplete;

    expect(el.value).toBe("7d");
    expect(document.activeElement).toBe(radios[2]);

    radios[2]?.dispatchEvent(new KeyboardEvent("keydown", { key: "End", bubbles: true }));
    await el.updateComplete;
    expect(el.value).toBe("30d");
    expect(document.activeElement).toBe(radios[3]);

    radios[3]?.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    await el.updateComplete;
    expect(el.value).toBe("1h");
    expect(document.activeElement).toBe(radios[0]);

    radios[0]?.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }));
    await el.updateComplete;
    expect(el.value).toBe("30d");
    expect(document.activeElement).toBe(radios[3]);
  });

  it("blocks interaction when disabled=true", async () => {
    const el = document.createElement("nh-segmented") as NhSegmented;
    el.variant = "allow-block";
    el.value = "allow";
    el.disabled = true;
    document.body.appendChild(el);
    await el.updateComplete;

    const group = el.querySelector('[role="radiogroup"]');
    expect(group?.getAttribute("aria-disabled")).toBe("true");

    let fired = 0;
    el.addEventListener("nh-change", () => {
      fired += 1;
    });

    const radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    expect(radios.every((r) => r.disabled)).toBe(true);
    radios[1]?.click();
    await el.updateComplete;
    expect(fired).toBe(0);
    expect(el.value).toBe("allow");
  });

  it("keeps unmatched value unselected when allow-unmatched is set and preserves roving tabindex", async () => {
    const opts: NhSegmentedOption[] = [
      { value: "standard", label: "Chuẩn" },
      { value: "persistent", label: "Kiên trì" },
      { value: "fail_fast", label: "Dừng ngay" },
    ];
    const el = document.createElement("nh-segmented") as NhSegmented;
    el.allowUnmatched = true;
    el.options = opts;
    el.value = "custom";
    document.body.appendChild(el);
    await el.updateComplete;

    let radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    expect(radios.every((r) => r.getAttribute("aria-checked") === "false")).toBe(true);
    expect(radios.every((r) => !r.classList.contains("nh-segmented__item--selected"))).toBe(true);
    expect(radios[0]?.tabIndex).toBe(0);
    expect(radios[1]?.tabIndex).toBe(-1);

    // When first option is disabled, first enabled option receives tabIndex = 0
    el.options = [
      { value: "standard", label: "Chuẩn", disabled: true },
      { value: "persistent", label: "Kiên trì" },
      { value: "fail_fast", label: "Dừng ngay" },
    ];
    await el.updateComplete;
    radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    expect(radios[0]?.tabIndex).toBe(-1);
    expect(radios[1]?.tabIndex).toBe(0);
  });

  it("fires nh-change with previousValue='custom' on click or Home/ArrowRight when allow-unmatched is set", async () => {
    const opts: NhSegmentedOption[] = [
      { value: "standard", label: "Chuẩn" },
      { value: "persistent", label: "Kiên trì" },
      { value: "fail_fast", label: "Dừng ngay" },
    ];
    const el = document.createElement("nh-segmented") as NhSegmented;
    el.allowUnmatched = true;
    el.options = opts;
    el.value = "custom";
    document.body.appendChild(el);
    await el.updateComplete;

    const events: CustomEvent[] = [];
    el.addEventListener("nh-change", (e) => events.push(e as CustomEvent));

    let radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    radios[0]?.click();
    await el.updateComplete;
    expect(events).toHaveLength(1);
    expect(events[0]?.detail).toEqual({
      value: "standard",
      previousValue: "custom",
      option: opts[0],
    });
    expect(el.value).toBe("standard");

    // Reset back to unmatched "custom" and test Home key -> selects index 0 ("standard")
    el.value = "custom";
    await el.updateComplete;
    radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    radios[0]?.focus();
    radios[0]?.dispatchEvent(new KeyboardEvent("keydown", { key: "Home", bubbles: true }));
    await el.updateComplete;
    expect(events).toHaveLength(2);
    expect(events[1]?.detail).toEqual({
      value: "standard",
      previousValue: "custom",
      option: opts[0],
    });

    // Reset back to unmatched "custom" and test ArrowRight from index 0 -> selects index 1
    el.value = "custom";
    await el.updateComplete;
    radios = Array.from(el.querySelectorAll('[role="radio"]')) as HTMLButtonElement[];
    radios[0]?.focus();
    radios[0]?.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    await el.updateComplete;
    expect(events).toHaveLength(3);
    expect(events[2]?.detail).toEqual({
      value: "persistent",
      previousValue: "custom",
      option: opts[1],
    });
  });
});
