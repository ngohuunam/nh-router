import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";

export type NhButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "danger"
  | "secondary-danger";

export type NhButtonSize = "md" | "sm";
export type NhButtonType = "button" | "submit" | "reset";

@customElement("nh-button")
export class NhButton extends LitElement {
  @property({ type: String }) variant: NhButtonVariant = "secondary";
  @property({ type: String }) size: NhButtonSize = "md";
  @property({ type: String }) type: NhButtonType = "button";
  @property({ type: String }) label = "";
  @property({ type: Boolean }) disabled = false;
  @property({ type: Boolean }) loading = false;
  @property({ type: Boolean, attribute: "icon-only" }) iconOnly = false;
  @property({ attribute: false }) icon: TemplateResult | null = null;
  @property({ type: String, attribute: "aria-label" }) ariaLabel = "";
  @property({ type: String }) commandfor = "";
  @property({ type: String }) command = "";

  @state() private _fallbackLabel = "";

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    if (!this.label && !this._fallbackLabel && !this.querySelector("button")) {
      const raw = this.textContent?.trim() ?? "";
      if (raw) {
        this._fallbackLabel = raw;
      }
    }
    super.connectedCallback();
  }

  private handleClick(event: MouseEvent) {
    if (this.disabled || this.loading) {
      event.preventDefault();
      event.stopPropagation();
      return;
    }
    this.dispatchEvent(
      new CustomEvent("nh-click", {
        bubbles: true,
        detail: { originalEvent: event },
      })
    );
  }

  private handleKeydown(event: KeyboardEvent) {
    if ((this.disabled || this.loading) && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      event.stopPropagation();
    }
  }

  private renderSpinner() {
    return html`<span class="nh-button__spinner" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
        <path d="M12 2a10 10 0 0 1 10 10" stroke-linecap="round" />
      </svg>
    </span>`;
  }

  render() {
    const text = this.label || this._fallbackLabel;
    const classes = [
      "nh-button",
      `nh-button--${this.variant}`,
      `nh-button--${this.size}`,
      this.iconOnly ? "nh-button--icon-only" : "",
      this.loading ? "nh-button--loading" : "",
    ]
      .filter(Boolean)
      .join(" ");

    return html`<button
      class=${classes}
      type=${this.type}
      ?disabled=${this.disabled}
      aria-disabled=${ifDefined(this.loading ? "true" : undefined)}
      aria-busy=${ifDefined(this.loading ? "true" : undefined)}
      aria-label=${ifDefined(this.ariaLabel || undefined)}
      commandfor=${ifDefined(this.commandfor || undefined)}
      command=${ifDefined(this.command || undefined)}
      @click=${this.handleClick}
      @keydown=${this.handleKeydown}
    >
      ${this.loading
        ? this.renderSpinner()
        : this.icon
          ? html`<span class="nh-button__icon" aria-hidden="true">${this.icon}</span>`
          : nothing}
      ${!this.iconOnly && text
        ? html`<span class="nh-button__label">${text}</span>`
        : nothing}
    </button>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-button": NhButton;
  }
}
