import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/clients/assign-cell";
import type { NhAssignCell } from "../components/clients/assign-cell";
import type { NhSelect } from "../components/common/select";

describe("<nh-assign-cell> (§Z)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("forbids empty '— chưa nối' option for TEXT_TOOL/required and sets full accessible name", async () => {
    const el = document.createElement("nh-assign-cell") as NhAssignCell;
    el.clientId = "c1";
    el.clientName = "Cursor";
    el.requestType = "TEXT_TOOL";
    el.value = "tpl-std";
    el.options = [
      { value: "tpl-std", label: "Chuẩn" },
      { value: "tpl-fast", label: "Nhanh" },
    ];
    document.body.appendChild(el);
    await el.updateComplete;
    await el.querySelector<NhSelect>("nh-select")!.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const sel = el.querySelector<HTMLSelectElement>("select")!;
    expect(sel.getAttribute("aria-label")).toBe("TEXT_TOOL của Cursor");
    expect(sel.required).toBe(true);
    const optTexts = Array.from(sel.options).map((o) => o.textContent);
    expect(optTexts).not.toContain("— chưa nối");
  });

  it("allows empty '— chưa nối' option for optional VISION type and emits nh-assign-change", async () => {
    const el = document.createElement("nh-assign-cell") as NhAssignCell;
    el.clientId = "c1";
    el.clientName = "Cursor";
    el.requestType = "VISION";
    el.value = "";
    el.options = [{ value: "tpl-vis", label: "Vision Pro" }];
    document.body.appendChild(el);
    await el.updateComplete;
    await el.querySelector<NhSelect>("nh-select")!.updateComplete;

    const sel = el.querySelector<HTMLSelectElement>("select")!;
    expect(sel.getAttribute("aria-label")).toBe("VISION của Cursor");
    const optTexts = Array.from(sel.options).map((o) => o.textContent);
    expect(optTexts).toContain("— chưa nối");

    const onAssign = vi.fn();
    el.addEventListener("nh-assign-change", (e) => onAssign((e as CustomEvent).detail));
    sel.value = "tpl-vis";
    sel.dispatchEvent(new Event("change", { bubbles: true }));
    expect(onAssign).toHaveBeenCalledWith(expect.objectContaining({ clientId: "c1", requestType: "VISION", templateId: "tpl-vis" }));
  });
});
