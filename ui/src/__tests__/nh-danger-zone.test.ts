import { afterEach, describe, expect, it, vi } from "vitest";
import type { NhButton } from "../components/common/button";
import type { NhDialog } from "../components/common/dialog";
import "../components/providers/danger-zone";
import type { NhDangerZone } from "../components/providers/danger-zone";

describe("<nh-danger-zone> (§S)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("supports locked state with aria-describedby reason and unlocked dialog confirmation", async () => {
    const el = document.createElement("nh-danger-zone") as NhDangerZone;
    el.heading = "Xóa provider";
    el.description = "Gỡ toàn bộ leg thuộc provider này.";
    el.actionLabel = "Xóa provider";
    el.confirmLabel = "Xóa vĩnh viễn";
    el.locked = true;
    el.lockReason = "Còn 2 leg đang gắn với template Studio.";
    document.body.appendChild(el);
    await el.updateComplete;
    const triggerHost = el.querySelector<NhButton>(".nh-danger-zone__trigger")!;
    await triggerHost.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const triggerBtn = triggerHost.querySelector<HTMLButtonElement>("button")!;
    expect(triggerBtn.disabled).toBe(true);
    const lockId = el.querySelector(".nh-danger-zone__lock")?.getAttribute("id");
    expect(lockId).toBeTruthy();
    expect(triggerBtn.getAttribute("aria-describedby")).toBe(lockId);

    el.locked = false;
    await el.updateComplete;
    await triggerHost.updateComplete;
    expect(triggerBtn.disabled).toBe(false);

    const confirmed = vi.fn();
    el.addEventListener("nh-danger-confirm", confirmed);
    triggerBtn.click();
    const dlg = el.querySelector<NhDialog>("nh-dialog")!;
    await dlg.updateComplete;
    expect(dlg.querySelector("dialog")?.hasAttribute("open")).toBe(true);

    const footerBtns = Array.from(dlg.querySelectorAll<NhButton>("nh-button"));
    await Promise.all(footerBtns.map((b) => b.updateComplete));
    expect(footerBtns[0].label).toBe("Hủy bỏ");
    footerBtns[1].querySelector("button")!.click();
    expect(confirmed).toHaveBeenCalledTimes(1);
  });
});
