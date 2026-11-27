import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/studio/leg-card";
import type { NhLegCard } from "../components/studio/leg-card";

describe("<nh-leg-card> (§O)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders card states, blocked capabilities, draftNew/shared badges in Light DOM", async () => {
    const el = document.createElement("nh-leg-card") as NhLegCard;
    el.legId = "A-1";
    el.name = "A-1";
    el.providerName = "Prov A";
    el.keyCount = 3;
    el.capabilities = [
      { key: "TEXT", allowed: true },
      { key: "TOOL", allowed: false },
    ];
    el.draftNew = true;
    el.shared = true;
    el.draggable = true;
    el.statsText = "120 req · 0% lỗi · 42% cache";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector(".nh-leg-card--draft-new")).not.toBeNull();
    expect(el.querySelector(".nh-leg-card__cap--blocked")?.textContent).toBe("✕ TOOL");
    expect(el.textContent).toContain("+ NHÁP");
    expect(el.textContent).toContain("dùng chung");
    expect(typeof el.connectedMoveCallback).toBe("function");

    const onSelect = vi.fn();
    el.addEventListener("nh-leg-select", (e) => onSelect((e as CustomEvent).detail));
    el.querySelector<HTMLButtonElement>(".nh-leg-card__select-btn")!.click();
    expect(onSelect).toHaveBeenCalledWith({ legId: "A-1" });
  });

  it("renders catalog variant and disables add button when alreadyInChain", async () => {
    const el = document.createElement("nh-leg-card") as NhLegCard;
    el.variant = "catalog";
    el.legId = "B-1";
    el.name = "B-1";
    el.providerName = "Prov B";
    el.modelId = "gpt-4o";
    el.alreadyInChain = true;
    document.body.appendChild(el);
    await el.updateComplete;

    const btn = el.querySelector<HTMLButtonElement>("nh-button button")!;
    expect(btn.disabled).toBe(true);
    expect(el.textContent).toContain("Đã có trong dây");
  });

  it("renders inline switch for per-chain toggle, emits nh-leg-toggle without nh-leg-select, and honors chainDisabled/toggleDisabled/hideToggle", async () => {
    const el = document.createElement("nh-leg-card") as NhLegCard;
    el.legId = "A-1";
    el.name = "Primary";
    el.providerName = "Prov A";
    el.status = "active";
    document.body.appendChild(el);
    await el.updateComplete;

    const sw = el.querySelector<HTMLInputElement>('input[role="switch"]')!;
    expect(sw).not.toBeNull();
    expect(sw.checked).toBe(true);
    expect(sw.disabled).toBe(false);

    const onSelect = vi.fn();
    const onToggle = vi.fn();
    el.addEventListener("nh-leg-select", (e) => onSelect((e as CustomEvent).detail));
    el.addEventListener("nh-leg-toggle", (e) => onToggle((e as CustomEvent).detail));
    sw.click();
    expect(onToggle).toHaveBeenCalledWith({ legId: "A-1", enabled: false });
    expect(onSelect).not.toHaveBeenCalled();

    el.chainDisabled = true;
    await el.updateComplete;
    expect(el.querySelector(".nh-leg-card--chain-disabled")).not.toBeNull();
    expect(el.querySelector(".nh-leg-card--paused")).not.toBeNull();
    expect(el.textContent).toContain("đã tắt trên dây này — bị bỏ qua");
    expect(el.querySelector<HTMLInputElement>('input[role="switch"]')!.checked).toBe(false);

    el.toggleDisabled = true;
    await el.updateComplete;
    expect(el.querySelector<HTMLInputElement>('input[role="switch"]')!.disabled).toBe(true);

    el.hideToggle = true;
    await el.updateComplete;
    expect(el.querySelector('input[role="switch"]')).toBeNull();
  });
});
