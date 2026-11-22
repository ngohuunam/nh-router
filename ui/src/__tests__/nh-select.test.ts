import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/common/select";
import type { NhSelect } from "../components/common/select";

describe("<nh-select> (§AC)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders native <select> in Light DOM and omits empty option when emptyLabel is blank", async () => {
    const el = document.createElement("nh-select") as NhSelect;
    el.label = "Template TEXT_TOOL";
    el.required = true;
    el.requiredBadge = true;
    el.options = [
      { value: "tpl-chuan", label: "Chuẩn" },
      { value: "tpl-save", label: "Tiết kiệm" },
    ];
    el.value = "tpl-chuan";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const sel = el.querySelector("select")!;
    expect(sel.getAttribute("aria-invalid")).toBe("false");
    expect(Array.from(sel.options).map((o) => o.value)).toEqual(["tpl-chuan", "tpl-save"]);
    expect(el.textContent).toContain("bắt buộc");
  });

  it("links error id dynamically on invalid/error and emits nh-change", async () => {
    const el = document.createElement("nh-select") as NhSelect;
    el.label = "Giao thức";
    el.placeholder = "Chọn giao thức...";
    el.required = true;
    el.options = [{ value: "openai", label: "OpenAI" }];
    document.body.appendChild(el);
    await el.updateComplete;

    const onChange = vi.fn();
    el.addEventListener("nh-change", (e) => onChange((e as CustomEvent).detail));

    const sel = el.querySelector("select")!;
    expect(sel.getAttribute("aria-describedby")).toBeNull();

    sel.dispatchEvent(new Event("invalid"));
    await el.updateComplete;
    expect(sel.getAttribute("aria-invalid")).toBe("true");
    expect(sel.getAttribute("aria-describedby")).toContain("-error");

    sel.value = "openai";
    sel.dispatchEvent(new Event("change", { bubbles: true }));
    await el.updateComplete;
    expect(sel.getAttribute("aria-invalid")).toBe("false");
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ value: "openai" }));
  });
});
