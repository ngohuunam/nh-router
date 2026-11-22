import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { icons } from "../../../lib/icons";
import "../../common/badge";
import "../../common/button";
import "../../common/loading";
import "../../common/popover";
import type { NhPopoverItem } from "../../common/popover";

export type NhLegCardStatus = "active" | "cooldown" | "paused" | "error" | "gate-blocked";

export interface NhLegCapChip {
  key: "TEXT" | "TOOL" | "VISION" | "IMAGE" | "VIDEO";
  allowed: boolean;
}

@customElement("nh-leg-card")
export class NhLegCard extends LitElement {
  @property({ type: String, attribute: "leg-id" }) legId = "";
  @property({ type: String }) name = "";
  @property({ type: String, attribute: "provider-name" }) providerName = "";
  @property({ type: String, attribute: "model-id" }) modelId = "";
  @property({ type: Number, attribute: "key-count" }) keyCount = 0;
  @property({ attribute: false }) capabilities: NhLegCapChip[] = [];
  @property({ type: String }) status: NhLegCardStatus = "active";
  @property({ type: String }) variant: "card" | "catalog" = "card";
  @property({ type: Boolean }) selected = false;
  @property({ type: Boolean, attribute: "draft-new" }) draftNew = false;
  @property({ type: Boolean }) shared = false;
  @property({ type: Boolean }) highlighted = false;
  @property({ type: Boolean }) loading = false;
  @property({ type: Boolean, attribute: "already-in-chain" }) alreadyInChain = false;
  @property({ type: Number, attribute: "cooldown-seconds" }) cooldownSeconds = 0;
  @property({ type: String, attribute: "cooldown-label" }) cooldownLabel = "";
  @property({ type: Number, attribute: "error-rate-15m" }) errorRate15m = 0;
  @property({ type: String, attribute: "gate-reason" }) gateReason = "";
  @property({ type: String, attribute: "stats-text" }) statsText = "";
  @property({ type: Boolean }) draggable = false;
  @property({ type: Boolean, attribute: "can-move-prev" }) canMovePrev = false;
  @property({ type: Boolean, attribute: "can-move-next" }) canMoveNext = false;

  protected createRenderRoot() {
    return this;
  }

  connectedMoveCallback(): void {
    this.requestUpdate();
  }

  private _emit(name: string, detail: Record<string, unknown> = {}): void {
    this.dispatchEvent(new CustomEvent(name, { bubbles: true, detail: { legId: this.legId, ...detail } }));
  }

  private _menuItems(): NhPopoverItem[] {
    return [
      { id: "select", label: "Xem trong Inspector" },
      { id: "prev", label: "Di chuyển trái ←", disabled: !this.canMovePrev, disabledReason: "Đang ở đầu dây" },
      { id: "next", label: "Di chuyển phải →", disabled: !this.canMoveNext, disabledReason: "Đang ở cuối dây" },
      { id: "toggle", label: this.status === "paused" ? "Kích hoạt lại leg" : "Tạm dừng leg" },
      { id: "sep", label: "", separator: true },
      { id: "remove", label: "Gỡ khỏi dây", danger: true },
    ];
  }

  private _onMenuSelect = (e: CustomEvent<{ id: string }>): void => {
    const id = e.detail.id;
    if (id === "select") this._emit("nh-leg-select");
    else if (id === "prev") this._emit("nh-leg-move", { direction: "prev" });
    else if (id === "next") this._emit("nh-leg-move", { direction: "next" });
    else if (id === "toggle") this._emit("nh-leg-toggle");
    else if (id === "remove") this._emit("nh-leg-remove");
  };

  private _renderMetaLine() {
    if (this.status === "cooldown") {
      return html`<div class="nh-leg-card__meta nh-leg-card__meta--warn">
        ${this.cooldownLabel || `cooldown · ${this.cooldownSeconds}s`}
      </div>`;
    }
    if (this.status === "paused") {
      return html`<div class="nh-leg-card__meta">đã tạm dừng — bị bỏ qua</div>`;
    }
    if (this.status === "gate-blocked") {
      return html`<div class="nh-leg-card__meta nh-leg-card__meta--error">
        ${icons.shieldAlert(12)} ${this.gateReason || "bị cổng chặn"}
      </div>`;
    }
    if (this.status === "error") {
      return html`<div class="nh-leg-card__meta nh-leg-card__meta--error">
        lỗi 15p: ${this.errorRate15m}% · ${this.statsText || ""}
      </div>`;
    }
    return html`<div class="nh-leg-card__meta">${this.statsText || "0 req · 0% lỗi"}</div>`;
  }

  render() {
    if (this.loading) {
      return html`<nh-loading variant="skeleton" preset="leg-card" delay-ms="0"></nh-loading>`;
    }

    if (this.variant === "catalog") {
      return html`<div class="nh-leg-card__catalog ${this.alreadyInChain ? "nh-leg-card__catalog--dim" : ""}">
        <div class="nh-leg-card__content">
          <div class="nh-leg-card__row1">
            <span class="nh-leg-card__name">${this.name || this.legId}</span>
            <span class="nh-leg-card__sub">${this.providerName} · ${this.modelId}</span>
          </div>
          <div class="nh-leg-card__tags">
            ${this.capabilities.map(
              (c) => html`<span class="nh-leg-card__cap ${c.allowed ? "" : "nh-leg-card__cap--blocked"}">${c.allowed ? c.key : `✕ ${c.key}`}</span>`,
            )}
            ${this.alreadyInChain ? html`<span class="nh-leg-card__meta">Đã có trong dây</span>` : nothing}
          </div>
        </div>
        <nh-button
          variant="secondary"
          size="sm"
          label=${this.alreadyInChain ? "Đã thêm" : "+ Thêm"}
          ?disabled=${this.alreadyInChain}
          @nh-click=${() => this._emit("nh-leg-add")}
        ></nh-button>
      </div>`;
    }

    const cls = [
      "nh-leg-card",
      `nh-leg-card--${this.status}`,
      this.selected ? "nh-leg-card--selected" : "",
      this.draftNew ? "nh-leg-card--draft-new" : "",
      this.highlighted ? "nh-leg-card--highlighted" : "",
    ].filter(Boolean).join(" ");

    return html`<div class=${cls} data-leg-id=${this.legId}>
      ${this.draggable
        ? html`<button
            type="button"
            class="nh-leg-card__handle"
            aria-label=${`Kéo đổi vị trí leg ${this.name || this.legId}`}
            title="Kéo đổi vị trí"
          >${icons.gripVertical(14)}</button>`
        : nothing}
      <div class="nh-leg-card__content">
        <div class="nh-leg-card__row1">
          <button
            type="button"
            class="nh-leg-card__select-btn"
            aria-pressed=${this.selected ? "true" : "false"}
            @click=${() => this._emit("nh-leg-select")}
          >
            <span class="nh-leg-card__dot" aria-hidden="true"></span>
            <span class="nh-leg-card__name">${this.name || this.legId}</span>
            <span class="nh-leg-card__sub">${this.providerName} · ${this.keyCount} keys</span>
          </button>
          <nh-popover
            mode="menu"
            trigger-variant="ghost"
            trigger-size="sm"
            icon-only
            aria-label=${`Thao tác leg ${this.name || this.legId}`}
            .triggerIcon=${icons.moreVertical(14)}
            .items=${this._menuItems()}
            @nh-popover-select=${this._onMenuSelect}
          ></nh-popover>
        </div>
        <div class="nh-leg-card__tags">
          ${this.capabilities.map(
            (c) => html`<span class="nh-leg-card__cap ${c.allowed ? "" : "nh-leg-card__cap--blocked"}">${c.allowed ? c.key : `✕ ${c.key}`}</span>`,
          )}
          ${this.draftNew ? html`<nh-badge size="xs" variant="info" label="+ NHÁP"></nh-badge>` : nothing}
          ${this.shared ? html`<nh-badge size="xs" variant="neutral" label="dùng chung"></nh-badge>` : nothing}
        </div>
        ${this._renderMetaLine()}
      </div>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-leg-card": NhLegCard;
  }
}
