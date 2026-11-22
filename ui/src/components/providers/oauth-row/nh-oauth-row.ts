import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { icons } from "../../../lib/icons";
import "../../common/badge";
import "../../common/button";

export type NhOAuthStatus = "connected" | "expiring" | "expired" | "disconnected";
export type NhOAuthAction = "connect" | "reconnect" | "refresh" | "disconnect";

const STATUS_META: Record<NhOAuthStatus, { badge: "success" | "warning" | "error" | "neutral"; label: string }> = {
  connected: { badge: "success", label: "Đã kết nối" },
  expiring: { badge: "warning", label: "Sắp hết hạn" },
  expired: { badge: "error", label: "Hết hạn" },
  disconnected: { badge: "neutral", label: "Chưa kết nối" },
};

@customElement("nh-oauth-row")
export class NhOAuthRow extends LitElement {
  @property({ type: String, attribute: "provider-name" }) providerName = "";
  @property({ type: String, attribute: "account-email" }) accountEmail = "";
  @property({ type: String }) status: NhOAuthStatus = "connected";
  @property({ type: String, attribute: "expires-text" }) expiresText = "";
  @property({ type: String, attribute: "last-refresh-text" }) lastRefreshText = "";
  @property({ type: Boolean }) busy = false;
  @property({ type: Boolean, attribute: "can-disconnect" }) canDisconnect = true;

  protected createRenderRoot() {
    return this;
  }

  private _emit(action: NhOAuthAction): void {
    this.dispatchEvent(
      new CustomEvent("nh-oauth-action", {
        bubbles: true,
        detail: { action, providerName: this.providerName, accountEmail: this.accountEmail },
      }),
    );
  }

  render() {
    const meta = STATUS_META[this.status] || STATUS_META.disconnected;
    const subParts = [this.providerName, this.expiresText, this.lastRefreshText].filter(Boolean);

    return html`<div class="nh-oauth-row">
      <div class="nh-oauth-row__info">
        <span class="nh-oauth-row__icon" aria-hidden="true">${icons.keyRound(15)}</span>
        <div class="nh-oauth-row__identity">
          <span class="nh-oauth-row__email">${this.accountEmail || "Chưa liên kết tài khoản OAuth"}</span>
          ${subParts.length > 0 ? html`<span class="nh-oauth-row__meta">${subParts.join(" · ")}</span>` : nothing}
        </div>
        <nh-badge size="sm" variant=${meta.badge} dot label=${meta.label}></nh-badge>
      </div>
      <div class="nh-oauth-row__actions">
        ${this.status === "disconnected"
          ? html`<nh-button
              size="sm"
              variant="primary"
              label="Kết nối OAuth"
              ?loading=${this.busy}
              @nh-click=${() => this._emit("connect")}
            ></nh-button>`
          : this.status === "expired" || this.status === "expiring"
            ? html`<nh-button
                size="sm"
                variant="secondary"
                label="Kết nối lại"
                ?loading=${this.busy}
                @nh-click=${() => this._emit("reconnect")}
              ></nh-button>`
            : html`<nh-button
                size="sm"
                variant="ghost"
                label="Làm mới"
                .icon=${icons.refresh(13)}
                ?loading=${this.busy}
                @nh-click=${() => this._emit("refresh")}
              ></nh-button>`}
        ${this.status !== "disconnected" && this.canDisconnect
          ? html`<nh-button
              size="sm"
              variant="secondary-danger"
              label="Ngắt kết nối"
              ?disabled=${this.busy}
              @nh-click=${() => this._emit("disconnect")}
            ></nh-button>`
          : nothing}
      </div>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-oauth-row": NhOAuthRow;
  }
}
