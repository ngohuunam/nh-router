import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { icons } from "../../../lib/icons";
import "../../common/button";
import "../../common/dialog";
import type { NhDialog } from "../../common/dialog";
import "../../common/popover";
import "../../common/segmented";
import type { NhSegmented } from "../../common/segmented";
import {
  PRESET_SCRIPTS,
  cloneErrorScript,
  validateErrorScriptMap,
  type ErrorClassKey,
  type ErrorPresetKey,
  type ErrorScriptStep,
  type NhErrorScriptDonor,
  type NhErrorScriptMap,
  type StepActionKey,
} from "./nh-error-script-dialog.types";
import { PRESET_OPTIONS, renderErrorClassRows, type ErrorScriptRowHandlers } from "./nh-error-script-dialog.views";

@customElement("nh-error-script-dialog")
export class NhErrorScriptDialog extends LitElement {
  @property({ type: Boolean }) open = false;
  @property({ type: String, attribute: "leg-id" }) legId = "";
  @property({ type: String, attribute: "provider-label" }) providerLabel = "";
  @property({ type: String, attribute: "model-id" }) modelId = "";
  @property({ type: String }) preset: ErrorPresetKey = "standard";
  @property({ attribute: false }) script: NhErrorScriptMap = {};
  @property({ attribute: false }) otherLegs: NhErrorScriptDonor[] = [];
  @property({ type: Boolean, attribute: "turn-limit-eligible" }) turnLimitEligible = false;

  @state() private _draftScript: NhErrorScriptMap = cloneErrorScript({});
  @state() private _draftPreset: ErrorPresetKey = "standard";
  @state() private _dirty = false;
  @state() private _pendingPreset: Exclude<ErrorPresetKey, "custom"> | null = null;

  protected createRenderRoot() {
    return this;
  }

  protected willUpdate(changed: PropertyValues<this>): void {
    const opening = changed.has("open") && this.open;
    if (opening || (!this.open && (changed.has("script") || changed.has("preset"))) || (this.open && changed.has("script") && !this._dirty)) {
      this._draftScript = cloneErrorScript(this.script);
      this._draftPreset = this.preset || "standard";
      this._dirty = false;
      this._pendingPreset = null;
    }
  }

  protected updated(changed: PropertyValues<this>): void {
    if (changed.has("open")) {
      const dlg = this.querySelector<NhDialog>("nh-dialog");
      if (!dlg) return;
      const syncOpen = () => {
        if (this.open) dlg.show();
        else dlg.close();
      };
      if (dlg.hasUpdated) syncOpen();
      else void dlg.updateComplete.then(syncOpen);
    }
  }

  private _close(): void {
    if (this.open) {
      this.open = false;
      this.dispatchEvent(new CustomEvent("close", { bubbles: true }));
      this.dispatchEvent(new CustomEvent("nh-close", { bubbles: true }));
    }
  }

  private _applyPreset(next: Exclude<ErrorPresetKey, "custom">, force = false): void {
    if (this._dirty && !force) {
      this._pendingPreset = next;
      const seg = this.querySelector<NhSegmented>("nh-segmented");
      if (seg) seg.value = this._draftPreset;
      return;
    }
    this._draftPreset = next;
    this._draftScript = cloneErrorScript(PRESET_SCRIPTS[next]);
    this._dirty = false;
    this._pendingPreset = null;
  }

  private _updateSteps(errClass: ErrorClassKey, updater: (steps: ErrorScriptStep[]) => ErrorScriptStep[]): void {
    const next = { ...this._draftScript };
    next[errClass] = updater([...(next[errClass] || [])]);
    this._draftScript = next;
    this._draftPreset = "custom";
    this._dirty = true;
  }

  private readonly _handlers: ErrorScriptRowHandlers = {
    onAddStep: (errClass: ErrorClassKey, action: StepActionKey) => {
      if (errClass === "turn_limit") {
        if ((action !== "next_leg" && action !== "stop") || (action === "stop" && !this.turnLimitEligible)) return;
        this._updateSteps("turn_limit", () => [{ action }]);
        return;
      }
      const step: ErrorScriptStep =
        action === "retry" ? { action, times: 1 } : action === "cooldown_key" ? { action, seconds: 15 } : { action };
      this._updateSteps(errClass, (s) => [...s, step]);
    },
    onMoveStep: (errClass: ErrorClassKey, idx: number, delta: -1 | 1) => {
      this._updateSteps(errClass, (steps) => {
        const target = idx + delta;
        if (target < 0 || target >= steps.length) return steps;
        const copy = [...steps];
        [copy[idx], copy[target]] = [copy[target], copy[idx]];
        return copy;
      });
    },
    onRemoveStep: (errClass: ErrorClassKey, idx: number) => {
      this._updateSteps(errClass, (steps) => steps.filter((_, i) => i !== idx));
    },
    onSetParam: (errClass: ErrorClassKey, idx: number, key: "times" | "seconds", val: number) => {
      const clamped = Math.max(1, Math.min(key === "times" ? 5 : 3600, Math.round(val || 1)));
      this._updateSteps(errClass, (steps) => steps.map((st, i) => (i === idx ? { ...st, [key]: clamped } : st)));
    },
    onSetTurnLimitAction: (action: "next_leg" | "stop") => {
      if (action === "stop" && !this.turnLimitEligible) return;
      this._updateSteps("turn_limit", () => [{ action }]);
    },
  };

  private _copyFromDonor(donorId: string): void {
    const donor = this.otherLegs.find((d) => d.legId === donorId);
    if (!donor) return;
    this._draftScript = cloneErrorScript(donor.script);
    this._draftPreset = donor.preset || "custom";
    this._dirty = true;
    this._pendingPreset = null;
  }

  private _save(): void {
    const { errors } = validateErrorScriptMap(this._draftScript, this.turnLimitEligible);
    if (errors.length > 0) return;
    const detail = { legId: this.legId, preset: this._draftPreset, script: cloneErrorScript(this._draftScript) };
    this.dispatchEvent(new CustomEvent("save-script", { bubbles: true, detail }));
    this.dispatchEvent(new CustomEvent("nh-save-script", { bubbles: true, detail }));
    this._close();
  }

  render() {
    const validation = validateErrorScriptMap(this._draftScript, this.turnLimitEligible);
    const body = html`<div>
      <p class="nh-esd__subtitle">
        Kịch bản xử lý lỗi áp dụng riêng cho leg <strong>${this.legId || "—"}</strong>${this.providerLabel ? ` (${this.providerLabel}${this.modelId ? ` · ${this.modelId}` : ""})` : ""}.
      </p>
      <div class="nh-esd__toolbar">
        <nh-segmented
          size="sm"
          label="Chọn preset kịch bản lỗi"
          allow-unmatched
          .options=${PRESET_OPTIONS}
          .value=${this._draftPreset}
          .hint=${this._draftPreset === "custom" ? "Đang tùy chỉnh thủ công" : ""}
          @nh-change=${(e: CustomEvent<{ value: string }>) => this._applyPreset(e.detail.value as Exclude<ErrorPresetKey, "custom">)}
        ></nh-segmented>
        ${this.otherLegs.length > 0
          ? html`<nh-popover
              mode="dropdown"
              trigger-label="Sao chép từ leg khác"
              trigger-size="sm"
              .items=${this.otherLegs.map((d) => ({ id: d.legId, label: d.legId, description: d.label }))}
              @nh-popover-select=${(e: CustomEvent<{ id: string }>) => this._copyFromDonor(e.detail.id)}
            ></nh-popover>`
          : nothing}
      </div>
      ${this._pendingPreset
        ? html`<div class="nh-esd__confirm-preset" role="status">
            <span>Ghi đè các chỉnh sửa thủ công bằng preset "${this._pendingPreset}"?</span>
            <div style="display:flex;gap:0.375rem">
              <nh-button size="sm" variant="secondary" label="Giữ lại" @nh-click=${() => (this._pendingPreset = null)}></nh-button>
              <nh-button size="sm" variant="primary" label="Áp dụng preset" @nh-click=${() => this._pendingPreset && this._applyPreset(this._pendingPreset, true)}></nh-button>
            </div>
          </div>`
        : nothing}
      ${renderErrorClassRows(this._draftScript, this._handlers, this.turnLimitEligible)}
      <div class="nh-esd__validation ${validation.errors.length === 0 ? "nh-esd__validation--ok" : "nh-esd__validation--err"}" role="status">
        <span aria-hidden="true">${validation.errors.length === 0 ? icons.check(15) : icons.alertTriangle(15)}</span>
        <span>${validation.errors.length === 0
          ? validation.warnings[0] || "Hợp lệ — tất cả 7 lớp lỗi đều kết thúc bằng Leg kế hoặc Dừng."
          : validation.errors.join(" ")}</span>
      </div>
    </div>`;

    const footer = html`
      <span class="nh-esd__footer-note">Hiệu lực sau khi bấm Áp dụng ở Studio</span>
      <nh-button variant="secondary" label="Hủy bỏ" @nh-click=${() => this._close()}></nh-button>
      <nh-button variant="primary" label="Lưu kịch bản" ?disabled=${validation.errors.length > 0} @nh-click=${() => this._save()}></nh-button>
    `;

    return html`<div class="nh-esd">
      <nh-dialog
        size="wide"
        closedby="none"
        heading=${`Kịch bản xử lý lỗi — ${this.legId || "Leg"}`}
        .body=${body}
        .footer=${footer}
        @nh-dialog-close=${() => this._close()}
      ></nh-dialog>
    </div>`;
  }
}

declare global { interface HTMLElementTagNameMap { "nh-error-script-dialog": NhErrorScriptDialog; } }
