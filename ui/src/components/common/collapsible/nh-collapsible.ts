import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, property } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { icons } from "../../../lib/icons";
import { getUserStorageKey } from "../../../lib/ui-state";
import "../badge";
import type { NhBadgeVariant } from "../badge";

export type NhCollapsibleVariant = "details" | "lane";
export type NhCollapsibleTone = "neutral" | "chain-text" | "chain-vision" | "chain-image" | "chain-video";

@customElement("nh-collapsible")
export class NhCollapsible extends LitElement {
  @property({ type: String }) variant: NhCollapsibleVariant = "details";
  @property({ type: Boolean, reflect: true }) open = false;
  @property({ type: String }) heading = "";
  @property({ attribute: "summary-meta" }) summaryMeta: TemplateResult | string = "";
  @property({ type: String, attribute: "badge-text" }) badgeText = "";
  @property({ type: String, attribute: "badge-variant" }) badgeVariant: NhBadgeVariant = "neutral";
  @property({ type: Boolean }) draggable = false;
  @property({ attribute: false }) actions: TemplateResult | null = null;
  @property({ attribute: false }) body: TemplateResult | null = null;
  @property({ type: String, attribute: "storage-key" }) storageKey = "";
  @property({ type: String }) tone: NhCollapsibleTone = "neutral";

  protected createRenderRoot() {
    return this;
  }

  private _defaultOpen: boolean | undefined;

  private _readPersistedOpen(): void {
    if (!this.storageKey) return;
    try {
      const saved = localStorage.getItem(getUserStorageKey(`nh_col_${this.storageKey}`));
      this.open = saved === "1" ? true : saved === "0" ? false : (this._defaultOpen ?? false);
    } catch {
      // Ignore storage error
    }
  }

  private _onUserChanged = (): void => {
    this._readPersistedOpen();
  };

  connectedCallback(): void {
    super.connectedCallback();
    this._defaultOpen ??= this.open;
    this._readPersistedOpen();
    if (typeof window !== "undefined") {
      window.addEventListener("nh-user-changed", this._onUserChanged);
    }
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    if (typeof window !== "undefined") {
      window.removeEventListener("nh-user-changed", this._onUserChanged);
    }
  }

  private _persistAndEmit(next: boolean): void {
    this.open = next;
    if (this.storageKey) {
      try {
        localStorage.setItem(getUserStorageKey(`nh_col_${this.storageKey}`), next ? "1" : "0");
      } catch {
        // Ignore storage error
      }
    }
    this.dispatchEvent(new CustomEvent("nh-toggle", { bubbles: true, detail: { open: next } }));
  }

  private _onNativeToggle = (e: Event): void => {
    const d = e.currentTarget as HTMLDetailsElement;
    if (d.open !== this.open) {
      this._persistAndEmit(d.open);
    }
  };

  private _onLaneClick = (): void => {
    this._persistAndEmit(!this.open);
  };

  private _onBeforeMatch = (): void => {
    if (!this.open) this._persistAndEmit(true);
  };

  render() {
    if (this.variant === "details") {
      return html`<div class="nh-collapsible ${this.open ? "nh-collapsible--open" : ""}">
        <details class="nh-collapsible__details" ?open=${this.open} @toggle=${this._onNativeToggle}>
          <summary class="nh-collapsible__summary ${this.badgeText ? "nh-collapsible__summary--has-badge" : ""}">
            <span class="nh-collapsible__title">${this.heading}</span>
            ${this.badgeText
              ? html`<nh-badge class="nh-collapsible__badge" size="sm" variant=${this.badgeVariant} label=${this.badgeText}></nh-badge>`
              : nothing}
            ${this.summaryMeta ? html`<span class="nh-collapsible__meta">${this.summaryMeta}</span>` : nothing}
          </summary>
          ${this.body || this.actions
            ? html`<div class="nh-collapsible__details-body">
                ${this.actions ? html`<div class="nh-collapsible__details-actions">${this.actions}</div>` : nothing}
                ${this.body ?? nothing}
              </div>`
            : nothing}
        </details>
      </div>`;
    }

    const cls = [
      "nh-collapsible",
      `nh-collapsible--${this.tone}`,
      this.open ? "nh-collapsible--open" : "",
    ].filter(Boolean).join(" ");

    return html`<div class=${cls}>
      <div class="nh-collapsible__lane-header">
        ${this.draggable
          ? html`<button
              type="button"
              class="nh-collapsible__handle"
              aria-label=${`Kéo sắp xếp ${this.heading}`}
              title="Kéo để sắp xếp thứ tự"
            >${icons.gripVertical(15)}</button>`
          : nothing}
        <button
          type="button"
          class="nh-collapsible__trigger ${this.badgeText ? "nh-collapsible__trigger--has-badge" : ""}"
          aria-expanded=${this.open ? "true" : "false"}
          @click=${this._onLaneClick}
        >
          <span class="nh-collapsible__chevron" aria-hidden="true">${icons.chevronRight(14)}</span>
          <span class="nh-collapsible__title">${this.heading}</span>
          ${this.badgeText
            ? html`<nh-badge class="nh-collapsible__badge" size="sm" variant=${this.badgeVariant} label=${this.badgeText}></nh-badge>`
            : nothing}
          ${this.summaryMeta ? html`<span class="nh-collapsible__meta">${this.summaryMeta}</span>` : nothing}
        </button>
        ${this.actions ? html`<div class="nh-collapsible__actions">${this.actions}</div>` : nothing}
      </div>
      <div
        class="nh-collapsible__lane-panel"
        hidden=${ifDefined(!this.open ? "until-found" : undefined)}
        @beforematch=${this._onBeforeMatch}
      >
        <div class="nh-collapsible__lane-inner">
          ${this.body ?? nothing}
        </div>
      </div>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-collapsible": NhCollapsible;
  }
}
