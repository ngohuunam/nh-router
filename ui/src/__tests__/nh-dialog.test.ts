import { afterEach, describe, expect, it } from "vitest";
import { html } from "lit";
import "../components/common/button";
import "../components/common/dialog";
import type { NhDialog } from "../components/common/dialog";
import { nhDialogStyles } from "../components/common/dialog/nh-dialog.styles";

describe("nh-dialog (§H)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders into Light DOM (no shadowRoot) with native <dialog>, aria-labelledby and default size", async () => {
    const el = document.createElement("nh-dialog") as NhDialog;
    el.heading = "Xóa client Cursor khỏi bản nháp?";
    el.body = html`<p>Mô tả hậu quả.</p>`;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const dlg = el.querySelector("dialog");
    expect(dlg).not.toBeNull();
    expect(dlg?.classList.contains("nh-dialog")).toBe(true);
    expect(dlg?.classList.contains("nh-dialog--form")).toBe(true);
    expect(dlg?.hasAttribute("role")).toBe(false);
    expect(dlg?.hasAttribute("aria-modal")).toBe(false);

    const title = el.querySelector(".nh-dialog__title")!;
    expect(title.textContent?.trim()).toBe("Xóa client Cursor khỏi bản nháp?");
    const labelledBy = dlg?.getAttribute("aria-labelledby");
    expect(labelledBy).toBe(title.id);
    expect(el.querySelector(".nh-dialog__body")?.textContent?.trim()).toBe("Mô tả hậu quả.");
    expect(el.querySelector(".nh-dialog__footer")).toBeNull();
  });

  it("show() opens the dialog (fallback open attribute) and emits nh-dialog-open; close() emits nh-dialog-close and resets returnValue", async () => {
    const el = document.createElement("nh-dialog") as NhDialog;
    el.heading = "Dialog test";
    document.body.appendChild(el);
    await el.updateComplete;

    let opened = 0;
    el.addEventListener("nh-dialog-open", () => {
      opened += 1;
    });
    el.show();
    await el.updateComplete;
    expect(opened).toBe(1);
    expect(el.querySelector("dialog")?.hasAttribute("open")).toBe(true);

    const dlg = el.querySelector("dialog")!;
    let closeDetail: { returnValue: string } | null = null;
    el.addEventListener("nh-dialog-close", (ev: Event) => {
      closeDetail = (ev as CustomEvent<{ returnValue: string }>).detail;
    });
    el.close("confirm");
    await el.updateComplete;
    expect(dlg.hasAttribute("open")).toBe(false);
    expect(closeDetail).toEqual({ returnValue: "confirm" });
    expect(dlg.returnValue).toBe("");
  });

  it("renders footer template and applies size='wide'", async () => {
    const el = document.createElement("nh-dialog") as NhDialog;
    el.heading = "Xem trước";
    el.size = "wide";
    el.footer = html`<nh-button variant="secondary" size="sm" label="Hủy"></nh-button>`;
    document.body.appendChild(el);
    await el.updateComplete;

    const dlg = el.querySelector("dialog")!;
    expect(dlg.classList.contains("nh-dialog--wide")).toBe(true);
    expect(dlg.classList.contains("nh-dialog--form")).toBe(false);
    const footer = el.querySelector(".nh-dialog__footer")!;
    expect(footer.querySelector("nh-button")).not.toBeNull();
  });

  it("intercepts cancel when closedby='none': prevents default, emits nh-dialog-cancel and stays open", async () => {
    const el = document.createElement("nh-dialog") as NhDialog;
    el.heading = "Form chưa lưu";
    el.closedby = "none";
    document.body.appendChild(el);
    await el.updateComplete;
    el.show();
    await el.updateComplete;

    let cancels = 0;
    el.addEventListener("nh-dialog-close", () => {
      cancels -= 100;
    });
    el.addEventListener("nh-dialog-cancel", () => {
      cancels += 1;
    });

    const dlg = el.querySelector("dialog")!;
    const cancelEvent = new Event("cancel", { cancelable: true, bubbles: false });
    dlg.dispatchEvent(cancelEvent);
    await el.updateComplete;

    expect(cancelEvent.defaultPrevented).toBe(true);
    expect(cancels).toBe(1);
    expect(dlg.hasAttribute("open")).toBe(true);
  });

  it("does not intercept cancel in default closerequest mode", async () => {
    const el = document.createElement("nh-dialog") as NhDialog;
    el.heading = "Dialog thường";
    document.body.appendChild(el);
    await el.updateComplete;

    let cancelEvents = 0;
    el.addEventListener("nh-dialog-cancel", () => {
      cancelEvents += 1;
    });

    const dlg = el.querySelector("dialog")!;
    const cancelEvent = new Event("cancel", { cancelable: true, bubbles: false });
    dlg.dispatchEvent(cancelEvent);
    await el.updateComplete;

    expect(cancelEvent.defaultPrevented).toBe(false);
    expect(cancelEvents).toBe(0);
  });

  it("requestClose() closes an unguarded dialog but is blocked by the closedby='none' guard", async () => {
    const guarded = document.createElement("nh-dialog") as NhDialog;
    guarded.heading = "Chưa lưu";
    guarded.closedby = "none";
    document.body.appendChild(guarded);
    await guarded.updateComplete;
    guarded.show();
    await guarded.updateComplete;
    guarded.requestClose();
    await guarded.updateComplete;
    expect(guarded.querySelector("dialog")?.hasAttribute("open")).toBe(true);

    const plain = document.createElement("nh-dialog") as NhDialog;
    plain.heading = "Bình thường";
    document.body.appendChild(plain);
    await plain.updateComplete;
    plain.show();
    await plain.updateComplete;

    let closedDetail: { returnValue: string } | null = null;
    plain.addEventListener("nh-dialog-close", (ev: Event) => {
      closedDetail = (ev as CustomEvent<{ returnValue: string }>).detail;
    });
    plain.requestClose();
    await plain.updateComplete;
    expect(plain.querySelector("dialog")?.hasAttribute("open")).toBe(false);
    expect(closedDetail).toEqual({ returnValue: "" });
  });

  it("sets dialogId on the inner <dialog> element", async () => {
    const el = document.createElement("nh-dialog") as NhDialog;
    el.heading = "Invoker";
    el.dialogId = "sc-dialog-declarative";
    document.body.appendChild(el);
    await el.updateComplete;
    expect(el.querySelector("dialog")?.getAttribute("id")).toBe("sc-dialog-declarative");
  });

  it("keeps flex-direction: column on dialog.nh-dialog without [open] gate for smooth close animation", () => {
    const baseMatch = nhDialogStyles.match(/dialog\.nh-dialog\s*\{([^}]*)\}/);
    expect(baseMatch?.[1]).toContain("flex-direction: column;");
  });

  it("renders optional headerActions inside .nh-dialog__header while preserving aria-labelledby on title", async () => {
    const el = document.createElement("nh-dialog") as NhDialog;
    el.heading = "Chi tiết Request req-1";
    el.headerActions = html`<button type="button" class="test-hdr-act">Copy</button>`;
    document.body.appendChild(el);
    await el.updateComplete;

    const dlg = el.querySelector("dialog")!;
    const hdr = el.querySelector(".nh-dialog__header")!;
    const title = hdr.querySelector(".nh-dialog__title")!;
    const actions = hdr.querySelector(".nh-dialog__header-actions")!;
    expect(hdr).not.toBeNull();
    expect(dlg.getAttribute("aria-labelledby")).toBe(title.id);
    expect(actions.querySelector(".test-hdr-act")?.textContent).toBe("Copy");
  });
});
