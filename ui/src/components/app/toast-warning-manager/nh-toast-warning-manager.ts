import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, state } from "lit/decorators.js";
import "../../common/button";
import "../../common/dialog";
import { icons } from "../../../lib/icons";
import { getActiveUserId } from "../../../lib/ui-state";
import {
  countDisabledWarnings,
  listWarningGroups,
  setAllWarningsEnabled,
  setWarningGroupEnabled,
  setWarningItemEnabled,
  type ToastWarningGroup,
  type ToastWarningItem,
} from "../../../lib/toast-warning-prefs";
import "./nh-toast-warning-manager.styles";

/**
 * Hộp thoại quản lý cảnh báo toast đã gặp.
 * Tuỳ chọn lưu theo từng user trên chính trình duyệt này.
 */
@customElement("nh-toast-warning-manager")
export class NhToastWarningManager extends LitElement {
  @state() private _groups: ToastWarningGroup[] = [];
  @state() private _expanded = new Set<string>();
  @state() private _status = "";
  @state() private _userId = getActiveUserId();

  private _open = false;

  protected createRenderRoot() {
    return this;
  }

  /** Mở hộp thoại sau khi nạp tuỳ chọn của user hiện tại. */
  async openForUser(userId: string = getActiveUserId()): Promise<void> {
    this._userId = userId;
    this._groups = listWarningGroups(userId);
    this._expanded = new Set();
    this._status = "";
    this._open = true;
    await this.updateComplete;

    const dialog = this.querySelector<HTMLElement & {
      show: () => void;
      updateComplete: Promise<boolean>;
    }>("#nh-warning-dlg");
    if (!dialog) return;
    await dialog.updateComplete;
    if (this._open) dialog.show();
  }

  close(): void {
    this.querySelector<HTMLElement & { close: () => void }>("#nh-warning-dlg")?.close();
  }

  private _onDialogClose = (): void => {
    this._open = false;
  };

  private _totalWarnings(): number {
    return this._groups.reduce((total, group) => total + group.items.length, 0);
  }

  private _refresh(status: string): void {
    this._groups = listWarningGroups(this._userId);
    this._status = status;
  }

  private _toggleExpanded(groupKey: string): void {
    const next = new Set(this._expanded);
    if (next.has(groupKey)) next.delete(groupKey);
    else next.add(groupKey);
    this._expanded = next;
  }

  private _onGroupChange(group: ToastWarningGroup, event: Event): void {
    const enabled = (event.currentTarget as HTMLInputElement).checked;
    setWarningGroupEnabled(group.key, enabled, this._userId);
    this._refresh(enabled ? `Đã bật nhóm: ${group.label}` : `Đã tắt nhóm: ${group.label}`);
  }

  private _onItemChange(item: ToastWarningItem, event: Event): void {
    const enabled = (event.currentTarget as HTMLInputElement).checked;
    setWarningItemEnabled(item.key, enabled, this._userId);
    this._refresh(enabled ? `Đã bật cảnh báo: ${item.text}` : `Đã tắt cảnh báo: ${item.text}`);
  }

  private _setAll(enabled: boolean): void {
    setAllWarningsEnabled(enabled, this._userId);
    this._refresh(enabled ? "Đã bật tất cả cảnh báo." : "Đã tắt tất cả cảnh báo.");
  }

  private _renderGroup(group: ToastWarningGroup): TemplateResult {
    const expanded = this._expanded.has(group.key);
    const listId = `nh-wmg-items-${group.key}`;
    const itemDisabled = new Set(group.disabledItemKeys);
    const itemCount = group.items.length;

    return html`
      <fieldset class="nh-wmg__group" data-warning-group=${group.key}>
        <legend class="sr-only">Nhóm cảnh báo: ${group.label}</legend>
        <div class="nh-wmg__group-head">
          <label class="nh-wmg__toggle">
            <input
              type="checkbox"
              role="switch"
              data-warning-group-toggle=${group.key}
              .checked=${group.enabled}
              .indeterminate=${group.indeterminate}
              @change=${(event: Event) => this._onGroupChange(group, event)}
            />
            <span class="nh-wmg__label">${group.label}</span>
          </label>
          <button
            type="button"
            class="nh-wmg__expand"
            data-warning-expand=${group.key}
            aria-expanded=${expanded ? "true" : "false"}
            aria-controls=${listId}
            @click=${() => this._toggleExpanded(group.key)}
          >
            <span>${itemCount} cảnh báo</span>
            <span class="nh-wmg__chevron" aria-hidden="true">${icons.chevronDown(14)}</span>
          </button>
        </div>
        <ul class="nh-wmg__items" id=${listId} ?hidden=${!expanded}>
          ${group.items.map((item) => html`
            <li>
              <label class="nh-wmg__item">
                <input
                  type="checkbox"
                  data-warning-item-toggle=${item.key}
                  .checked=${!itemDisabled.has(item.key)}
                  ?disabled=${!group.enabled}
                  @change=${(event: Event) => this._onItemChange(item, event)}
                />
                <span>${item.text}</span>
              </label>
            </li>
          `)}
        </ul>
        ${group.indeterminate
          ? html`<p class="nh-wmg__partial">Một số dòng trong nhóm đang tắt. Bật nhóm để bật lại tất cả.</p>`
          : nothing}
      </fieldset>
    `;
  }

  private _renderBody(): TemplateResult {
    const total = this._totalWarnings();
    const disabled = countDisabledWarnings(this._userId);

    return html`
      <div class="nh-wmg">
        <p class="nh-wmg__intro">
          Cảnh báo đã gặp được ghi nhận <strong>trên trình duyệt này, theo user hiện tại</strong>.
          Tắt cảnh báo chỉ ẩn toast về sau; không thay đổi cấu hình định tuyến thật.
        </p>
        <p class="nh-wmg__summary">
          ${total === 0
            ? "Chưa có cảnh báo nào được ghi nhận."
            : html`Đã ghi nhận <strong>${total}</strong> cảnh báo · <strong>${disabled}</strong> đang tắt.`}
        </p>
        <p class="nh-wmg__status" role="status" aria-live="polite">${this._status}</p>
        ${total === 0
          ? html`<div class="nh-wmg__empty">Chưa gặp cảnh báo nào. Khi toast cảnh báo xuất hiện, nó sẽ được thêm vào đây để bạn bật hoặc tắt.</div>`
          : html`<div class="nh-wmg__list">${this._groups.map((group) => this._renderGroup(group))}</div>`}
      </div>
    `;
  }

  private _renderFooter(): TemplateResult {
    const total = this._totalWarnings();
    return html`
      <nh-button
        variant="ghost"
        size="sm"
        label="Bật tất cả"
        data-warning-action="enable-all"
        ?disabled=${total === 0}
        @nh-click=${() => this._setAll(true)}
      ></nh-button>
      <nh-button
        variant="ghost"
        size="sm"
        label="Tắt tất cả"
        data-warning-action="disable-all"
        ?disabled=${total === 0}
        @nh-click=${() => this._setAll(false)}
      ></nh-button>
      <nh-button
        variant="secondary"
        size="sm"
        label="Đóng"
        @nh-click=${() => this.close()}
      ></nh-button>
    `;
  }

  render(): TemplateResult {
    return html`
      <nh-dialog
        id="nh-warning-dlg"
        heading="Quản lý cảnh báo"
        size="wide"
        closedby="closerequest"
        .body=${this._renderBody()}
        .footer=${this._renderFooter()}
        @nh-dialog-close=${this._onDialogClose}
      ></nh-dialog>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-toast-warning-manager": NhToastWarningManager;
  }
}
