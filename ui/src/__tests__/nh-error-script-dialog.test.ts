import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/studio/error-script-dialog";
import type { NhErrorScriptDialog } from "../components/studio/error-script-dialog";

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

  it("renders native <nh-dialog>, 6 error classes, preset segmented, and step chips in Light DOM", async () => {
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
    expect(el.querySelectorAll("[data-error-class]").length).toBe(6);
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
      (b) => b.textContent?.includes("Lưu vào bản nháp"),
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
});
