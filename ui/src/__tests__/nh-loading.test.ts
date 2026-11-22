import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/common/loading";
import type { NhLoading } from "../components/common/loading";

describe("<nh-loading> (§L)", () => {
  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
  });

  it("delays skeleton rendering by delayMs (300ms default) to prevent flicker", async () => {
    vi.useFakeTimers();
    const el = document.createElement("nh-loading") as NhLoading;
    el.variant = "skeleton";
    el.preset = "kpi";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector(".nh-skeleton")).toBeNull();
    vi.advanceTimersByTime(300);
    await el.updateComplete;
    expect(el.querySelector(".nh-loading__box--kpi")).not.toBeNull();
    expect(el.shadowRoot).toBeNull();
  });

  it("renders native <progress> without tabindex and handles indeterminate & determinate", async () => {
    const el = document.createElement("nh-loading") as NhLoading;
    el.variant = "progress";
    el.label = "Đang commit cấu hình…";
    document.body.appendChild(el);
    await el.updateComplete;

    const prog = el.querySelector("progress")!;
    expect(prog.hasAttribute("tabindex")).toBe(false);
    expect(prog.hasAttribute("value")).toBe(false);

    el.value = 60;
    await el.updateComplete;
    expect(prog.getAttribute("value")).toBe("60");
  });

  it("emits nh-retry in error variant and displays live-lost badge", async () => {
    const el = document.createElement("nh-loading") as NhLoading;
    el.variant = "error";
    el.errorMessage = "Mất kết nối API";
    document.body.appendChild(el);
    await el.updateComplete;

    const retried = vi.fn();
    el.addEventListener("nh-retry", retried);
    el.querySelector<HTMLButtonElement>("nh-button button")?.click();
    expect(retried).toHaveBeenCalledTimes(1);

    el.variant = "live-lost";
    el.attempt = 3;
    el.lastUpdated = "14:22:09";
    await el.updateComplete;
    expect(el.textContent).toContain("Đang kết nối lại… (lần 3)");
    expect(el.textContent).toContain("14:22:09");
  });
});
