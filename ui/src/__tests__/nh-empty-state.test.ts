import { afterEach, describe, expect, it } from "vitest";
import { html } from "lit";
import "../components/common/empty-state";
import "../components/common/table";
import type { NhEmptyState } from "../components/common/empty-state";
import type { NhTableColumn } from "../components/common/table";

describe("nh-empty-state (§G)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders into Light DOM (no shadowRoot) with role='status', heading and description", async () => {
    const el = document.createElement("nh-empty-state") as NhEmptyState;
    el.heading = "Chưa có template nào";
    el.description = "Tạo template đầu tiên để bắt đầu định tuyến request cho client.";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const root = el.querySelector(".nh-empty-state");
    expect(root).not.toBeNull();
    expect(root?.getAttribute("role")).toBe("status");
    expect(el.querySelector(".nh-empty-state__heading")?.textContent?.trim()).toBe(
      "Chưa có template nào"
    );
    expect(el.querySelector(".nh-empty-state__description")?.textContent?.trim()).toBe(
      "Tạo template đầu tiên để bắt đầu định tuyến request cho client."
    );
  });

  it("omits description block when prop is empty", async () => {
    const el = document.createElement("nh-empty-state") as NhEmptyState;
    el.heading = "Chưa có log nào";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector(".nh-empty-state__heading")).not.toBeNull();
    expect(el.querySelector(".nh-empty-state__description")).toBeNull();
  });

  it("renders icon with aria-hidden='true' and omits it when icon prop is null", async () => {
    const el = document.createElement("nh-empty-state") as NhEmptyState;
    el.heading = "Chưa có gì";
    document.body.appendChild(el);
    await el.updateComplete;
    expect(el.querySelector(".nh-empty-state__icon")).toBeNull();

    el.icon = html`<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" /><path d="M12 8v8M8 12h8" /></svg>`;
    await el.updateComplete;

    const icon = el.querySelector(".nh-empty-state__icon");
    expect(icon).not.toBeNull();
    expect(icon?.getAttribute("aria-hidden")).toBe("true");
    expect(icon?.querySelector("svg")).not.toBeNull();
  });

  it("renders nh-button primary sm only when actionLabel is set and dispatches nh-empty-state-action (bubbles)", async () => {
    const el = document.createElement("nh-empty-state") as NhEmptyState;
    el.heading = "Chưa có log nào trong khoảng này";
    el.description = "Thử nới khoảng thời gian hoặc xóa bộ lọc để xem thêm.";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector("nh-button")).toBeNull();

    let actionEvents = 0;
    document.body.addEventListener("nh-empty-state-action", () => {
      actionEvents += 1;
    });

    el.actionLabel = "Xóa bộ lọc";
    await el.updateComplete;

    const btn = el.querySelector("nh-button");
    expect(btn).not.toBeNull();
    expect(btn?.getAttribute("variant")).toBe("primary");
    expect(btn?.getAttribute("size")).toBe("sm");

    btn?.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    expect(actionEvents).toBe(1);
  });

  it("keeps action button clickable without shadow DOM when placed inside a clickable nh-table cell", async () => {
    const table = document.createElement("nh-table");
    table.clickable = true;
    table.caption = "Bảng ô empty-state";
    table.columns = [
      { key: "name", label: "Tên", rowHeader: true, emphasis: true },
      {
        key: "sub",
        label: "Gán mẫu",
        render: () => html`
          <nh-empty-state
            id="es-in-table"
            heading="Chưa có gán mẫu"
            action-label="Gán mẫu"
          ></nh-empty-state>
        `,
      },
    ] as NhTableColumn<{ name: string; sub: string }>[];
    table.rows = [{ name: "Leg A", sub: "" }];
    document.body.appendChild(table);
    await table.updateComplete;

    const es = table.querySelector("nh-empty-state") as NhEmptyState;
    await es.updateComplete;
    expect(es.shadowRoot).toBeNull();
    expect(es.querySelector("nh-button")).not.toBeNull();

    let rowClicks = 0;
    table.addEventListener("nh-row-click", () => {
      rowClicks += 1;
    });
    let actions = 0;
    es.addEventListener("nh-empty-state-action", () => {
      actions += 1;
    });

    const btn = es.querySelector("nh-button")!;
    btn.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    expect(actions).toBe(1);
  });
});
