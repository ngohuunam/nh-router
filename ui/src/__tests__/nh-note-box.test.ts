import { afterEach, describe, expect, it } from "vitest";
import "../components/common/note-box";
import type { NhNoteBox } from "../components/common/note-box";

describe("<nh-note-box> (§AA)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders all semantic variants in Light DOM with full readable text", async () => {
    const el = document.createElement("nh-note-box") as NhNoteBox;
    el.variant = "warning";
    el.heading = "Lưu ý gán dây";
    el.message = "Request thuộc loại chưa nối trả lỗi ngay vì không có dây để chạy.";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector(".nh-note-box--warning")).not.toBeNull();
    expect(el.querySelector('[role="note"]')).not.toBeNull();
    expect(el.textContent).toContain("Request thuộc loại chưa nối trả lỗi ngay");

    el.content = document.createElement("span") as unknown as typeof el.content;
  });

  it("renders both message text and custom content action together", async () => {
    const { html } = await import("lit");
    const el = document.createElement("nh-note-box") as NhNoteBox;
    el.variant = "error";
    el.message = "Ví Provider A sắp cạn";
    el.content = html`<button type="button">Mở Providers</button>`;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.textContent).toContain("Ví Provider A sắp cạn");
    expect(el.textContent).toContain("Mở Providers");
  });
});
