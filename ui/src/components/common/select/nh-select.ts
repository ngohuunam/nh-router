import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { icons } from "../../../lib/icons";
import "../badge";

export interface NhSelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

let selectIdSeq = 0;

@customElement("nh-select")
export class NhSelect extends LitElement {
  @property({ type: String }) label = "";
  @property({ type: String }) name = "";
  @property({ type: String }) value = "";
  @property({ attribute: false }) options: NhSelectOption[] = [];
  @property({ type: String, attribute: "empty-label" }) emptyLabel = "";
  @property({ type: String }) placeholder = "";
  @property({ type: String }) size: "md" | "sm" = "md";
  @property({ type: Boolean }) required = false;
  @property({ type: Boolean, attribute: "required-badge" }) requiredBadge = false;
  @property({ type: Boolean }) disabled = false;
  @property({ type: String }) hint = "";
  @property({ type: String }) error = "";
  @property({ type: String, attribute: "aria-label" }) ariaLabel = "";
  @property({ type: String, attribute: "field-id" }) fieldId = "";

  @state() private _nativeUserInvalid = false;
  @state() private _nativeErrorMsg = "";
  private _hasInteracted = false;
  private _hasBlurred = false;
  private _invalidFired = false;
  private readonly _autoId = `nh-sel-${++selectIdSeq}`;

  protected createRenderRoot() {
    return this;
  }

  private get _controlId(): string {
    return this.fieldId || this._autoId;
  }

  private _checkUserInvalid(el: HTMLSelectElement): boolean {
    try {
      if (el.matches(":user-invalid")) return true;
    } catch {
      // jsdom fallback
    }
    return (this._invalidFired || (this._hasInteracted && this._hasBlurred)) && !el.validity.valid;
  }

  private _syncValidity(el: HTMLSelectElement): void {
    const invalid = this._checkUserInvalid(el);
    this._nativeUserInvalid = invalid;
    this._nativeErrorMsg = invalid ? el.validationMessage || "Vui lòng chọn một mục" : "";
    if (invalid) {
      const announcer = document.querySelector<HTMLElement>("[data-nh-form-announcer]");
      if (announcer) announcer.textContent = `${this.label || this.ariaLabel || "Lựa chọn"}: ${this.error || this._nativeErrorMsg}`;
    }
  }

  private _onChange = (e: Event): void => {
    const el = e.target as HTMLSelectElement;
    this._hasInteracted = true;
    this.value = el.value;
    this._syncValidity(el);
    const opt = this.options.find((o) => o.value === this.value) ?? null;
    this.dispatchEvent(
      new CustomEvent("nh-change", {
        bubbles: true,
        detail: { value: this.value, option: opt, originalEvent: e },
      }),
    );
  };

  private _onBlur = (e: FocusEvent): void => {
    this._hasBlurred = true;
    this._syncValidity(e.target as HTMLSelectElement);
  };

  private _onInvalid = (e: Event): void => {
    this._invalidFired = true;
    this._hasInteracted = true;
    this._hasBlurred = true;
    this._syncValidity(e.target as HTMLSelectElement);
  };

  protected updated(): void {
    const sel = this.querySelector<HTMLSelectElement>("select");
    if (sel && sel.value !== this.value) sel.value = this.value;
  }

  render() {
    const id = this._controlId;
    const hintId = `${id}-hint`;
    const errorId = `${id}-error`;
    const isInvalid = Boolean(this.error) || this._nativeUserInvalid;
    const errorText = this.error || this._nativeErrorMsg;
    const describedBy = [this.hint ? hintId : "", isInvalid ? errorId : ""].filter(Boolean).join(" ") || undefined;
    const cls = [
      "nh-select__control",
      this.value === "" ? "nh-select__control--empty" : "",
      isInvalid ? "nh-select__control--invalid" : "",
    ].filter(Boolean).join(" ");

    return html`<div class="nh-select ${this.size === "sm" ? "nh-select--sm" : ""}">
      ${this.label
        ? html`<div class="nh-select__label-row">
            <label class="nh-select__label" for=${id}>${this.label}</label>
            ${this.requiredBadge ? html`<nh-badge variant="error" size="xs" label="bắt buộc"></nh-badge>` : nothing}
          </div>`
        : nothing}
      <div class="nh-select__wrap">
        <select
          id=${id}
          class=${cls}
          name=${ifDefined(this.name || undefined)}
          aria-label=${ifDefined(!this.label && this.ariaLabel ? this.ariaLabel : undefined)}
          aria-invalid=${isInvalid ? "true" : "false"}
          aria-describedby=${ifDefined(describedBy)}
          data-error=${errorId}
          ?required=${this.required}
          ?disabled=${this.disabled}
          .value=${this.value}
          @change=${this._onChange}
          @blur=${this._onBlur}
          @invalid=${this._onInvalid}
        >
          ${this.placeholder
            ? html`<option value="" disabled ?selected=${this.value === ""}>${this.placeholder}</option>`
            : nothing}
          ${this.emptyLabel
            ? html`<option value="" ?selected=${this.value === ""}>${this.emptyLabel}</option>`
            : nothing}
          ${this.options.map(
            (opt) => html`<option value=${opt.value} ?disabled=${Boolean(opt.disabled)} ?selected=${this.value === opt.value}>${opt.label}</option>`,
          )}
        </select>
        <span class="nh-select__chevron" aria-hidden="true">${icons.chevronDown(14)}</span>
      </div>
      ${this.hint ? html`<span id=${hintId} class="nh-select__hint">${this.hint}</span>` : nothing}
      <span id=${errorId} class="nh-select__error" ?hidden=${!isInvalid}>
        <span aria-hidden="true">${icons.alertTriangle(12)}</span>
        <span>${errorText}</span>
      </span>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-select": NhSelect;
  }
}
