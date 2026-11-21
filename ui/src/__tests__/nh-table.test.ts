import { afterEach, describe, expect, it } from "vitest";
import { html } from "lit";
import "../components/common/table";
import type { NhTable, NhTableColumn } from "../components/common/table";

interface RowData {
  id: string;
  name: string;
  client: string;
  turns: number;
  cost: string;
}

const COLUMNS: NhTableColumn<RowData>[] = [
  { key: "name", label: "Template", emphasis: true, rowHeader: true, sortable: true },
  { key: "client", label: "Client" },
  { key: "turns", label: "Lượt", numeric: true, sortable: true },
  {
    key: "cost",
    label: "Chi phí",
    align: "right",
    render: (row) => html`<span class="cost-cell">${row.cost}</span>`,
  },
];

const ROWS: RowData[] = [
  { id: "t1", name: "Chuẩn", client: "Claude Code", turns: 12480, cost: "312.400đ" },
  { id: "t2", name: "Tiết kiệm", client: "Cursor", turns: 8214, cost: "198.750đ" },
];

describe("nh-table (§E)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders semantic table into Light DOM with caption, scope=col and scope=row", async () => {
    const el = document.createElement("nh-table") as NhTable<RowData>;
    el.caption = "Thống kê template";
    el.columns = COLUMNS;
    el.rows = ROWS;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const region = el.querySelector('[role="region"]');
    expect(region?.getAttribute("aria-label")).toBe("Thống kê template");

    const table = el.querySelector("table.nh-table__el");
    expect(table).not.toBeNull();
    const caption = table?.querySelector("caption");
    expect(caption?.textContent?.trim()).toBe("Thống kê template");
    expect(caption?.classList.contains("nh-table__caption--sr")).toBe(true);

    const colHeaders = Array.from(table?.querySelectorAll("thead th") ?? []);
    expect(colHeaders).toHaveLength(4);
    expect(colHeaders.every((th) => th.getAttribute("scope") === "col")).toBe(true);

    const rowHeaders = Array.from(table?.querySelectorAll("tbody th") ?? []);
    expect(rowHeaders).toHaveLength(2);
    expect(rowHeaders[0]?.getAttribute("scope")).toBe("row");
    expect(rowHeaders[0]?.textContent?.trim()).toBe("Chuẩn");
  });

  it("applies compact, numeric right-alignment, custom render and emptyText", async () => {
    const el = document.createElement("nh-table") as NhTable<RowData>;
    el.compact = true;
    el.columns = COLUMNS;
    el.rows = ROWS;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector(".nh-table--compact")).not.toBeNull();
    const numericTh = el.querySelectorAll("thead th")[2];
    expect(numericTh?.classList.contains("nh-table__cell--right")).toBe(true);

    const firstRowCells = el.querySelectorAll("tbody tr")[0]?.querySelectorAll("th, td");
    expect(firstRowCells?.[0]?.classList.contains("nh-table__cell--emphasis")).toBe(true);
    expect(firstRowCells?.[2]?.classList.contains("nh-table__cell--numeric")).toBe(true);
    expect(firstRowCells?.[3]?.querySelector(".cost-cell")?.textContent).toBe("312.400đ");

    el.rows = [];
    el.emptyText = "Không có template nào.";
    await el.updateComplete;
    const emptyCell = el.querySelector("tbody td.nh-table__empty");
    expect(emptyCell?.getAttribute("colspan")).toBe("4");
    expect(emptyCell?.textContent?.trim()).toBe("Không có template nào.");
  });

  it("dispatches nh-row-click when clickable and ignores clicks on nested interactive elements", async () => {
    const el = document.createElement("nh-table") as NhTable<RowData>;
    el.clickable = true;
    el.columns = [
      { key: "name", label: "Template", emphasis: true },
      {
        key: "action",
        label: "Thao tác",
        render: () => html`<label class="nested-label"><input type="checkbox" /> Bật</label><button type="button" class="nested-btn">Sửa</button>`,
      },
    ];
    el.rows = ROWS;
    document.body.appendChild(el);
    await el.updateComplete;

    const clicks: CustomEvent[] = [];
    el.addEventListener("nh-row-click", (e) => clicks.push(e as CustomEvent));

    const nestedBtn = el.querySelector(".nested-btn") as HTMLButtonElement;
    nestedBtn.click();
    const nestedLabel = el.querySelector(".nested-label") as HTMLLabelElement;
    nestedLabel.click();
    expect(clicks).toHaveLength(0);

    const rowTrigger = el.querySelector("tbody tr .nh-table__row-btn") as HTMLButtonElement;
    expect(rowTrigger).not.toBeNull();
    rowTrigger.click();
    expect(clicks).toHaveLength(1);
    expect(clicks[0]?.bubbles).toBe(true);
    expect(clicks[0]?.detail).toEqual({ row: ROWS[0], index: 0 });

    const secondRow = el.querySelectorAll("tbody tr")[1] as HTMLTableRowElement;
    secondRow.click();
    expect(clicks).toHaveLength(2);
    expect(clicks[1]?.detail).toEqual({ row: ROWS[1], index: 1 });
  });

  it("updates aria-sort and dispatches nh-sort-change on sortable columns", async () => {
    const el = document.createElement("nh-table") as NhTable<RowData>;
    el.columns = COLUMNS;
    el.rows = ROWS;
    el.sortKey = "turns";
    el.sortDirection = "desc";
    document.body.appendChild(el);
    await el.updateComplete;

    const thTurns = el.querySelectorAll("thead th")[2];
    expect(thTurns?.getAttribute("aria-sort")).toBe("descending");

    const sorts: CustomEvent[] = [];
    el.addEventListener("nh-sort-change", (e) => sorts.push(e as CustomEvent));

    const sortBtnTurns = thTurns?.querySelector(".nh-table__sort-btn") as HTMLButtonElement;
    sortBtnTurns.click();
    expect(sorts).toHaveLength(1);
    expect(sorts[0]?.bubbles).toBe(true);
    expect(sorts[0]?.detail).toEqual({ key: "turns", direction: "asc" });

    const sortBtnName = el.querySelectorAll("thead th")[0]?.querySelector(".nh-table__sort-btn") as HTMLButtonElement;
    sortBtnName.click();
    expect(sorts).toHaveLength(2);
    expect(sorts[1]?.detail).toEqual({ key: "name", direction: "asc" });
  });
});
