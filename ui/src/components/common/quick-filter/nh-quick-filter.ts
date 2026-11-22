import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { icons } from "../../../lib/icons";

export interface NhFilterChip {
  value: string;
  label: string;
  count?: number;
}

@customElement("nh-quick-filter")
export class NhQuickFilter extends LitElement {
  @property({ type: String }) query = "";
  @property({ type: String }) placeholder = "Tìm nhanh...";
  @property({ attribute: false }) chips: NhFilterChip[] = [];
  @property({ type: String, attribute: "active-chip" }) activeChip = "";
  @property({ type: Number, attribute: "shown-count" }) shownCount = 0;
  @property({ type: Number, attribute: "total-count" }) totalCount = 0;
  @property({ type: String }) unit = "mục";
  @property({ type: String, attribute: "aria-label" }) ariaLabel = "Lọc nhanh";

  protected createRenderRoot() {
    return this;
  }

  private get _defaultChip(): string {
    return this.chips[0]?.value ?? "";
  }

  private get _effectiveChip(): string {
    return this.activeChip || this._defaultChip;
  }

  private get _isFiltered(): boolean {
    return Boolean(this.query.trim()) || (this.chips.length > 0 && this._effectiveChip !== this._defaultChip);
  }

  private _emitChange(nextQuery: string, nextChip: string): void {
    this.query = nextQuery;
    this.activeChip = nextChip;
    this.dispatchEvent(
      new CustomEvent("nh-filter-change", {
        bubbles: true,
        detail: { query: nextQuery, chip: nextChip },
      }),
    );
  }

  private _reset = (): void => {
    const def = this._defaultChip;
    this.query = "";
    this.activeChip = def;
    this.dispatchEvent(new CustomEvent("nh-filter-reset", { bubbles: true }));
    this.dispatchEvent(
      new CustomEvent("nh-filter-change", {
        bubbles: true,
        detail: { query: "", chip: def },
      }),
    );
  };

  render() {
    const active = this._effectiveChip;
    const filtered = this._isFiltered;

    return html`<search class="nh-quick-filter" aria-label=${this.ariaLabel}>
      <div class="nh-quick-filter__search">
        <span class="nh-quick-filter__icon" aria-hidden="true">${icons.search(15)}</span>
        <input
          type="search"
          class="nh-quick-filter__input"
          placeholder=${this.placeholder}
          aria-label=${this.placeholder}
          .value=${this.query}
          autocorrect="off"
          autocapitalize="none"
          spellcheck="false"
          @input=${(e: Event) => this._emitChange((e.target as HTMLInputElement).value, active)}
        />
      </div>
      ${this.chips.length > 0
        ? html`<div class="nh-quick-filter__chips" role="group" aria-label="Bộ lọc trạng thái">
            ${this.chips.map((c) => {
              const pressed = active === c.value;
              return html`<button
                type="button"
                class="nh-quick-filter__chip"
                aria-pressed=${pressed ? "true" : "false"}
                @click=${() => this._emitChange(this.query, c.value)}
              >
                ${pressed ? html`<span aria-hidden="true">✓</span>` : nothing}
                <span>${c.label}${c.count !== undefined ? ` (${c.count})` : ""}</span>
              </button>`;
            })}
          </div>`
        : nothing}
      ${filtered
        ? html`<div class="nh-quick-filter__meta">
            <span>Đang hiện ${this.shownCount}/${this.totalCount} ${this.unit}</span>
            <button type="button" class="nh-quick-filter__reset" @click=${this._reset}>
              <span aria-hidden="true">✕</span>
              <span>Xóa lọc</span>
            </button>
          </div>`
        : nothing}
    </search>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-quick-filter": NhQuickFilter;
  }
}
