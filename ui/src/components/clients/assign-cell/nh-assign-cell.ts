import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import "../../common/select";
import type { NhSelectOption } from "../../common/select";

@customElement("nh-assign-cell")
export class NhAssignCell extends LitElement {
  @property({ type: String, attribute: "client-id" }) clientId = "";
  @property({ type: String, attribute: "client-name" }) clientName = "";
  @property({ type: String, attribute: "request-type" }) requestType = "TEXT_TOOL";
  @property({ type: String }) value = "";
  @property({ attribute: false }) options: NhSelectOption[] = [];
  @property({ type: Boolean }) required = false;
  @property({ type: Boolean }) changed = false;
  @property({ type: Boolean }) disabled = false;

  protected createRenderRoot() {
    return this;
  }

  private get _isRequired(): boolean {
    return this.required || this.requestType === "TEXT_TOOL";
  }

  private _onSelectChange(nextValue: string): void {
    this.value = nextValue;
    this.dispatchEvent(
      new CustomEvent("nh-assign-change", {
        bubbles: true,
        detail: {
          clientId: this.clientId,
          clientName: this.clientName,
          requestType: this.requestType,
          templateId: nextValue,
          changed: true,
        },
      }),
    );
  }

  render() {
    const req = this._isRequired;
    const aria = `${this.requestType} của ${this.clientName || "client"}`;
    const filteredOptions = req
      ? this.options.filter((o) => o.value !== "")
      : this.options;

    return html`<div class="nh-assign-cell">
      <nh-select
        class="nh-assign-cell__select"
        size="sm"
        aria-label=${aria}
        .value=${this.value}
        .options=${filteredOptions}
        empty-label=${req ? "" : "— chưa nối"}
        ?required=${req}
        ?disabled=${this.disabled}
        @nh-change=${(e: CustomEvent<{ value: string }>) => this._onSelectChange(e.detail.value)}
      ></nh-select>
      ${this.changed
        ? html`<span class="nh-assign-cell__changed-dot" title="Đã sửa trên bản nháp" aria-label="Đã sửa trên bản nháp"></span>`
        : nothing}
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-assign-cell": NhAssignCell;
  }
}
