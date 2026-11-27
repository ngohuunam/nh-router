import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, property } from "lit/decorators.js";
import { repeat } from "lit/directives/repeat.js";

export type NhTableAlign = "left" | "right" | "center";
export type NhTableSortDirection = "asc" | "desc" | "none";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export interface NhTableColumn<T = any> {
  key: string;
  label: string;
  align?: NhTableAlign;
  emphasis?: boolean;
  numeric?: boolean;
  rowHeader?: boolean;
  width?: string;
  sortable?: boolean;
  render?: (row: T, index: number) => TemplateResult | string | number;
}

@customElement("nh-table")
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export class NhTable<T = any> extends LitElement {
  @property({ attribute: false }) columns: NhTableColumn<T>[] = [];
  @property({ attribute: false }) rows: T[] = [];
  @property({ type: String }) caption = "";
  @property({ type: Boolean, attribute: "show-caption" }) showCaption = false;
  @property({ type: Boolean }) compact = false;
  @property({ type: Boolean }) clickable = false;
  @property({ attribute: false }) rowKey: string | ((row: T, index: number) => string) = "id";
  @property({ attribute: false }) rowClass?: (row: T, index: number) => string;
  @property({ type: Boolean, attribute: "sticky-first-col" }) stickyFirstCol = false;
  @property({ type: String, attribute: "sort-key" }) sortKey = "";
  @property({ type: String, attribute: "sort-direction" }) sortDirection: NhTableSortDirection = "none";
  @property({ type: String, attribute: "empty-text" }) emptyText = "Chưa có dữ liệu.";

  protected createRenderRoot() {
    return this;
  }

  private getRowId(row: T, index: number): string {
    if (typeof this.rowKey === "function") return this.rowKey(row, index);
    const val = (row as Record<string, unknown>)[this.rowKey];
    return val !== undefined && val !== null ? String(val) : String(index);
  }

  private getAlignClass(col: NhTableColumn<T>): string {
    const align = col.align ?? (col.numeric ? "right" : "left");
    if (align === "right") return "nh-table__cell--right";
    if (align === "center") return "nh-table__cell--center";
    return "";
  }

  private getAriaSort(col: NhTableColumn<T>): "ascending" | "descending" | "none" | undefined {
    if (!col.sortable) return undefined;
    if (this.sortKey !== col.key || this.sortDirection === "none") return "none";
    return this.sortDirection === "asc" ? "ascending" : "descending";
  }

  private getSortSymbol(col: NhTableColumn<T>): string {
    if (this.sortKey !== col.key || this.sortDirection === "none") return "↕";
    return this.sortDirection === "asc" ? "↑" : "↓";
  }

  private handleSortClick(col: NhTableColumn<T>) {
    if (!col.sortable) return;
    const nextDirection: "asc" | "desc" =
      this.sortKey === col.key && this.sortDirection === "asc" ? "desc" : "asc";
    this.dispatchEvent(
      new CustomEvent("nh-sort-change", {
        bubbles: true,
        detail: { key: col.key, direction: nextDirection },
      }),
    );
  }

  private emitRowClick(row: T, index: number) {
    this.dispatchEvent(
      new CustomEvent("nh-row-click", {
        bubbles: true,
        detail: { row, index },
      }),
    );
  }

  private handleRowClick(event: MouseEvent, row: T, index: number) {
    if (!this.clickable) return;
    const target = event.target as HTMLElement | null;
    if (target?.closest("button, a, input, select, textarea, label, nh-form-field, nh-segmented, nh-button, nh-popover, nh-select, nh-assign-cell, nh-tag-chip, nh-masked-secret, nh-external-link, nh-collapsible")) {
      return;
    }
    this.emitRowClick(row, index);
  }

  private renderCellContent(col: NhTableColumn<T>, row: T, index: number, isFirstCol: boolean) {
    const raw = (row as Record<string, unknown>)[col.key];
    const content = col.render ? col.render(row, index) : raw ?? "";
    if (this.clickable && isFirstCol && !col.render) {
      return html`<button
        type="button"
        class="nh-table__row-btn"
        @click=${() => this.emitRowClick(row, index)}
      >${content}</button>`;
    }
    return content;
  }

  private renderHeaderCell(col: NhTableColumn<T>) {
    const alignClass = this.getAlignClass(col);
    const ariaSort = this.getAriaSort(col);
    const style = col.width ? `width: ${col.width}` : nothing;

    return html`<th
      scope="col"
      class="nh-table__th ${alignClass}"
      style=${style}
      aria-sort=${ariaSort ?? nothing}
    >
      ${col.sortable
        ? html`<button
            type="button"
            class="nh-table__sort-btn"
            @click=${() => this.handleSortClick(col)}
          >
            <span>${col.label}</span>
            <span class="nh-table__sort-icon" aria-hidden="true">${this.getSortSymbol(col)}</span>
          </button>`
        : col.label}
    </th>`;
  }

  private renderBodyCell(col: NhTableColumn<T>, row: T, rowIndex: number, colIndex: number) {
    const classes = [
      "nh-table__td",
      this.getAlignClass(col),
      col.numeric ? "nh-table__cell--numeric" : "",
      col.emphasis ? "nh-table__cell--emphasis" : "",
    ]
      .filter(Boolean)
      .join(" ");

    const inner = html`<span class="nh-table__cell-inner"
      >${this.renderCellContent(col, row, rowIndex, colIndex === 0)}</span
    >`;

    return col.rowHeader
      ? html`<th scope="row" class=${classes}>${inner}</th>`
      : html`<td class=${classes}>${inner}</td>`;
  }

  protected render() {
    const rootClass = [
      "nh-table",
      this.compact ? "nh-table--compact" : "",
      this.clickable ? "nh-table--clickable" : "",
      this.stickyFirstCol ? "nh-table--sticky-first" : "",
    ]
      .filter(Boolean)
      .join(" ");

    const regionLabel = this.caption || "Bảng dữ liệu";
    const colCount = Math.max(this.columns.length, 1);

    return html`
      <div class=${rootClass}>
        <div class="nh-table__scroll" role="region" aria-label=${regionLabel} tabindex="0">
          <table class="nh-table__el">
            ${this.caption
              ? html`<caption
                  class="nh-table__caption ${this.showCaption ? "" : "nh-table__caption--sr"}"
                >
                  ${this.caption}
                </caption>`
              : nothing}
            <thead>
              <tr>
                ${this.columns.map((col) => this.renderHeaderCell(col))}
              </tr>
            </thead>
            <tbody>
              ${this.rows.length === 0
                ? html`<tr>
                    <td class="nh-table__empty" colspan=${colCount}>${this.emptyText}</td>
                  </tr>`
                : repeat(
                    this.rows,
                    (row, idx) => this.getRowId(row, idx),
                    (row, idx) => html`<tr
                      class=${`nh-table__row${this.rowClass ? ` ${this.rowClass(row, idx)}` : ""}`}
                      @click=${(e: MouseEvent) => this.handleRowClick(e, row, idx)}
                    >
                      ${this.columns.map((col, colIdx) => this.renderBodyCell(col, row, idx, colIdx))}
                    </tr>`,
                  )}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-table": NhTable;
  }
}
