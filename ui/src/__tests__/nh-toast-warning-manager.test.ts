import { afterEach, describe, expect, it } from "vitest";
import "../components/app/toast-warning-manager/nh-toast-warning-manager";
import type { NhToastWarningManager } from "../components/app/toast-warning-manager/nh-toast-warning-manager";
import { filterWarningToast, listWarningGroups } from "../lib/toast-warning-prefs";

const CONFIG_TOAST = {
  variant: "warning" as const,
  title: "Cảnh báo cấu hình (3)",
  description: [
    "Leg A6API-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
    "Leg AGENTTR-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
    "Leg FAN-3: một cảnh báo khác.",
  ].join(" · "),
};
const RETRY_GROUP = "stream_error có bước retry: có nguy cơ trả trùng nội dung.";

function fireChange(input: HTMLInputElement, checked: boolean): void {
  input.checked = checked;
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

describe("<nh-toast-warning-manager>", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    localStorage.clear();
    sessionStorage.clear();
  });

  it("mở dialog bằng nh-dialog, liệt kê nhóm và dòng cảnh báo đã gặp", async () => {
    filterWarningToast(CONFIG_TOAST, "huy");
    const mgr = document.createElement("nh-toast-warning-manager") as NhToastWarningManager;
    document.body.appendChild(mgr);
    await mgr.updateComplete;
    await mgr.openForUser("huy");
    await mgr.updateComplete;

    expect(mgr.shadowRoot).toBeNull();
    const dlg = mgr.querySelector("nh-dialog#nh-warning-dlg")!;
    await (dlg as HTMLElement & { updateComplete: Promise<boolean> }).updateComplete;
    expect(dlg.getAttribute("heading")).toBe("Quản lý cảnh báo");
    expect(dlg.querySelector("dialog")?.open).toBe(true);

    const groups = listWarningGroups("huy");
    expect(mgr.querySelectorAll("[data-warning-group]")).toHaveLength(2);
    const retry = groups.find((g) => g.label === RETRY_GROUP)!;
    const fieldset = mgr.querySelector(`[data-warning-group="${retry.key}"]`)!;
    expect(fieldset.querySelector(".nh-wmg__label")?.textContent).toContain(RETRY_GROUP);

    const expand = fieldset.querySelector(`[data-warning-expand="${retry.key}"]`) as HTMLButtonElement;
    const itemList = fieldset.querySelector<HTMLUListElement>(`#nh-wmg-items-${retry.key}`)!;
    expect(expand.getAttribute("aria-expanded")).toBe("false");
    expect(expand.getAttribute("aria-controls")).toBe(itemList.id);
    expect(itemList.hidden).toBe(true);

    expand.click();
    await mgr.updateComplete;
    expect(expand.getAttribute("aria-expanded")).toBe("true");
    expect(itemList.hidden).toBe(false);
    expect(fieldset.querySelectorAll("[data-warning-item-toggle]")).toHaveLength(2);
    expect(fieldset.textContent).toContain("Leg A6API-1:");
    expect(mgr.querySelector('[role="status"]')).not.toBeNull();
  });

  it("tắt cả nhóm thì chặn toast của nhóm, bật lại thì hiện đủ các dòng", async () => {
    filterWarningToast(CONFIG_TOAST, "huy");
    const groups = listWarningGroups("huy");
    const retry = groups.find((g) => g.label === RETRY_GROUP)!;
    const mgr = document.createElement("nh-toast-warning-manager") as NhToastWarningManager;
    document.body.appendChild(mgr);
    await mgr.openForUser("huy");

    const toggle = mgr.querySelector<HTMLInputElement>(`[data-warning-group-toggle="${retry.key}"]`)!;
    expect(toggle.checked).toBe(true);
    expect(toggle.getAttribute("role")).toBe("switch");

    fireChange(toggle, false);
    await mgr.updateComplete;
    const filtered = filterWarningToast(CONFIG_TOAST, "huy");
    expect(filtered?.title).toBe("Cảnh báo cấu hình (1)");
    expect(filtered?.description).not.toContain("stream_error");
    expect((mgr.querySelector<HTMLInputElement>(`[data-warning-group-toggle="${retry.key}"]`)!).checked).toBe(false);
    expect(mgr.querySelector('[role="status"]')?.textContent).toContain("Đã tắt");

    // Bật lại nhóm => mọi dòng con được bật đủ.
    fireChange(mgr.querySelector<HTMLInputElement>(`[data-warning-group-toggle="${retry.key}"]`)!, true);
    await mgr.updateComplete;
    expect(filterWarningToast(CONFIG_TOAST, "huy")?.title).toBe("Cảnh báo cấu hình (3)");
  });

  it("tắt từng dòng con, hiển thị công tắc nhóm chưa chọn một phần, rồi bật/tắt tất cả", async () => {
    filterWarningToast(CONFIG_TOAST, "huy");
    const retry = listWarningGroups("huy").find((g) => g.label === RETRY_GROUP)!;
    const mgr = document.createElement("nh-toast-warning-manager") as NhToastWarningManager;
    document.body.appendChild(mgr);
    await mgr.openForUser("huy");
    mgr.querySelector<HTMLButtonElement>(`[data-warning-expand="${retry.key}"]`)!.click();
    await mgr.updateComplete;

    const a6 = retry.items[0];
    fireChange(mgr.querySelector<HTMLInputElement>(`[data-warning-item-toggle="${a6.key}"]`)!, false);
    await mgr.updateComplete;
    let filtered = filterWarningToast(CONFIG_TOAST, "huy");
    expect(filtered?.title).toBe("Cảnh báo cấu hình (2)");
    expect(filtered?.description).not.toContain("Leg A6API-1:");

    const parent = mgr.querySelector<HTMLInputElement>(`[data-warning-group-toggle="${retry.key}"]`)!;
    expect(parent.checked).toBe(true);
    expect(parent.indeterminate).toBe(true);

    const disableAll = mgr.querySelector<HTMLElement>('[data-warning-action="disable-all"]')!;
    disableAll.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await mgr.updateComplete;
    expect(filterWarningToast(CONFIG_TOAST, "huy")).toBeNull();

    const enableAll = mgr.querySelector<HTMLElement>('[data-warning-action="enable-all"]')!;
    enableAll.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await mgr.updateComplete;
    expect(filterWarningToast(CONFIG_TOAST, "huy")?.title).toBe("Cảnh báo cấu hình (3)");
    expect(mgr.querySelector<HTMLInputElement>(`[data-warning-group-toggle="${retry.key}"]`)!.indeterminate).toBe(false);
  });

  it("hiển thị trạng thái rỗng và nút Đóng gọi close()", async () => {
    const mgr = document.createElement("nh-toast-warning-manager") as NhToastWarningManager;
    document.body.appendChild(mgr);
    await mgr.openForUser("huy");
    await mgr.updateComplete;
    expect(mgr.textContent).toContain("Chưa gặp cảnh báo nào");

    const close = mgr.querySelector('nh-button[label="Đóng"]')!;
    close.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    await mgr.updateComplete;
    const dlg = mgr.querySelector("nh-dialog#nh-warning-dlg") as HTMLElement & { updateComplete: Promise<boolean> };
    await dlg.updateComplete;
    expect(dlg.querySelector("dialog")?.open).toBe(false);
  });
});
