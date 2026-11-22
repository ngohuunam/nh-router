import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/common/quick-filter";
import type { NhQuickFilter } from "../components/common/quick-filter";

describe("<nh-quick-filter> (§AE)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("wraps controls in <search>, emits instant nh-filter-change, and resets cleanly", async () => {
    const el = document.createElement("nh-quick-filter") as NhQuickFilter;
    el.placeholder = "Tìm client...";
    el.chips = [
      { value: "all", label: "Tất cả" },
      { value: "enabled", label: "Đang bật" },
    ];
    el.shownCount = 1;
    el.totalCount = 4;
    el.unit = "client";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector("search")).not.toBeNull();

    const onChange = vi.fn();
    const onReset = vi.fn();
    el.addEventListener("nh-filter-change", (e) => onChange((e as CustomEvent).detail));
    el.addEventListener("nh-filter-reset", onReset);

    const input = el.querySelector<HTMLInputElement>('input[type="search"]')!;
    expect(input.getAttribute("autocorrect")).toBe("off");
    input.value = "Claude";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;

    expect(onChange).toHaveBeenCalledWith({ query: "Claude", chip: "all" });
    expect(el.textContent).toContain("Đang hiện 1/4 client");

    const chips = el.querySelectorAll<HTMLButtonElement>(".nh-quick-filter__chip");
    chips[1].click();
    await el.updateComplete;
    expect(chips[1].getAttribute("aria-pressed")).toBe("true");
    expect(onChange).toHaveBeenLastCalledWith({ query: "Claude", chip: "enabled" });

    el.querySelector<HTMLButtonElement>(".nh-quick-filter__reset")!.click();
    await el.updateComplete;
    expect(onReset).toHaveBeenCalledTimes(1);
    expect(el.query).toBe("");
    expect(el.activeChip).toBe("all");
  });
});
