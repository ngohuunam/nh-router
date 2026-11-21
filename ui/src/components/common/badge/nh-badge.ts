import { LitElement, html, nothing, type PropertyValues, type TemplateResult } from "lit";
import { customElement, property, state } from "lit/decorators.js";

export type NhBadgeVariant =
  | "success"
  | "error"
  | "warning"
  | "cache"
  | "info"
  | "neutral"
  | "chain-text"
  | "chain-vision"
  | "chain-image"
  | "chain-video";

export type NhBadgeSize = "md" | "sm" | "xs";

@customElement("nh-badge")
export class NhBadge extends LitElement {
  @property({ type: String }) variant: NhBadgeVariant = "neutral";
  @property({ type: String }) size: NhBadgeSize = "md";
  @property({ type: String }) label = "";
  @property({ type: Boolean }) dot = false;
  @property({ attribute: false }) icon: TemplateResult | null = null;
  @property({ type: Number, attribute: "cooldown-seconds" }) cooldownSeconds = 0;
  @property({ type: String, attribute: "active-label" }) activeLabel = "Active";

  @state() private _fallbackLabel = "";
  @state() private _remainingSeconds = 0;
  @state() private _cooldownCompleted = false;

  private _timerId: ReturnType<typeof setInterval> | null = null;
  private _initialCooldown = 0;

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    if (!this.label && !this._fallbackLabel && !this.querySelector(".nh-badge")) {
      const raw = this.textContent?.trim() ?? "";
      if (raw) {
        this._fallbackLabel = raw;
      }
    }
    super.connectedCallback();
    if (this.cooldownSeconds > 0 && !this._cooldownCompleted && !this._timerId) {
      this._startCooldown(this.cooldownSeconds);
    }
  }

  disconnectedCallback() {
    this._clearTimer();
    super.disconnectedCallback();
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("cooldownSeconds")) {
      this._clearTimer();
      this._cooldownCompleted = false;
      if (this.cooldownSeconds > 0) {
        this._startCooldown(this.cooldownSeconds);
      } else {
        this._remainingSeconds = 0;
      }
    }
  }

  private _clearTimer() {
    if (this._timerId !== null) {
      clearInterval(this._timerId);
      this._timerId = null;
    }
  }

  private _startCooldown(seconds: number) {
    this._clearTimer();
    const total = Math.max(0, Math.floor(seconds));
    this._initialCooldown = total;
    this._remainingSeconds = total;
    if (total <= 0) return;

    this._timerId = setInterval(() => {
      if (this._remainingSeconds <= 1) {
        this._clearTimer();
        this._remainingSeconds = 0;
        this._cooldownCompleted = true;
        this.dispatchEvent(
          new CustomEvent("nh-cooldown-end", {
            bubbles: true,
            detail: { previousSeconds: this._initialCooldown },
          })
        );
      } else {
        this._remainingSeconds -= 1;
      }
    }, 1000);
  }

  render() {
    const isCountingDown = this._remainingSeconds > 0;
    const effectiveVariant: NhBadgeVariant = isCountingDown
      ? "warning"
      : this._cooldownCompleted
        ? "success"
        : this.variant;
    const showDot = isCountingDown || this._cooldownCompleted ? true : this.dot;
    const baseLabel = this.label || this._fallbackLabel;
    const text = isCountingDown
      ? `${baseLabel || "Cooldown"} ${this._remainingSeconds}s`
      : this._cooldownCompleted
        ? this.activeLabel
        : baseLabel;

    const classes = [
      "nh-badge",
      `nh-badge--${effectiveVariant}`,
      `nh-badge--${this.size}`,
      isCountingDown ? "nh-badge--countdown" : "",
    ]
      .filter(Boolean)
      .join(" ");

    return html`<span class=${classes}>
      ${!isCountingDown && !this._cooldownCompleted && this.icon
        ? html`<span class="nh-badge__icon" aria-hidden="true">${this.icon}</span>`
        : showDot
          ? html`<span class="nh-badge__dot" aria-hidden="true"></span>`
          : nothing}
      <span class="nh-badge__label">${text}</span>
    </span>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-badge": NhBadge;
  }
}
