import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { icons } from "../../../lib/icons";
import "../../common/button";
import "../../common/dialog";
import type { NhDialog } from "../../common/dialog";

let dzSeq = 0;

@customElement("nh-danger-zone")
export class NhDangerZone extends LitElement {
  @property({ type: String }) heading = "Vùng nguy hiểm";
  @property({ type: String }) description = "";
  @property({ type: String, attribute: "action-label" }) actionLabel = "Xóa";
  @property({ type: String, attribute: "confirm-heading" }) confirmHeading = "Xác nhận xóa vĩnh viễn?";
  @property({ type: String, attribute: "confirm-body" }) confirmBody = "Thao tác này không thể hoàn tác.";
  @property({ type: String, attribute: "confirm-label" }) confirmLabel = "Xóa vĩnh viễn";
  @property({ type: String, attribute: "cancel-label" }) cancelLabel = "Hủy bỏ";
  @property({ type: Boolean }) locked = false;
  @property({ type: String, attribute: "lock-reason" }) lockReason = "";
  @property({ type: Boolean }) busy = false;

  private readonly _uid = ++dzSeq;

  protected createRenderRoot() {
    return this;
  }

  protected updated(): void {
    const triggerHost = this.querySelector<HTMLElement & { updateComplete?: Promise<unknown> }>(".nh-danger-zone__trigger");
    if (!triggerHost) return;
    const syncDescribedBy = () => {
      const btn = triggerHost.querySelector("button");
      if (!btn) return;
      if (this.locked && this.lockReason) {
        btn.setAttribute("aria-describedby", `nh-dz-lock-${this._uid}`);
      } else {
        btn.removeAttribute("aria-describedby");
      }
    };
    if (triggerHost.updateComplete) void triggerHost.updateComplete.then(syncDescribedBy);
    else syncDescribedBy();
  }

  private _openConfirm(): void {
    if (this.locked || this.busy) return;
    const dlg = this.querySelector<NhDialog>("nh-dialog");
    if (!dlg) return;
    const show = () => dlg.show();
    if (dlg.hasUpdated) show();
    else void dlg.updateComplete.then(show);
  }

  private _confirm(): void {
    this.querySelector<NhDialog>("nh-dialog")?.close("confirm");
    this.dispatchEvent(new CustomEvent("nh-danger-confirm", { bubbles: true }));
  }

  render() {
    const titleId = `nh-dz-title-${this._uid}`;
    const lockId = `nh-dz-lock-${this._uid}`;

    return html`<section class="nh-danger-zone" role="region" aria-labelledby=${titleId}>
      <div class="nh-danger-zone__row">
        <div class="nh-danger-zone__text">
          <h4 id=${titleId} class="nh-danger-zone__title">${this.heading}</h4>
          ${this.description ? html`<p class="nh-danger-zone__desc">${this.description}</p>` : nothing}
        </div>
        <nh-button
          class="nh-danger-zone__trigger"
          variant="danger"
          size="sm"
          label=${this.actionLabel}
          ?disabled=${this.locked}
          ?loading=${this.busy}
          @nh-click=${() => this._openConfirm()}
        ></nh-button>
      </div>
      ${this.locked && this.lockReason
        ? html`<p id=${lockId} class="nh-danger-zone__lock">
            <span aria-hidden="true">${icons.shieldAlert(14)}</span>
            <span>${this.lockReason}</span>
          </p>`
        : nothing}
      <nh-dialog
        heading=${this.confirmHeading}
        closedby="closerequest"
        .body=${html`<p class="nh-danger-zone__dialog-body">${this.confirmBody}</p>`}
        .footer=${html`
          <nh-button
            variant="secondary"
            label=${this.cancelLabel}
            autofocus
            @nh-click=${() => this.querySelector<NhDialog>("nh-dialog")?.close("cancel")}
          ></nh-button>
          <nh-button
            variant="danger"
            label=${this.confirmLabel}
            @nh-click=${() => this._confirm()}
          ></nh-button>
        `}
      ></nh-dialog>
    </section>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-danger-zone": NhDangerZone;
  }
}
