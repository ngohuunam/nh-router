import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { formatNumber, formatPct } from "../../../lib/format-vi";

@customElement("nh-quota-bar")
export class NhQuotaBar extends LitElement {
  @property({ type: String }) label = "Hạn mức";
  @property({ type: Number }) used = 0;
  @property({ type: Number }) limit = 0;
  @property({ type: Number }) percent: number | undefined = undefined;
  @property({ type: String }) unit = "";
  @property({ type: Boolean }) unknown = false;
  @property({ type: String, attribute: "unknown-label" }) unknownLabel = "Không có API kiểm tra hạn mức";
  @property({ type: String, attribute: "reset-text" }) resetText = "";
  @property({ type: Boolean, attribute: "show-percent" }) showPercent = true;

  protected createRenderRoot() {
    return this;
  }

  private _computePercent(): number | null {
    if (this.unknown) return null;
    if (typeof this.percent === "number" && !Number.isNaN(this.percent)) {
      return Math.max(0, Math.min(100, this.percent));
    }
    if (this.limit > 0) {
      return Math.max(0, Math.min(100, (this.used / this.limit) * 100));
    }
    return null;
  }

  render() {
    const pct = this._computePercent();
    if (pct === null) {
      return html`<div class="nh-quota-bar nh-quota-bar--unknown">
        <span class="nh-quota-bar__label">${this.label}</span>
        <span class="nh-quota-bar__sep" aria-hidden="true">·</span>
        <span class="nh-quota-bar__unknown">${this.unknownLabel}</span>
        ${this.resetText
          ? html`<span class="nh-quota-bar__sep" aria-hidden="true">·</span><span class="nh-quota-bar__meta">${this.resetText}</span>`
          : nothing}
      </div>`;
    }

    const tone = pct >= 100 ? "full" : pct >= 85 ? "warn" : "ok";
    const ratioText = this.limit > 0
      ? `${formatNumber(this.used)} / ${formatNumber(this.limit)}${this.unit ? ` ${this.unit}` : ""}`
      : "";
    const pctText = this.showPercent ? formatPct(pct, 0) : "";
    const summaryText = [ratioText, pctText ? (ratioText ? `(${pctText})` : pctText) : ""].filter(Boolean).join(" ");

    return html`<div class="nh-quota-bar">
      <div class="nh-quota-bar__head">
        <span class="nh-quota-bar__title">
          <span class="nh-quota-bar__label">${this.label}</span>
          ${this.resetText
            ? html`<span class="nh-quota-bar__sep" aria-hidden="true">·</span><span class="nh-quota-bar__meta">${this.resetText}</span>`
            : nothing}
        </span>
        <span class=${`nh-quota-bar__stat ${tone === "warn" ? "nh-quota-bar__stat--warn" : tone === "full" ? "nh-quota-bar__stat--full" : ""}`}>
          ${summaryText}
        </span>
      </div>
      <progress
        class=${`nh-quota-bar__progress nh-quota-bar__progress--${tone}`}
        value=${pct}
        max="100"
        aria-label=${`${this.label}: ${summaryText}`}
      ></progress>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-quota-bar": NhQuotaBar;
  }
}
