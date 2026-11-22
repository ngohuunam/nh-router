import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { icons } from "../../../lib/icons";
import "../badge";
import "../button";

export type NhLoadingVariant = "skeleton" | "progress" | "error" | "live-lost";
export type NhLoadingPreset = "kpi" | "chart" | "table-row" | "leg-card" | "text";

let progressIdSeq = 0;

@customElement("nh-loading")
export class NhLoading extends LitElement {
  @property({ type: String }) variant: NhLoadingVariant = "skeleton";
  @property({ type: String }) preset: NhLoadingPreset = "text";
  @property({ type: Number }) rows = 3;
  @property({ attribute: false }) value: number | null = null;
  @property({ type: Number }) max = 100;
  @property({ type: String }) label = "Đang tải dữ liệu";
  @property({ type: String, attribute: "error-message" }) errorMessage = "";
  @property({ type: String, attribute: "retry-label" }) retryLabel = "Thử lại";
  @property({ type: Number }) attempt = 1;
  @property({ type: String, attribute: "last-updated" }) lastUpdated = "";
  @property({ type: Number, attribute: "delay-ms" }) delayMs = 300;

  @state() private _visible = false;
  private _timer: ReturnType<typeof setTimeout> | null = null;
  private readonly _labelId = `nh-load-lbl-${++progressIdSeq}`;

  protected createRenderRoot() {
    return this;
  }

  connectedCallback(): void {
    super.connectedCallback();
    this._scheduleDelay();
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    if (this._timer) {
      clearTimeout(this._timer);
      this._timer = null;
    }
  }

  protected updated(changed: PropertyValues<this>): void {
    if (changed.has("delayMs") || changed.has("variant")) {
      this._scheduleDelay();
    }
  }

  private _scheduleDelay(): void {
    if (this._timer) {
      clearTimeout(this._timer);
      this._timer = null;
    }
    if (this.variant !== "skeleton" || this.delayMs <= 0) {
      this._visible = true;
      return;
    }
    this._visible = false;
    this._timer = setTimeout(() => {
      this._visible = true;
    }, this.delayMs);
  }

  render() {
    if (this.variant === "progress") {
      return html`<div class="nh-loading">
        <div class="nh-loading__progress-wrap">
          ${this.label ? html`<span id=${this._labelId} class="nh-loading__progress-label">${this.label}</span>` : nothing}
          <progress
            class="nh-loading__progress"
            max=${this.max}
            value=${ifDefined(this.value !== null && this.value !== undefined ? this.value : undefined)}
            aria-labelledby=${ifDefined(this.label ? this._labelId : undefined)}
            aria-label=${ifDefined(!this.label ? "Tiến trình xử lý" : undefined)}
          ></progress>
        </div>
      </div>`;
    }

    if (this.variant === "error") {
      return html`<div class="nh-loading" role="alert">
        <div class="nh-loading__error">
          <span class="nh-loading__error-text">
            ${icons.alertTriangle(16)}
            <span>${this.errorMessage || "Không tải được dữ liệu."}</span>
          </span>
          <nh-button
            variant="secondary"
            size="sm"
            .icon=${icons.refresh(14)}
            label=${this.retryLabel}
            @nh-click=${() => this.dispatchEvent(new CustomEvent("nh-retry", { bubbles: true }))}
          ></nh-button>
        </div>
      </div>`;
    }

    if (this.variant === "live-lost") {
      const msg = this.lastUpdated
        ? `Đang kết nối lại… (lần ${this.attempt}) · dữ liệu lúc ${this.lastUpdated}`
        : `Đang kết nối lại… (lần ${this.attempt})`;
      return html`<div class="nh-loading" role="status">
        <nh-badge variant="warning" .icon=${icons.alertTriangle(11)} label=${msg}></nh-badge>
      </div>`;
    }

    if (!this._visible) {
      return html`<span class="nh-loading__sr" role="status">${this.label}</span>`;
    }

    const count = Math.max(1, this.rows);
    return html`<div class="nh-loading">
      <span class="nh-loading__sr" role="status">${this.label}</span>
      <div class="nh-loading__skeleton-group" aria-hidden="true">
        ${this.preset === "text"
          ? Array.from({ length: count }, (_, idx) => html`
              <div class="nh-skeleton nh-loading__box nh-loading__box--text ${idx === count - 1 && count > 1 ? "nh-loading__box--short" : ""}"></div>
            `)
          : this.preset === "table-row"
            ? Array.from({ length: count }, () => html`<div class="nh-skeleton nh-loading__box nh-loading__box--table-row"></div>`)
            : html`<div class="nh-skeleton nh-loading__box nh-loading__box--${this.preset}"></div>`}
      </div>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-loading": NhLoading;
  }
}
