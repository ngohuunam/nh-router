import { LitElement, html, nothing, type PropertyValues, type TemplateResult } from "lit";
import { customElement, property } from "lit/decorators.js";

type NativeDialogWithRequestClose = HTMLDialogElement & { requestClose?: () => void };

let titleIdCounter = 0;

function supportsClosedBy(): boolean {
  return (
    typeof HTMLDialogElement !== "undefined" &&
    "closedBy" in (HTMLDialogElement.prototype as unknown as Record<string, unknown>)
  );
}

/**
 * [ATOM] §H — Dialog (thẻ <dialog> gốc, showModal).
 * Shell: tiêu đề + body (caller template) + footer (caller template).
 * Hình thức: COMPONENTS.md §H · Hợp đồng: components/common/dialog/spec.md
 */
@customElement("nh-dialog")
export class NhDialog extends LitElement {
  @property({ type: String }) heading = "";
  @property({ attribute: false }) headerActions: TemplateResult | null = null;
  @property({ attribute: false }) body: TemplateResult | null = null;
  @property({ attribute: false }) footer: TemplateResult | null = null;
  @property({ type: String }) size: "form" | "wide" = "form";
  @property({ type: String, attribute: "dialog-id" }) dialogId = "";
  @property({ type: String }) closedby: "closerequest" | "any" | "none" = "closerequest";

  private _titleId = `nh-dialog-title-${++titleIdCounter}`;
  private _dialogEl: HTMLDialogElement | null = null;
  private _pressedOutside = false;

  protected createRenderRoot() {
    return this;
  }

  protected firstUpdated() {
    this._bindDialog();
    this._syncClosedby();
  }

  connectedCallback() {
    super.connectedCallback();
    if (this.hasUpdated) {
      this._bindDialog();
      this._syncClosedby();
    }
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    const dlg = this._dialogEl;
    if (dlg) {
      dlg.removeEventListener("close", this._onNativeClose);
      dlg.removeEventListener("cancel", this._onNativeCancel);
      dlg.removeEventListener("pointerdown", this._onPointerDown);
      dlg.removeEventListener("pointerup", this._onPointerUp);
    }
    this._dialogEl = null;
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("closedby")) {
      this._syncClosedby();
    }
  }

  private _syncClosedby() {
    const dlg = this._dialogEl;
    if (!dlg) return;
    dlg.removeEventListener("pointerdown", this._onPointerDown);
    dlg.removeEventListener("pointerup", this._onPointerUp);
    this._pressedOutside = false;
    if (this.closedby === "closerequest") {
      dlg.removeAttribute("closedby");
      return;
    }
    if (supportsClosedBy()) {
      dlg.setAttribute("closedby", this.closedby);
    }
    if (this.closedby === "any" && !supportsClosedBy()) {
      dlg.addEventListener("pointerdown", this._onPointerDown);
      dlg.addEventListener("pointerup", this._onPointerUp);
    }
  }

  private _bindDialog() {
    const dlg = this.querySelector<HTMLDialogElement>("dialog.nh-dialog");
    if (!dlg || dlg === this._dialogEl) return;
    this._dialogEl = dlg;
    dlg.addEventListener("close", this._onNativeClose);
    dlg.addEventListener("cancel", this._onNativeCancel);
  }

  private _onNativeClose = () => {
    const dlg = this._dialogEl;
    const returnValue = dlg?.returnValue ?? "";
    if (dlg) dlg.returnValue = "";
    this.dispatchEvent(
      new CustomEvent("nh-dialog-close", { bubbles: true, detail: { returnValue } })
    );
  };

  private _onNativeCancel = (event: Event) => {
    if (this.closedby !== "none") return;
    event.preventDefault();
    this.dispatchEvent(new CustomEvent("nh-dialog-cancel", { bubbles: true }));
  };

  private _isOutside(e: PointerEvent): boolean {
    const dlg = this._dialogEl;
    if (!dlg) return false;
    const r = dlg.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  }

  private _onPointerDown = (e: PointerEvent) => {
    this._pressedOutside = this._isOutside(e);
  };

  private _onPointerUp = (e: PointerEvent) => {
    if (this._pressedOutside && this._isOutside(e) && this._dialogEl?.hasAttribute("open")) {
      this.close();
    }
    this._pressedOutside = false;
  };

  show() {
    const dlg = this._dialogEl;
    if (!dlg || dlg.hasAttribute("open")) return;
    if (typeof dlg.showModal === "function") {
      dlg.showModal();
    } else {
      // Fallback môi trường test (jsdom thiếu dialog API)
      dlg.setAttribute("open", "");
    }
    this.dispatchEvent(new CustomEvent("nh-dialog-open", { bubbles: true }));
  }

  close(returnValue = "") {
    const dlg = this._dialogEl;
    if (!dlg || !dlg.hasAttribute("open")) return;
    if (typeof dlg.close === "function") {
      dlg.close(returnValue);
    } else {
      dlg.removeAttribute("open");
      dlg.returnValue = returnValue;
      dlg.dispatchEvent(new Event("close"));
    }
  }

  requestClose() {
    const dlg = this._dialogEl as NativeDialogWithRequestClose | null;
    if (dlg && typeof dlg.requestClose === "function") {
      dlg.requestClose();
      return;
    }
    const cancelEvent = new Event("cancel", { cancelable: true });
    dlg?.dispatchEvent(cancelEvent);
    if (!cancelEvent.defaultPrevented) {
      this.close();
    }
  }

  render() {
    return html`<dialog
      class="nh-dialog nh-dialog--${this.size}"
      aria-labelledby=${this._titleId}
      id=${this.dialogId || nothing}
    >
      ${this.headerActions
        ? html`<div class="nh-dialog__header">
            <h2 class="nh-dialog__title" id=${this._titleId}>${this.heading}</h2>
            <div class="nh-dialog__header-actions">${this.headerActions}</div>
          </div>`
        : html`<h2 class="nh-dialog__title" id=${this._titleId}>${this.heading}</h2>`}
      ${this.body ? html`<div class="nh-dialog__body">${this.body}</div>` : nothing}
      ${this.footer ? html`<div class="nh-dialog__footer">${this.footer}</div>` : nothing}
    </dialog>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-dialog": NhDialog;
  }
}
