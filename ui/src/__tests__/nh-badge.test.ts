import { afterEach, describe, expect, it, vi } from "vitest";
import { html } from "lit";
import "../components/common/badge";
import type { NhBadge } from "../components/common/badge";

describe("nh-badge (§B)", () => {
  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
  });

  it("renders into Light DOM (no shadowRoot) with default neutral/md classes", async () => {
    const el = document.createElement("nh-badge") as NhBadge;
    el.label = "Đã tắt";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const pill = el.querySelector(".nh-badge");
    expect(pill).not.toBeNull();
    expect(pill?.classList.contains("nh-badge--neutral")).toBe(true);
    expect(pill?.classList.contains("nh-badge--md")).toBe(true);
    expect(pill?.textContent?.trim()).toBe("Đã tắt");
  });

  it("falls back to initial Light DOM textContent when label prop is omitted", async () => {
    const el = document.createElement("nh-badge") as NhBadge;
    el.textContent = "Active";
    document.body.appendChild(el);
    await el.updateComplete;

    const pill = el.querySelector(".nh-badge");
    expect(pill?.textContent?.trim()).toBe("Active");
  });

  it("applies semantic, chain variants and size modifiers (sm, xs)", async () => {
    const el = document.createElement("nh-badge") as NhBadge;
    el.variant = "chain-vision";
    el.size = "sm";
    el.label = "VISION";
    document.body.appendChild(el);
    await el.updateComplete;

    const pill = el.querySelector(".nh-badge");
    expect(pill?.classList.contains("nh-badge--chain-vision")).toBe(true);
    expect(pill?.classList.contains("nh-badge--sm")).toBe(true);

    el.variant = "error";
    el.size = "xs";
    el.label = "bắt buộc";
    await el.updateComplete;
    expect(pill?.classList.contains("nh-badge--error")).toBe(true);
    expect(pill?.classList.contains("nh-badge--xs")).toBe(true);
  });

  it("renders dot and icon with aria-hidden='true' (icon takes precedence over dot)", async () => {
    const el = document.createElement("nh-badge") as NhBadge;
    el.variant = "success";
    el.dot = true;
    el.label = "Active";
    document.body.appendChild(el);
    await el.updateComplete;

    const dot = el.querySelector(".nh-badge__dot");
    expect(dot).not.toBeNull();
    expect(dot?.getAttribute("aria-hidden")).toBe("true");
    expect(el.querySelector(".nh-badge__icon")).toBeNull();

    el.icon = html`<svg viewBox="0 0 24 24"><path d="M20 6 9 17l-5-5" /></svg>`;
    await el.updateComplete;

    const icon = el.querySelector(".nh-badge__icon");
    expect(icon).not.toBeNull();
    expect(icon?.getAttribute("aria-hidden")).toBe("true");
    expect(el.querySelector(".nh-badge__dot")).toBeNull();
  });

  it("counts down cooldownSeconds per second, transitions to Active, and dispatches nh-cooldown-end", async () => {
    vi.useFakeTimers();

    const el = document.createElement("nh-badge") as NhBadge;
    el.cooldownSeconds = 3;
    document.body.appendChild(el);
    await el.updateComplete;

    let endedDetail: { previousSeconds: number } | null = null;
    document.body.addEventListener(
      "nh-cooldown-end",
      (ev: Event) => {
        endedDetail = (ev as CustomEvent<{ previousSeconds: number }>).detail;
      },
      { once: true }
    );

    const pill = el.querySelector(".nh-badge");
    expect(pill?.classList.contains("nh-badge--warning")).toBe(true);
    expect(el.querySelector(".nh-badge__dot")).not.toBeNull();
    expect(pill?.textContent?.trim()).toBe("Cooldown 3s");

    await vi.advanceTimersByTimeAsync(1000);
    await el.updateComplete;
    expect(pill?.textContent?.trim()).toBe("Cooldown 2s");

    await vi.advanceTimersByTimeAsync(2000);
    await el.updateComplete;
    expect(pill?.classList.contains("nh-badge--success")).toBe(true);
    expect(pill?.textContent?.trim()).toBe("Active");
    expect(endedDetail).toEqual({ previousSeconds: 3 });
  });

  it("stops countdown timer when disconnected from DOM", async () => {
    vi.useFakeTimers();

    const el = document.createElement("nh-badge") as NhBadge;
    el.cooldownSeconds = 2;
    document.body.appendChild(el);
    await el.updateComplete;

    let ended = 0;
    document.body.addEventListener("nh-cooldown-end", () => {
      ended += 1;
    });

    el.remove();
    await vi.advanceTimersByTimeAsync(3000);
    expect(ended).toBe(0);
  });
});
