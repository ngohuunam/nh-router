import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import "../badge";

export type NhFormFieldKind = "input" | "textarea" | "switch" | "checkbox";
export type NhFormFieldInputType = "text" | "number" | "url" | "password" | "email" | "search";

let nextFieldId = 0;
let announceTimer: ReturnType<typeof setTimeout> | null = null;
let lastAnnouncedEl: Element | null = null;

function getSharedAnnouncer(): HTMLElement | null {
  if (typeof document === "undefined") return null;
  let el = document.querySelector<HTMLElement>("[data-nh-form-announcer]");
  if (!el) {
    el = document.createElement("div");
    el.setAttribute("aria-live", "polite");
    el.setAttribute("data-nh-form-announcer", "");
    el.className = "nh-form-field-sr-only";
    document.body.appendChild(el);
  }
  return el;
}

function scheduleAnnouncement(target: Element, label: string, message: string) {
  const announcer = getSharedAnnouncer();
  if (!announcer) return;
  if (announceTimer !== null) clearTimeout(announceTimer);
  announcer.textContent = "";
  lastAnnouncedEl = target;
  announceTimer = setTimeout(() => {
    announcer.textContent = label ? `${label}: ${message}` : message;
  }, 500);
}

function clearAnnouncement(target: Element) {
  if (lastAnnouncedEl !== target) return;
  lastAnnouncedEl = null;
  if (announceTimer !== null) {
    clearTimeout(announceTimer);
    announceTimer = null;
  }
  const announcer = getSharedAnnouncer();
  if (announcer) announcer.textContent = "";
}

const errorIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/></svg>`;

@customElement("nh-form-field")
export class NhFormField extends LitElement {
  @property({ type: String }) kind: NhFormFieldKind = "input";
  @property({ type: String }) type: NhFormFieldInputType = "text";
  @property({ type: String }) label = "";
  @property({ type: String }) name = "";
  @property({ type: String }) value = "";
  @property({ type: Boolean }) checked = false;
  @property({ type: String }) placeholder = "";
  @property({ type: String }) hint = "";
  @property({ type: String }) error = "";
  @property({ type: Boolean }) required = false;
  @property({ type: Boolean, attribute: "required-badge" }) requiredBadge = false;
  @property({ type: Boolean }) disabled = false;
  @property({ type: Boolean }) readonly = false;
  @property({ type: String }) pattern = "";
  @property({ type: Number }) rows = 3;
  @property({ type: Boolean }) monospace = false;
  @property({ type: Boolean, attribute: "disable-autocorrect" }) disableAutocorrect = false;
  @property({ type: String, attribute: "field-id" }) fieldId = "";

  @state() private _nativeUserInvalid = false;
  @state() private _nativeErrorMsg = "";
  private _hasInteracted = false;
  private _hasBlurred = false;
  private _invalidFired = false;
  private readonly _autoId = `nh-ff-${++nextFieldId}`;

  protected createRenderRoot() {
    return this;
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    const el = this.querySelector("input, textarea");
    if (el) clearAnnouncement(el);
  }

  private get _controlId(): string {
    return this.fieldId || this._autoId;
  }

  private _checkUserInvalid(el: HTMLInputElement | HTMLTextAreaElement): boolean {
    try {
      if (el.matches(":user-invalid")) return true;
    } catch {
      // Fallback for engines/jsdom without :user-invalid
    }
    return (this._invalidFired || (this._hasInteracted && this._hasBlurred)) && !el.validity.valid;
  }

  private _syncValidity(el: HTMLInputElement | HTMLTextAreaElement, announce = false) {
    const invalid = this._checkUserInvalid(el);
    this._nativeUserInvalid = invalid;
    this._nativeErrorMsg = invalid ? el.validationMessage || "Giá trị không hợp lệ" : "";
    if (invalid && announce) {
      scheduleAnnouncement(el, this.label, this.error || this._nativeErrorMsg);
    } else if (!invalid && !this.error) {
      clearAnnouncement(el);
    }
  }

  private _handleInput(event: Event) {
    const el = event.target as HTMLInputElement | HTMLTextAreaElement;
    this._hasInteracted = true;
    this.value = el.value;
    this._syncValidity(el, false);
    this.dispatchEvent(
      new CustomEvent("nh-input", {
        bubbles: true,
        detail: { value: this.value, originalEvent: event },
      })
    );
  }

  private _handleChange(event: Event) {
    const el = event.target as HTMLInputElement | HTMLTextAreaElement;
    this._hasInteracted = true;
    if (this.kind === "switch" || this.kind === "checkbox") {
      this.checked = (el as HTMLInputElement).checked;
    } else {
      this.value = el.value;
    }
    this._syncValidity(el, true);
    this.dispatchEvent(
      new CustomEvent("nh-change", {
        bubbles: true,
        detail: {
          value: this.value,
          checked: this.checked,
          valid: el.validity.valid,
          originalEvent: event,
        },
      })
    );
  }

  private _handleBlur(event: FocusEvent) {
    const el = event.target as HTMLInputElement | HTMLTextAreaElement;
    this._hasBlurred = true;
    this._syncValidity(el, true);
  }

  private _handleInvalid(event: Event) {
    const el = event.target as HTMLInputElement | HTMLTextAreaElement;
    this._invalidFired = true;
    this._hasInteracted = true;
    this._hasBlurred = true;
    this._syncValidity(el, false);
  }

  private _renderToggle(controlId: string, errorId: string, describedBy: string | undefined, isInvalid: boolean) {
    const isSwitch = this.kind === "switch";
    const nativeSwitch = typeof HTMLInputElement !== "undefined" && "switch" in HTMLInputElement.prototype;
    const cls = isSwitch
      ? `nh-form-field__switch${nativeSwitch ? "" : " nh-form-field__switch--fallback"}`
      : "nh-form-field__check";

    return html`<label
      class=${`nh-form-field__toggle-label${this.disabled ? " nh-form-field__toggle-label--disabled" : ""}`}
      for=${controlId}
    >
      <input
        id=${controlId}
        class=${cls}
        type="checkbox"
        ?switch=${isSwitch}
        role=${ifDefined(isSwitch && !nativeSwitch ? "switch" : undefined)}
        name=${ifDefined(this.name || undefined)}
        .checked=${this.checked}
        ?required=${this.required}
        ?disabled=${this.disabled}
        aria-invalid=${isInvalid ? "true" : "false"}
        aria-describedby=${ifDefined(describedBy)}
        data-error=${errorId}
        @change=${this._handleChange}
        @blur=${this._handleBlur}
        @invalid=${this._handleInvalid}
      />
      <span>${this.label}</span>
      ${this.requiredBadge
        ? html`<nh-badge variant="error" size="xs" label="bắt buộc"></nh-badge>`
        : nothing}
    </label>`;
  }

  render() {
    const controlId = this._controlId;
    const hintId = `${controlId}-hint`;
    const errorId = `${controlId}-error`;
    const isInvalid = Boolean(this.error) || this._nativeUserInvalid;
    const errorText = this.error || this._nativeErrorMsg;
    const describedBy =
      [this.hint ? hintId : "", isInvalid ? errorId : ""].filter(Boolean).join(" ") || undefined;
    const noAutocorrect = this.disableAutocorrect || this.type === "url" || this.monospace;

    if (this.kind === "switch" || this.kind === "checkbox") {
      return html`<div class="nh-form-field">
        ${this._renderToggle(controlId, errorId, describedBy, isInvalid)}
        ${this.hint ? html`<span id=${hintId} class="nh-form-field__hint">${this.hint}</span>` : nothing}
        <span id=${errorId} class="nh-form-field__error" ?hidden=${!isInvalid}>
          <span class="nh-form-field__error-icon" aria-hidden="true">${errorIcon}</span>
          <span>${errorText}</span>
        </span>
      </div>`;
    }

    const controlCls = [
      "nh-form-field__control",
      this.monospace ? "nh-form-field__control--mono" : "",
      isInvalid ? "nh-form-field__control--invalid" : "",
    ]
      .filter(Boolean)
      .join(" ");

    return html`<div class="nh-form-field">
      ${this.label
        ? html`<div class="nh-form-field__label-row">
            <label class="nh-form-field__label" for=${controlId}>${this.label}</label>
            ${this.requiredBadge
              ? html`<nh-badge variant="error" size="xs" label="bắt buộc"></nh-badge>`
              : nothing}
          </div>`
        : nothing}
      ${this.kind === "textarea"
        ? html`<textarea
            id=${controlId}
            class=${controlCls}
            name=${ifDefined(this.name || undefined)}
            rows=${this.rows}
            placeholder=${ifDefined(this.placeholder || undefined)}
            .value=${this.value}
            ?required=${this.required}
            ?disabled=${this.disabled}
            ?readonly=${this.readonly}
            autocorrect=${ifDefined(noAutocorrect ? "off" : undefined)}
            autocapitalize=${ifDefined(noAutocorrect ? "none" : undefined)}
            spellcheck=${ifDefined(noAutocorrect ? "false" : undefined)}
            aria-invalid=${isInvalid ? "true" : "false"}
            aria-describedby=${ifDefined(describedBy)}
            data-error=${errorId}
            @input=${this._handleInput}
            @change=${this._handleChange}
            @blur=${this._handleBlur}
            @invalid=${this._handleInvalid}
          ></textarea>`
        : html`<input
            id=${controlId}
            class=${controlCls}
            type=${this.type}
            name=${ifDefined(this.name || undefined)}
            placeholder=${ifDefined(this.placeholder || undefined)}
            pattern=${ifDefined(this.pattern || undefined)}
            .value=${this.value}
            ?required=${this.required}
            ?disabled=${this.disabled}
            ?readonly=${this.readonly}
            autocorrect=${ifDefined(noAutocorrect ? "off" : undefined)}
            autocapitalize=${ifDefined(noAutocorrect ? "none" : undefined)}
            spellcheck=${ifDefined(noAutocorrect ? "false" : undefined)}
            aria-invalid=${isInvalid ? "true" : "false"}
            aria-describedby=${ifDefined(describedBy)}
            data-error=${errorId}
            @input=${this._handleInput}
            @change=${this._handleChange}
            @blur=${this._handleBlur}
            @invalid=${this._handleInvalid}
          />`}
      ${this.hint ? html`<span id=${hintId} class="nh-form-field__hint">${this.hint}</span>` : nothing}
      <span id=${errorId} class="nh-form-field__error" ?hidden=${!isInvalid}>
        <span class="nh-form-field__error-icon" aria-hidden="true">${errorIcon}</span>
        <span>${errorText}</span>
      </span>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-form-field": NhFormField;
  }
}
