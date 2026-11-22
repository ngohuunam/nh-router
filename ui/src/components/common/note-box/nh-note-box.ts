import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, property } from "lit/decorators.js";
import { icons } from "../../../lib/icons";

export type NhNoteBoxVariant = "info" | "warning" | "error" | "cache";

@customElement("nh-note-box")
export class NhNoteBox extends LitElement {
  @property({ type: String }) variant: NhNoteBoxVariant = "info";
  @property({ type: String }) heading = "";
  @property({ type: String }) message = "";
  @property({ attribute: false }) content: TemplateResult | null = null;

  protected createRenderRoot() {
    return this;
  }

  private _renderIcon() {
    if (this.variant === "warning") return icons.alertTriangle(15);
    if (this.variant === "error") return icons.xCircle(15);
    if (this.variant === "cache") return icons.database(15);
    return icons.info(15);
  }

  render() {
    return html`<div class="nh-note-box nh-note-box--${this.variant}" role="note">
      <span class="nh-note-box__icon" aria-hidden="true">${this._renderIcon()}</span>
      <div class="nh-note-box__body">
        ${this.heading ? html`<p class="nh-note-box__heading">${this.heading}</p>` : nothing}
        ${this.message ? html`<p class="nh-note-box__msg">${this.message}</p>` : nothing}
        ${this.content ?? nothing}
      </div>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-note-box": NhNoteBox;
  }
}
