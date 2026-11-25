import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { icons } from "../../../lib/icons";
import "../../common/button";
import "../../common/dialog";
import type { NhDialog } from "../../common/dialog";
import { maskSecretValue, writeClipboardText } from "./nh-masked-secret.helpers";

let maskedSeq = 0;

@customElement("nh-masked-secret")
export class NhMaskedSecret extends LitElement {
  @property({ type: String }) kind: "secret" | "token" | "input" = "secret";
  @property({ type: String }) value = "";
  @property({ type: String }) masked = "";
  @property({ type: String }) label = "Bí mật";
  @property({ type: String }) name = "";
  @property({ type: String }) placeholder = "";
  @property({ type: Number, attribute: "reveal-seconds" }) revealSeconds = 30;
  @property({ type: Boolean, attribute: "server-reveal" }) serverReveal = false;
  @property({ type: Boolean }) copyable = true;
  @property({ type: Boolean }) disabled = false;

  @state() private _revealed = false;
  @state() private _confirmOpen = false;
  @state() private _copyVisible = false;
  @state() private _copyText = "";
  @state() private _copyCount = 0;

  private readonly _uid = ++maskedSeq;
  private _maskTimer: ReturnType<typeof setTimeout> | null = null;
  private _copyTimer: ReturnType<typeof setTimeout> | null = null;

  protected createRenderRoot() {
    return this;
  }

  connectedCallback(): void {
    super.connectedCallback();
    this.addEventListener("command", this._onHostCommand, true);
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this.removeEventListener("command", this._onHostCommand, true);
    this._clearMaskTimer();
    if (this._copyTimer) clearTimeout(this._copyTimer);
  }

  private _clearMaskTimer(): void {
    if (this._maskTimer) {
      clearTimeout(this._maskTimer);
      this._maskTimer = null;
    }
  }

  private _startAutoMask(): void {
    this._clearMaskTimer();
    if (this.kind !== "secret" || this.revealSeconds <= 0) return;
    this._maskTimer = setTimeout(() => {
      this._revealed = false;
      this._maskTimer = null;
      this.dispatchEvent(new CustomEvent("nh-secret-hide", { bubbles: true }));
    }, this.revealSeconds * 1000);
  }

  private _onRevealClick(): void {
    if (this.disabled) return;
    if (this._revealed) {
      this._revealed = false;
      this._clearMaskTimer();
      if (this.kind === "secret") {
        this.dispatchEvent(new CustomEvent("nh-secret-hide", { bubbles: true }));
      }
      return;
    }
    if (this.kind === "secret") {
      this._confirmOpen = true;
      const dlg = this.querySelector<NhDialog>("nh-dialog");
      if (dlg) {
        const show = () => dlg.show();
        if (dlg.hasUpdated) show();
        else void dlg.updateComplete.then(show);
      }
      return;
    }
    this._revealed = true;
  }

  private _confirmReveal(): void {
    this._confirmOpen = false;
    this.querySelector<NhDialog>("nh-dialog")?.close("confirm");
    if (this.serverReveal && !this.value) {
      this.dispatchEvent(new CustomEvent("nh-secret-reveal-request", { bubbles: true }));
    }
    this._revealed = true;
    this._startAutoMask();
    this.dispatchEvent(new CustomEvent("nh-secret-reveal", { bubbles: true }));
  }

  private _cancelReveal(): void {
    this._confirmOpen = false;
    this.querySelector<NhDialog>("nh-dialog")?.close("cancel");
  }

  private _onHostCommand = (e: Event): void => {
    const cmdEv = e as Event & { command?: string };
    const target = e.target as HTMLElement | null;
    const expectedTargetId = `nh-ms-val-${this._uid}`;
    if (cmdEv.command !== "--copy" || !target) return;
    if (target.id !== expectedTargetId && !target.closest(".nh-masked-secret__copy-btn")) return;
    e.preventDefault();
    void this._performCopy();
  };

  private _onCopyClick = (): void => {
    const supportsInvoker =
      typeof window !== "undefined" &&
      "CommandEvent" in window &&
      typeof HTMLButtonElement !== "undefined" &&
      "commandForElement" in HTMLButtonElement.prototype;
    if (supportsInvoker) return;
    void this._performCopy();
  };

  private async _performCopy(): Promise<void> {
    if (this.disabled) return;
    const text = this.value || "";
    if (!text) {
      if (this.serverReveal) {
        this.dispatchEvent(new CustomEvent("nh-secret-copy-request", { bubbles: true }));
      }
      return;
    }
    await writeClipboardText(text);
    this._copyCount += 1;
    this._copyText = this._copyCount % 2 === 1 ? "Đã sao chép" : "Đã sao chép\u00A0";
    this._copyVisible = true;
    if (this._copyTimer) clearTimeout(this._copyTimer);
    this._copyTimer = setTimeout(() => {
      this._copyVisible = false;
      this._copyTimer = null;
    }, 2000);
    this.dispatchEvent(new CustomEvent("nh-secret-copy", { bubbles: true, detail: { label: this.label } }));
  }

  private _renderCopyControl(targetId: string) {
    if (!this.copyable) return nothing;
    return html`<span class="nh-masked-secret__copy-wrap">
      <button
        type="button"
        class=${`nh-masked-secret__btn nh-masked-secret__copy-btn ${this._copyVisible ? "nh-masked-secret__copy-btn--copied" : ""}`}
        command="--copy"
        commandfor=${targetId}
        ?disabled=${this.disabled}
        aria-label=${`Sao chép ${this.label}`}
        @click=${this._onCopyClick}
      >
        <span aria-hidden="true">${this._copyVisible ? icons.check(13) : icons.copy(13)}</span>
        <span>${this._copyVisible ? "Đã chép" : "Sao chép"}</span>
      </button>
      <span
        role="status"
        class=${`sr-only nh-masked-secret__copy-status ${this._copyVisible ? "nh-masked-secret__copy-status--visible" : ""}`}
      >${this._copyText}</span>
    </span>`;
  }

  render() {
    const targetId = `nh-ms-val-${this._uid}`;
    if (this.kind === "input") {
      return html`<div class="nh-masked-secret nh-masked-secret--input">
        <div class="nh-masked-secret__input-wrap">
          <input
            id=${targetId}
            class="nh-masked-secret__input"
            type=${this._revealed ? "text" : "password"}
            name=${ifDefined(this.name || undefined)}
            .value=${this.value}
            placeholder=${this.placeholder}
            aria-label=${this.label}
            ?disabled=${this.disabled}
            autocomplete="off"
            spellcheck="false"
            @input=${(e: Event) => {
              this.value = (e.target as HTMLInputElement).value;
              this.dispatchEvent(new CustomEvent("nh-input", { bubbles: true, detail: { value: this.value } }));
            }}
            @change=${(e: Event) => {
              this.value = (e.target as HTMLInputElement).value;
              this.dispatchEvent(new CustomEvent("nh-change", { bubbles: true, detail: { value: this.value } }));
            }}
          />
          <button
            type="button"
            class="nh-masked-secret__eye-in"
            ?disabled=${this.disabled}
            aria-label=${this._revealed ? `Ẩn ${this.label}` : `Hiện ${this.label}`}
            aria-pressed=${String(this._revealed)}
            @click=${this._onRevealClick}
          >
            ${this._revealed ? icons.eyeOff(14) : icons.eye(14)}
          </button>
        </div>
        ${this._renderCopyControl(targetId)}
      </div>`;
    }

    const displayVal = this._revealed && this.value
      ? this.value
      : maskSecretValue(this.value, this.masked);

    return html`<div class="nh-masked-secret">
      <span id=${targetId} class="sr-only">${this.value || ""}</span>
      <code class=${`nh-masked-secret__code ${this._revealed ? "nh-masked-secret__code--revealed" : ""}`}>
        ${displayVal}
      </code>
      <button
        type="button"
        class="nh-masked-secret__btn nh-masked-secret__toggle-btn"
        ?disabled=${this.disabled}
        aria-label=${this._revealed ? `Ẩn ${this.label}` : `Hiện ${this.label}`}
        aria-pressed=${String(this._revealed)}
        @click=${this._onRevealClick}
      >
        <span aria-hidden="true">${this._revealed ? icons.eyeOff(13) : icons.eye(13)}</span>
        <span>${this._revealed ? "Ẩn" : "Hiện"}</span>
      </button>
      ${this._renderCopyControl(targetId)}
      ${this.kind === "secret"
        ? html`<nh-dialog
            heading=${`Hiện ${this.label}?`}
            closedby="any"
            @nh-dialog-close=${() => { this._confirmOpen = false; }}
            .body=${html`<p class="nh-masked-secret__warn">
              Giá trị bí mật sẽ hiển thị rõ trên màn hình trong <strong>${this.revealSeconds} giây</strong> rồi tự động che lại. Hãy đảm bảo không chia sẻ màn hình lúc này.
            </p>`}
            .footer=${html`
              <nh-button variant="secondary" label="Hủy" @nh-click=${() => this._cancelReveal()}></nh-button>
              <nh-button variant="primary" label=${`Hiện ${this.revealSeconds} giây`} @nh-click=${() => this._confirmReveal()}></nh-button>
            `}
          ></nh-dialog>`
        : nothing}
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-masked-secret": NhMaskedSecret;
  }
}
