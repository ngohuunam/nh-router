import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, property } from "lit/decorators.js";
import "../button";

/**
 * [ATOM] §G — Trạng thái rỗng (Empty state).
 * Icon (tùy chọn) + tiêu đề + mô tả + nút hành động Primary bản nhỏ.
 * Hình thức: COMPONENTS.md §G · Hợp đồng: components/common/empty-state/spec.md
 */
@customElement("nh-empty-state")
export class NhEmptyState extends LitElement {
  /** Tiêu đề "chưa có gì" (0.8125rem/600). */
  @property({ type: String }) heading = "";

  /** Mô tả "cách tạo/khắc phục" (0.6875rem, --muted); rỗng → không render. */
  @property({ type: String }) description = "";

  /** Icon Lucide hiển thị 32px, màu --faint, aria-hidden="true". */
  @property({ attribute: false }) icon: TemplateResult | null = null;

  /** Nhãn nút hành động (nh-button primary sm); rỗng → không render nút. */
  @property({ type: String, attribute: "action-label" }) actionLabel = "";

  protected createRenderRoot() {
    return this;
  }

  private _handleAction() {
    this.dispatchEvent(new CustomEvent("nh-empty-state-action", { bubbles: true }));
  }

  render() {
    return html`
      <div class="nh-empty-state" role="status">
        ${this.icon
          ? html`<span class="nh-empty-state__icon" aria-hidden="true">${this.icon}</span>`
          : nothing}
        <p class="nh-empty-state__heading">${this.heading}</p>
        ${this.description
          ? html`<p class="nh-empty-state__description">${this.description}</p>`
          : nothing}
        ${this.actionLabel
          ? html`<nh-button
              variant="primary"
              size="sm"
              label=${this.actionLabel}
              @nh-click=${this._handleAction}
            ></nh-button>`
          : nothing}
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-empty-state": NhEmptyState;
  }
}
