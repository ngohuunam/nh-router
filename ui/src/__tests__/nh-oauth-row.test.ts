import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/providers/oauth-row";
import type { NhOAuthRow } from "../components/providers/oauth-row";

describe("<nh-oauth-row> (§U)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders email, status badge, zero secret controls, and emits nh-oauth-action", async () => {
    const el = document.createElement("nh-oauth-row") as NhOAuthRow;
    el.providerName = "Anthropic OAuth";
    el.accountEmail = "ops@example.com";
    el.status = "expiring";
    el.expiresText = "Hết hạn sau 2 giờ";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.textContent).toContain("ops@example.com");
    expect(el.querySelector("nh-masked-secret")).toBeNull();
    expect(el.querySelector('input[type="password"]')).toBeNull();

    const buttons = Array.from(el.querySelectorAll<any>("nh-button"));
    await Promise.all(buttons.map((b) => b.updateComplete));
    const onAction = vi.fn();
    el.addEventListener("nh-oauth-action", (e) => onAction((e as CustomEvent).detail));

    const reconnectBtn = buttons.find((b) => b.label === "Kết nối lại")!.querySelector("button")!;
    reconnectBtn.click();
    expect(onAction).toHaveBeenCalledWith(expect.objectContaining({ action: "reconnect", accountEmail: "ops@example.com" }));
  });
});
