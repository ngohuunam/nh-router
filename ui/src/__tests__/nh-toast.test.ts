import { describe, it, expect, vi, afterEach, beforeEach } from "vitest";
import "../components/common/toast";
import type { NhToast } from "../components/common/toast";

describe("<nh-toast> (§F)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
    delete (document as unknown as { ariaNotify?: unknown }).ariaNotify;
  });

  it("render Light DOM với popover='manual', role='region' và live region fallback", async () => {
    const el = document.createElement("nh-toast") as NhToast;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const stack = el.querySelector(".nh-toast__stack");
    expect(stack).not.toBeNull();
    expect(stack?.getAttribute("popover")).toBe("manual");
    expect(stack?.getAttribute("role")).toBe("region");
    expect(stack?.getAttribute("aria-label")).toBe("Thông báo");

    const live = el.querySelector(".nh-toast__live");
    expect(live?.getAttribute("aria-live")).toBe("polite");
  });

  it("tự tắt toast success sau 8000ms nhưng tạm dừng khi focus nằm trong toast", async () => {
    const el = document.createElement("nh-toast") as NhToast;
    document.body.appendChild(el);
    await el.updateComplete;

    const id = el.push({ variant: "success", title: "Đã lưu bản nháp", description: "Template Chuẩn." });
    await el.updateComplete;

    expect(el.querySelectorAll(".nh-toast")).toHaveLength(1);
    const toastCard = el.querySelector(`.nh-toast[data-toast-id="${id}"]`) as HTMLElement;
    const closeBtn = toastCard.querySelector(".nh-toast__close") as HTMLButtonElement;
    expect(closeBtn.getAttribute("aria-label")).toBe("Đóng thông báo");

    // Chạy 5000ms rồi focus vào nút đóng -> phải tạm dừng
    vi.advanceTimersByTime(5000);
    closeBtn.focus();
    toastCard.dispatchEvent(new FocusEvent("focusin", { bubbles: true }));

    vi.advanceTimersByTime(10000);
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-toast")).toHaveLength(1);

    // Rời focus -> đếm tiếp phần 3000ms còn lại
    toastCard.dispatchEvent(new FocusEvent("focusout", { bubbles: true, relatedTarget: document.body }));
    vi.advanceTimersByTime(2900);
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-toast")).toHaveLength(1);

    vi.advanceTimersByTime(200);
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-toast")).toHaveLength(0);
  });

  it("toast error KHÔNG BAO GIỜ tự tắt, chỉ mất khi bấm ✕ hoặc Tắt hết", async () => {
    const el = document.createElement("nh-toast") as NhToast;
    document.body.appendChild(el);
    await el.updateComplete;

    el.push({ variant: "error", title: "Không gửi được request", description: "Provider FAN trả 502." });
    await el.updateComplete;

    vi.advanceTimersByTime(60000);
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-toast")).toHaveLength(1);

    const closeBtn = el.querySelector(".nh-toast__close") as HTMLButtonElement;
    closeBtn.click();
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-toast")).toHaveLength(0);
  });

  it("không giới hạn trần toast mặc định, hiện nút Tắt hết khi >= 2 toast, và hỗ trợ maxVisible > 0", async () => {
    const el = document.createElement("nh-toast") as NhToast;
    document.body.appendChild(el);
    await el.updateComplete;

    el.push({ variant: "info", title: "Thông báo 1" });
    await el.updateComplete;
    expect(el.querySelector(".nh-toast__clear-all")).toBeNull();

    el.push({ variant: "warning", title: "Thông báo 2" });
    el.push({ variant: "error", title: "Lỗi 3" });
    el.push({ variant: "success", title: "Thông báo 4" });
    await el.updateComplete;

    expect(el.querySelectorAll(".nh-toast")).toHaveLength(4);
    const clearBtn = el.querySelector(".nh-toast__clear-all") as HTMLButtonElement;
    expect(clearBtn).not.toBeNull();

    const clearSpy = vi.fn();
    el.addEventListener("nh-toast-clear", clearSpy);
    clearBtn.click();
    await el.updateComplete;

    expect(el.querySelectorAll(".nh-toast")).toHaveLength(0);
    expect(clearSpy).toHaveBeenCalledTimes(1);

    // Khi cấu hình maxVisible > 0 thì vẫn giới hạn đúng ngưỡng
    el.maxVisible = 2;
    el.push({ variant: "info", title: "A" });
    el.push({ variant: "info", title: "B" });
    el.push({ variant: "info", title: "C" });
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-toast")).toHaveLength(2);
  });

  it("gọi ariaNotify() đúng nội dung, hoãn toast khi có modal <dialog> mở và trả focus khi đóng", async () => {
    const ariaNotify = vi.fn();
    (document as unknown as { ariaNotify: (msg: string) => void }).ariaNotify = ariaNotify;

    const trigger = document.createElement("button");
    trigger.textContent = "Lưu";
    document.body.appendChild(trigger);
    trigger.focus();

    const dialog = document.createElement("dialog");
    dialog.setAttribute("open", "");
    document.body.appendChild(dialog);

    const el = document.createElement("nh-toast") as NhToast;
    document.body.appendChild(el);
    await el.updateComplete;

    // Khi dialog đang mở -> không bắn ngay mà vào hàng đợi
    el.push({
      variant: "info",
      title: "Đã lưu",
      description: "Xong.",
      actionLabel: "Hoàn tác",
      triggerEl: trigger,
    });
    await el.updateComplete;
    expect(el.querySelectorAll(".nh-toast")).toHaveLength(0);
    expect(ariaNotify).not.toHaveBeenCalled();

    // Đóng dialog -> tự động xả hàng đợi
    dialog.removeAttribute("open");
    dialog.dispatchEvent(new Event("close"));
    await el.updateComplete;

    expect(el.querySelectorAll(".nh-toast")).toHaveLength(1);
    expect(ariaNotify).toHaveBeenCalledWith("Đã lưu. Xong.. Có hành động");

    // Kiểm tra sự kiện action & trả focus khi bấm đóng
    const actionSpy = vi.fn();
    el.addEventListener("nh-toast-action", actionSpy);
    (el.querySelector(".nh-toast__action") as HTMLButtonElement).click();
    expect(actionSpy).toHaveBeenCalledTimes(1);

    const closeBtn = el.querySelector(".nh-toast__close") as HTMLButtonElement;
    closeBtn.focus();
    closeBtn.click();
    await el.updateComplete;
    expect(document.activeElement).toBe(trigger);
  });
});
