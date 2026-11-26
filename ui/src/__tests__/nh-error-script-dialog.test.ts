import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/studio/error-script-dialog";
import { validateErrorScriptMap, type NhErrorScriptDialog } from "../components/studio/error-script-dialog";

async function settleDialog(el: NhErrorScriptDialog): Promise<void> {
  await el.updateComplete;
  const dlg = el.querySelector<any>("nh-dialog");
  if (dlg) await dlg.updateComplete;
  const children = Array.from(el.querySelectorAll<any>("nh-button, nh-segmented, nh-popover"));
  await Promise.all(children.map((c) => c.updateComplete));
}

describe("<nh-error-script-dialog> (§P)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders native <nh-dialog>, 7 error classes, preset segmented, and step chips in Light DOM", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.setAttribute("leg-id", "A-1");
    el.open = true;
    el.providerLabel = "Prov A";
    el.modelId = "claude-sonnet";
    document.body.appendChild(el);
    await settleDialog(el);

    expect(el.shadowRoot).toBeNull();
    expect(el.legId).toBe("A-1");
    expect(el.querySelector("nh-dialog dialog")?.hasAttribute("open")).toBe(true);
    expect(el.querySelectorAll("[data-error-class]").length).toBe(7);
    expect(el.querySelector('[data-error-class="turn_limit"]')).not.toBeNull();
    expect(el.querySelector(".nh-esd__chip--stop")).not.toBeNull();
  });

  it("validates terminal steps, blocks saving invalid chains, and emits save-script when valid", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    document.body.appendChild(el);
    await settleDialog(el);

    const row5xx = el.querySelector('[data-error-class="5xx"]')!;
    const removeBtns = row5xx.querySelectorAll<HTMLButtonElement>(".nh-esd__chip-btn[aria-label='Gỡ bước']");
    removeBtns[removeBtns.length - 1].click(); // remove terminal next_leg, leaving only retry
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__validation--err")).not.toBeNull();
    const saveHost = Array.from(el.querySelectorAll<HTMLElement>("nh-button")).find(
      (b) => b.textContent?.includes("Lưu kịch bản"),
    )!;
    const saveBtn = saveHost.querySelector<HTMLButtonElement>("button")!;
    expect(saveBtn.disabled).toBe(true);

    // Add stop via popover select
    const addPopover = row5xx.querySelector("nh-popover")!;
    addPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "stop" }, bubbles: true }));
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__validation--ok")).not.toBeNull();
    expect(saveBtn.disabled).toBe(false);

    const saved = vi.fn();
    el.addEventListener("save-script", (e) => saved((e as CustomEvent).detail));
    saveBtn.click();
    expect(saved).toHaveBeenCalledWith(expect.objectContaining({ legId: "A-1" }));
  });

  it("allows returning from dirty custom state to Chuẩn, preserves custom on Giữ lại, and applies on confirm", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    el.preset = "standard";
    document.body.appendChild(el);
    await settleDialog(el);

    // Edit 5xx to enter dirty "custom" state
    const row5xx = el.querySelector('[data-error-class="5xx"]')!;
    const addPopover = row5xx.querySelector("nh-popover")!;
    addPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "stop" }, bubbles: true }));
    await settleDialog(el);

    const seg = el.querySelector("nh-segmented")!;
    expect(seg.querySelector(".nh-segmented__hint")?.textContent?.trim()).toBe("Đang tùy chỉnh thủ công");
    let radios = Array.from(seg.querySelectorAll<HTMLButtonElement>('[role="radio"]'));
    expect(radios.every((r) => r.getAttribute("aria-checked") === "false")).toBe(true);

    // Click "Chuẩn" -> confirmation banner appears
    radios[0]!.click();
    await settleDialog(el);
    expect(el.querySelector(".nh-esd__confirm-preset")).not.toBeNull();

    // Click "Giữ lại" -> banner closes, custom stays unselected
    const keepBtn = Array.from(el.querySelectorAll<HTMLElement>(".nh-esd__confirm-preset nh-button")).find(
      (b) => b.getAttribute("label") === "Giữ lại",
    )!;
    keepBtn.querySelector("button")!.click();
    await settleDialog(el);
    expect(el.querySelector(".nh-esd__confirm-preset")).toBeNull();
    radios = Array.from(seg.querySelectorAll<HTMLButtonElement>('[role="radio"]'));
    expect(radios.every((r) => r.getAttribute("aria-checked") === "false")).toBe(true);

    // Click "Chuẩn" again -> banner MUST appear again, then click "Áp dụng preset"
    radios[0]!.click();
    await settleDialog(el);
    expect(el.querySelector(".nh-esd__confirm-preset")).not.toBeNull();
    const applyBtn = Array.from(el.querySelectorAll<HTMLElement>(".nh-esd__confirm-preset nh-button")).find(
      (b) => b.getAttribute("label") === "Áp dụng preset",
    )!;
    applyBtn.querySelector("button")!.click();
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__confirm-preset")).toBeNull();
    radios = Array.from(seg.querySelectorAll<HTMLButtonElement>('[role="radio"]'));
    expect(radios[0]!.getAttribute("aria-checked")).toBe("true");
    expect(seg.querySelector(".nh-segmented__hint")).toBeNull();
  });

  it("immediately switches non-dirty custom dialog to Chuẩn without confirm banner and emits preset='standard'", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    el.preset = "custom";
    el.script = {
      "429": [{ action: "next_leg" }],
      "5xx": [{ action: "stop" }],
      timeout: [{ action: "next_leg" }],
      network: [{ action: "next_leg" }],
      "401_403": [{ action: "next_leg" }],
      other: [{ action: "next_leg" }],
    };
    document.body.appendChild(el);
    await settleDialog(el);

    const radios = Array.from(el.querySelectorAll<HTMLButtonElement>('nh-segmented [role="radio"]'));
    expect(radios.every((r) => r.getAttribute("aria-checked") === "false")).toBe(true);

    radios[0]!.click();
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__confirm-preset")).toBeNull();
    expect(radios[0]!.getAttribute("aria-checked")).toBe("true");

    const saved = vi.fn();
    el.addEventListener("save-script", (e) => saved((e as CustomEvent).detail));
    const saveBtn = Array.from(el.querySelectorAll<HTMLElement>("nh-button"))
      .find((b) => b.getAttribute("label") === "Lưu kịch bản")!
      .querySelector("button")!;
    saveBtn.click();
    expect(saved).toHaveBeenCalledWith(expect.objectContaining({ legId: "A-1", preset: "standard" }));
  });

  it("enforces strict ceiling lock on turn_limit -> stop when turnLimitEligible=false and unlocks when true", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    el.turnLimitEligible = false;
    el.script = { turn_limit: [{ action: "stop" }] };
    document.body.appendChild(el);
    await settleDialog(el);

    const turnRow = el.querySelector('[data-error-class="turn_limit"]')!;
    expect(turnRow.querySelector(".nh-esd__row-lock")?.textContent).toContain("Đã khóa");
    const stopQuickBtn = Array.from(turnRow.querySelectorAll<HTMLButtonElement>(".nh-esd__turn-btn")).find((b) =>
      b.textContent?.includes("Dừng (HTTP 400)"),
    )!;
    expect(stopQuickBtn.disabled).toBe(true);

    // Invalid script with turn_limit: stop while !turnLimitEligible blocks Save
    expect(el.querySelector(".nh-esd__validation--err")).not.toBeNull();
    const saveBtn = Array.from(el.querySelectorAll<HTMLElement>("nh-button"))
      .find((b) => b.getAttribute("label") === "Lưu kịch bản")!
      .querySelector("button")!;
    expect(saveBtn.disabled).toBe(true);

    expect(validateErrorScriptMap({ turn_limit: [{ action: "stop" }] }, false).errors.length).toBeGreaterThan(0);

    // Switch to turnLimitEligible = true -> unlocks Dừng (HTTP 400)
    el.turnLimitEligible = true;
    await settleDialog(el);
    expect(turnRow.querySelector(".nh-esd__row-lock")).toBeNull();
    expect(stopQuickBtn.disabled).toBe(false);
    expect(saveBtn.disabled).toBe(false);

    // Reset to next_leg then click quick button to pick stop cleanly
    const nextLegBtn = Array.from(turnRow.querySelectorAll<HTMLButtonElement>(".nh-esd__turn-btn")).find((b) =>
      b.textContent?.includes("Leg kế"),
    )!;
    nextLegBtn.click();
    await settleDialog(el);
    stopQuickBtn.click();
    await settleDialog(el);

    const saved = vi.fn();
    el.addEventListener("save-script", (e) => saved((e as CustomEvent).detail));
    saveBtn.click();
    expect(saved).toHaveBeenCalledWith(
      expect.objectContaining({
        legId: "A-1",
        script: expect.objectContaining({ turn_limit: [{ action: "stop" }] }),
      }),
    );
  });
});
