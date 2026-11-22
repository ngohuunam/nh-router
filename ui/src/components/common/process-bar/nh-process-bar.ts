import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, property } from "lit/decorators.js";
import { icons } from "../../../lib/icons";

export type NhProcessBarVariant = "draft" | "simulation" | "warning" | "error";

@customElement("nh-process-bar")
export class NhProcessBar extends LitElement {
  @property({ type: String }) variant: NhProcessBarVariant = "draft";
  @property({ type: String }) label = "";
  @property({ type: String }) summary = "";
  @property({ type: String }) timestamp = "";
  @property({ attribute: false }) actions: TemplateResult | null = null;
  @property({ type: String, attribute: "aria-label" }) ariaLabel = "Thanh trạng thái quy trình";

  protected createRenderRoot() {
    return this;
  }

  private _renderIcon() {
    if (this.variant === "simulation") return icons.check(16);
    if (this.variant === "warning" || this.variant === "error") return icons.alertTriangle(16);
    return icons.info(16);
  }

  render() {
    return html`<div class="nh-process-bar nh-process-bar--${this.variant}" role="region" aria-label=${this.ariaLabel}>
      <div class="nh-process-bar__main">
        <span class="nh-process-bar__icon" aria-hidden="true">${this._renderIcon()}</span>
        ${this.label ? html`<span class="nh-process-bar__label">${this.label}</span>` : nothing}
        ${this.timestamp ? html`<span class="nh-process-bar__time">${this.timestamp}</span>` : nothing}
        ${this.summary ? html`<span class="nh-process-bar__summary">${this.summary}</span>` : nothing}
      </div>
      ${this.actions ? html`<div class="nh-process-bar__actions">${this.actions}</div>` : nothing}
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-process-bar": NhProcessBar;
  }
}
