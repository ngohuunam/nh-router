import { afterEach, describe, expect, it, vi } from "vitest";
import type { NhButton } from "../components/common/button";
import type { NhDialog } from "../components/common/dialog";
import "../components/providers/masked-secret";
import type { NhMaskedSecret } from "../components/providers/masked-secret";

describe("<nh-masked-secret> (§R)", () => {
  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
  });

  it("requires confirmation dialog to reveal kind=secret and auto-masks after 30s", async () => {
    vi.useFakeTimers();
    const el = document.createElement("nh-masked-secret") as NhMaskedSecret;
    el.kind = "secret";
    el.label = "API Key";
    el.value = "sk-ant-api03-secretvalue1234";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector(".nh-masked-secret__code")?.textContent?.trim()).toContain("••••1234");

    el.querySelector<HTMLButtonElement>(".nh-masked-secret__toggle-btn")?.click();
    const dlg = el.querySelector<NhDialog>("nh-dialog")!;
    await dlg.updateComplete;
    expect(dlg.querySelector("dialog")?.hasAttribute("open")).toBe(true);

    const buttons = Array.from(dlg.querySelectorAll<NhButton>("nh-button"));
    await Promise.all(buttons.map((b) => b.updateComplete));
    const confirmBtn = buttons.find((b) => b.label.includes("Hiện"))!.querySelector("button")!;
    confirmBtn.click();
    await el.updateComplete;

    expect(el.querySelector(".nh-masked-secret__code")?.textContent?.trim()).toBe("sk-ant-api03-secretvalue1234");

    vi.advanceTimersByTime(30000);
    await el.updateComplete;
    expect(el.querySelector(".nh-masked-secret__code")?.textContent?.trim()).toContain("••••1234");
  });

  it("toggles token inline without dialog and dedups copy status with NBSP", async () => {
    vi.useFakeTimers();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    const el = document.createElement("nh-masked-secret") as NhMaskedSecret;
    el.kind = "token";
    el.label = "Client Token";
    el.value = "nhc_secret_token_9876";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector("nh-dialog")).toBeNull();
    el.querySelector<HTMLButtonElement>(".nh-masked-secret__toggle-btn")?.click();
    await el.updateComplete;
    expect(el.querySelector(".nh-masked-secret__code")?.textContent?.trim()).toBe("nhc_secret_token_9876");

    const copyBtn = el.querySelector<HTMLButtonElement>(".nh-masked-secret__copy-btn")!;
    expect(copyBtn.getAttribute("command")).toBe("--copy");
    copyBtn.click();
    await Promise.resolve();
    await Promise.resolve();
    await el.updateComplete;

    const status = el.querySelector<HTMLElement>('[role="status"]')!;
    expect(status.textContent).toBe("Đã sao chép");
    expect(copyBtn.disabled).toBe(false);

    copyBtn.click();
    await Promise.resolve();
    await Promise.resolve();
    await el.updateComplete;
    expect(status.textContent).toBe("Đã sao chép\u00A0");
  });
});
