import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/common/form-field";
import type { NhFormField } from "../components/common/form-field";

describe("nh-form-field (§C)", () => {
  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
  });

  it("renders into Light DOM with label[for], aria-invalid='false', and hint in aria-describedby (error hidden)", async () => {
    const el = document.createElement("nh-form-field") as NhFormField;
    el.label = "Tên leg";
    el.hint = "Mã ngắn hiển thị trên canvas";
    el.value = "A-1";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const label = el.querySelector("label");
    const input = el.querySelector("input");
    const hint = el.querySelector(".nh-form-field__hint");
    const error = el.querySelector(".nh-form-field__error");

    expect(label).not.toBeNull();
    expect(input).not.toBeNull();
    expect(label?.getAttribute("for")).toBe(input?.id);
    expect(input?.getAttribute("aria-invalid")).toBe("false");
    expect(input?.getAttribute("aria-describedby")).toBe(hint?.id);
    expect(error?.hasAttribute("hidden")).toBe(true);
  });

  it("disables autocorrect/autocapitalize/spellcheck for URL or monospace fields", async () => {
    const el = document.createElement("nh-form-field") as NhFormField;
    el.label = "Base URL";
    el.type = "url";
    el.monospace = true;
    document.body.appendChild(el);
    await el.updateComplete;

    const input = el.querySelector("input");
    expect(input?.getAttribute("autocorrect")).toBe("off");
    expect(input?.getAttribute("autocapitalize")).toBe("none");
    expect(input?.getAttribute("spellcheck")).toBe("false");
    expect(input?.classList.contains("nh-form-field__control--mono")).toBe(true);
  });

  it("does not mark required field invalid on load; syncs aria-invalid, aria-describedby, and shared live region after interaction", async () => {
    vi.useFakeTimers();

    const el = document.createElement("nh-form-field") as NhFormField;
    el.label = "Tên template";
    el.required = true;
    el.error = "Tên template không được để trống";
    // Start valid, or test required empty with blur after interaction
    document.body.appendChild(el);
    await el.updateComplete;

    const input = el.querySelector("input") as HTMLInputElement;
    const errorEl = el.querySelector(".nh-form-field__error") as HTMLElement;

    // Wait: if error prop is set explicitly by parent, wait — let's test native required without preset error prop!
    el.error = "";
    await el.updateComplete;
    expect(input.getAttribute("aria-invalid")).toBe("false");
    expect(errorEl.hasAttribute("hidden")).toBe(true);

    // Simulate user typing then clearing + blur (or invalid event on submit)
    input.dispatchEvent(new Event("invalid", { bubbles: false }));
    await el.updateComplete;

    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input.getAttribute("aria-describedby")).toContain(errorEl.id);
    expect(errorEl.hasAttribute("hidden")).toBe(false);
    const errorIcon = errorEl.querySelector(".nh-form-field__error-icon");
    expect(errorIcon?.getAttribute("aria-hidden")).toBe("true");

    // Simulate blur to trigger live announcement
    input.dispatchEvent(new FocusEvent("blur"));
    await vi.advanceTimersByTimeAsync(500);

    const announcer = document.querySelector("[data-nh-form-announcer]");
    expect(announcer).not.toBeNull();
    expect(announcer?.getAttribute("aria-live")).toBe("polite");
    expect(announcer?.textContent).toContain("Tên template");

    // Now fix the input
    input.value = "Coding-Default";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;

    expect(input.getAttribute("aria-invalid")).toBe("false");
    expect(input.getAttribute("aria-describedby")).toBeNull();
    expect(errorEl.hasAttribute("hidden")).toBe(true);
  });

  it("renders textarea and dispatches bubbling nh-input and nh-change", async () => {
    const el = document.createElement("nh-form-field") as NhFormField;
    el.kind = "textarea";
    el.label = "Ghi chú";
    el.rows = 4;
    document.body.appendChild(el);
    await el.updateComplete;

    const ta = el.querySelector("textarea") as HTMLTextAreaElement;
    expect(ta).not.toBeNull();
    expect(ta.rows).toBe(4);

    let lastInput = "";
    let lastChange = "";
    document.body.addEventListener("nh-input", (e: Event) => {
      lastInput = (e as CustomEvent<{ value: string }>).detail.value;
    });
    document.body.addEventListener("nh-change", (e: Event) => {
      lastChange = (e as CustomEvent<{ value: string }>).detail.value;
    });

    ta.value = "Xin chào";
    ta.dispatchEvent(new Event("input", { bubbles: true }));
    ta.dispatchEvent(new Event("change", { bubbles: true }));

    expect(lastInput).toBe("Xin chào");
    expect(lastChange).toBe("Xin chào");
  });

  it("renders switch with <input type='checkbox' switch>, role='switch' fallback, and toggles checked", async () => {
    const el = document.createElement("nh-form-field") as NhFormField;
    el.kind = "switch";
    el.label = "Bật leg này";
    document.body.appendChild(el);
    await el.updateComplete;

    const input = el.querySelector("input") as HTMLInputElement;
    expect(input.type).toBe("checkbox");
    expect(input.hasAttribute("switch")).toBe(true);
    if (!("switch" in HTMLInputElement.prototype)) {
      expect(input.getAttribute("role")).toBe("switch");
    }

    let changedChecked = false;
    el.addEventListener("nh-change", (e: Event) => {
      changedChecked = (e as CustomEvent<{ checked: boolean }>).detail.checked;
    });

    input.click();
    await el.updateComplete;
    expect(el.checked).toBe(true);
    expect(changedChecked).toBe(true);
  });

  it("renders checkbox and optional requiredBadge pill", async () => {
    const el = document.createElement("nh-form-field") as NhFormField;
    el.kind = "checkbox";
    el.label = "Chấp nhận";
    el.required = true;
    el.requiredBadge = true;
    document.body.appendChild(el);
    await el.updateComplete;

    const input = el.querySelector("input") as HTMLInputElement;
    expect(input.type).toBe("checkbox");
    expect(input.hasAttribute("switch")).toBe(false);
    const badge = el.querySelector("nh-badge");
    expect(badge).not.toBeNull();
    expect(badge?.textContent?.trim()).toBe("bắt buộc");
  });
});
