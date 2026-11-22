import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/app/command-palette";
import type { NhCommandPalette } from "../components/app/command-palette";
import type { NhButton } from "../components/common/button";

describe("<nh-command-palette> (§AB)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.innerHTML = "";
  });

  it("renders native <nh-dialog>, <search>, filters local actions, and handles AI draft proposal card", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        kind: "draft_proposal",
        message: "Thêm leg A-1 vào template Chuẩn",
        draft_id: "dr-1",
        base_version: 2,
        validation: { ok: true, errors: [], warnings: [] },
        diff: { summary: ["1. Thêm leg A-1 vào nhóm TEXT_TOOL của template Chuẩn"] },
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-command-palette") as NhCommandPalette;
    el.open = true;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector("nh-dialog dialog")?.hasAttribute("open")).toBe(true);
    expect(el.querySelector("search.nh-cp__search")).not.toBeNull();

    const input = el.querySelector<HTMLInputElement>("search input")!;
    input.value = "logs";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;
    expect(el.textContent).toContain("Mở Nhật ký (Logs)");

    input.value = "Thêm leg A-1 vào Chuẩn";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", isComposing: false, bubbles: true }));
    await vi.waitFor(() => {
      expect(el.querySelector(".nh-cp__steps")?.textContent).toContain("Thêm leg A-1");
    });

    const buttons = Array.from(el.querySelectorAll<NhButton>("nh-button"));
    await Promise.all(buttons.map((b) => b.updateComplete));
    expect(buttons.some((b) => b.label === "Xác nhận áp dụng nháp")).toBe(true);
  });

  it("handles real backend validation.valid, diff.summary_lines, and simulate step results", async () => {
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/assistant/ask")) {
        return {
          ok: true,
          json: async () => ({
            kind: "draft_proposal",
            message: "Đề xuất cập nhật Chuẩn",
            draft_id: "dr-2",
            base_version: 2,
            validation: { valid: true, errors: [], warnings: [] },
            diff: { summary_lines: ["Thêm leg A-1 vào template Chuẩn (vị trí 0)"], affected_templates: ["tpl-chuan"], affected_clients: [] },
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          draft_id: "dr-2",
          template_id: "tpl-chuan",
          final_status: 200,
          outcome_category: "success",
          path_summary: "A-1 ✓",
          path_full: "A-1 ✓",
          steps: [{ leg_id: "A-1", result: "200" }],
        }),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    const el = document.createElement("nh-command-palette") as NhCommandPalette;
    el.open = true;
    document.body.appendChild(el);
    await el.updateComplete;

    const input = el.querySelector<HTMLInputElement>("search input")!;
    input.value = "Thêm leg A-1";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await el.updateComplete;
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", isComposing: false, bubbles: true }));
    await vi.waitFor(() => {
      expect(el.querySelector(".nh-cp__steps")?.textContent).toContain("Thêm leg A-1");
    });

    expect(el.querySelector('nh-note-box[variant="error"]')).toBeNull();
    const simBtn = Array.from(el.querySelectorAll<NhButton>("nh-button")).find((b) => b.label === "Mô phỏng thử");
    expect(simBtn).toBeTruthy();
    const applyBtn = Array.from(el.querySelectorAll<NhButton>("nh-button")).find((b) => b.label === "Xác nhận áp dụng nháp");
    expect(applyBtn?.disabled).toBe(false);

    simBtn!.querySelector("button")!.click();
    await vi.waitFor(() => {
      expect(el.textContent).toContain("Định tuyến tới leg A-1");
    });
  });
});
