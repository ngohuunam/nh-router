import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { formatNumber } from "../../../lib/format-vi";
import { icons } from "../../../lib/icons";
import "../../common/select";

export function computePaginationWindow(current: number, totalPages: number): Array<number | "..."> {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, i) => i + 1);
  }
  if (current <= 4) {
    return [1, 2, 3, 4, 5, "...", totalPages];
  }
  if (current >= totalPages - 3) {
    return [1, "...", totalPages - 4, totalPages - 3, totalPages - 2, totalPages - 1, totalPages];
  }
  return [1, "...", current - 1, current, current + 1, "...", totalPages];
}

@customElement("nh-pagination")
export class NhPagination extends LitElement {
  @property({ type: Number }) page = 1;
  @property({ type: Number, attribute: "page-size" }) pageSize = 50;
  @property({ type: Number }) total = 0;
  @property({ attribute: false }) pageSizeOptions: number[] = [25, 50, 100];
  @property({ type: Number, attribute: "new-rows-count" }) newRowsCount = 0;

  protected createRenderRoot() {
    return this;
  }

  private get _totalPages(): number {
    return Math.max(1, Math.ceil(this.total / Math.max(1, this.pageSize)));
  }

  private _goTo(nextPage: number): void {
    const clamped = Math.max(1, Math.min(this._totalPages, Math.round(nextPage)));
    if (clamped === this.page) return;
    this.page = clamped;
    this.dispatchEvent(
      new CustomEvent("nh-page-change", { bubbles: true, detail: { page: clamped, pageSize: this.pageSize } }),
    );
  }

  private _changePageSize(sizeStr: string): void {
    const nextSize = Number(sizeStr);
    if (!Number.isFinite(nextSize) || nextSize <= 0) return;
    this.pageSize = nextSize;
    this.page = 1;
    this.dispatchEvent(
      new CustomEvent("nh-page-size-change", { bubbles: true, detail: { page: 1, pageSize: nextSize } }),
    );
  }

  private _jumpFirstWithNew(): void {
    this.page = 1;
    this.dispatchEvent(new CustomEvent("nh-page-jump-new", { bubbles: true }));
    this.dispatchEvent(new CustomEvent("nh-page-change", { bubbles: true, detail: { page: 1, pageSize: this.pageSize } }));
  }

  render() {
    const totalPages = this._totalPages;
    const current = Math.max(1, Math.min(totalPages, this.page));
    const windowPages = computePaginationWindow(current, totalPages);

    return html`<div class="nh-pagination">
      <div class="nh-pagination__left">
        <span class="nh-pagination__total">Tổng ${formatNumber(this.total)} dòng</span>
        <nh-select
          size="sm"
          aria-label="Số dòng mỗi trang"
          .value=${String(this.pageSize)}
          .options=${this.pageSizeOptions.map((n) => ({ value: String(n), label: `${n} dòng/trang` }))}
          @nh-change=${(e: CustomEvent<{ value: string }>) => this._changePageSize(e.detail.value)}
        ></nh-select>
        ${this.newRowsCount > 0
          ? html`<button type="button" class="nh-pagination__new-pill" @click=${() => this._jumpFirstWithNew()}>
              Có ${formatNumber(this.newRowsCount)} dòng mới — về trang 1
            </button>`
          : nothing}
      </div>
      <div class="nh-pagination__right">
        <nav class="nh-pagination__nav" aria-label="Phân trang">
          <button
            type="button"
            class="nh-pagination__btn"
            aria-label="Trang trước"
            ?disabled=${current <= 1}
            @click=${() => this._goTo(current - 1)}
          >
            ${icons.arrowLeft(13)}
          </button>
          ${windowPages.map((p) =>
            p === "..."
              ? html`<span class="nh-pagination__ellipsis" aria-hidden="true">…</span>`
              : html`<button
                  type="button"
                  class="nh-pagination__btn"
                  aria-current=${ifDefined(p === current ? "page" : undefined)}
                  @click=${() => this._goTo(p)}
                >
                  ${p}
                </button>`,
          )}
          <button
            type="button"
            class="nh-pagination__btn"
            aria-label="Trang sau"
            ?disabled=${current >= totalPages}
            @click=${() => this._goTo(current + 1)}
          >
            ${icons.arrowRight(13)}
          </button>
        </nav>
        <label class="nh-pagination__jump">
          <span>Đến trang</span>
          <input
            type="number"
            class="nh-pagination__jump-input"
            min="1"
            max=${totalPages}
            .value=${String(current)}
            aria-label="Nhảy tới số trang"
            @change=${(e: Event) => {
              const input = e.target as HTMLInputElement;
              const val = Number(input.value);
              if (Number.isFinite(val) && val >= 1) this._goTo(val);
              input.value = String(Math.max(1, Math.min(totalPages, this.page)));
            }}
          />
        </label>
      </div>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-pagination": NhPagination;
  }
}
