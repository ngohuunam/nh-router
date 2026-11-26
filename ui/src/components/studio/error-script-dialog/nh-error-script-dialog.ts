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
  renderCustomRulesSection,
  renderMultiLegApplyStrip,
  renderRuleTesterDrawer,
  type CustomRulesHandlers,
} from "./nh-error-script-dialog.custom";
import { parseStatusCodesText, simulateErrorRuleMatch } from "./nh-error-script-dialog.matcher";
import {
  CUSTOM_RULE_TEMPLATES,
  PRESET_SCRIPTS,
  cloneErrorScript,
  validateErrorScriptMap,
  type CustomErrorRule,
  type ErrorPresetKey,
  type ErrorScriptStep,
  type NhErrorScriptDonor,
  type NhErrorScriptMap,
  type StepActionKey,
  type StepBackoffMode,
} from "./nh-error-script-dialog.types";
import { PRESET_OPTIONS, renderErrorClassRows } from "./nh-error-script-dialog.views";

@customElement("nh-error-script-dialog")
export class NhErrorScriptDialog extends LitElement {
  @property({ type: Boolean }) open = false;
  @property({ type: String, attribute: "leg-id" }) legId = "";
  @property({ type: String, attribute: "provider-id" }) providerId = "";
  @property({ type: String, attribute: "provider-label" }) providerLabel = "";
  @property({ type: String, attribute: "model-id" }) modelId = "";
  @property({ type: String }) preset: ErrorPresetKey = "standard";
  @property({ attribute: false }) script: NhErrorScriptMap = {};
  @property({ attribute: false }) otherLegs: NhErrorScriptDonor[] = [];
  @property({ type: Boolean, attribute: "turn-limit-eligible" }) turnLimitEligible = false;
  @property({ type: Number, attribute: "key-count" }) keyCount = 0;

  @state() private _draftScript: NhErrorScriptMap = cloneErrorScript({});
  @state() private _draftPreset: ErrorPresetKey = "standard";
  @state() private _dirty = false;
  @state() private _pendingPreset: Exclude<ErrorPresetKey, "custom"> | null = null;
  @state() private _expandedRuleId = "";
  @state() private _activeParamKey = "";
  @state() private _statusErrors: Record<string, string> = {};
  @state() private _statusDraftText: Record<string, string> = {};
  @state() private _testerOpen = false;
  @state() private _testStatus = 429;
  @state() private _testRetryAfter = "";
  @state() private _testFailureCount = 1;
  @state() private _testBody = "";
  @state() private _applyOpen = false;
  @state() private _targetLegIds: string[] = [];

  private _ruleCounter = 0;

  protected createRenderRoot() {
    return this;
  }

  protected willUpdate(changed: PropertyValues<this>): void {
    const opening = changed.has("open") && this.open;
    if (opening || (!this.open && (changed.has("script") || changed.has("preset"))) || (this.open && changed.has("script") && !this._dirty)) {
      this._draftScript = cloneErrorScript(this.script);
      this._draftPreset = (this._draftScript.custom_rules?.length || this._draftScript.auto_lock_keys === false)
        ? "custom"
        : (this.preset || "standard");
      this._dirty = false;
      this._pendingPreset = null;
      this._expandedRuleId = "";
      this._activeParamKey = "";
      this._statusErrors = {};
      this._statusDraftText = {};
      if (opening) {
        this._targetLegIds = [];
        this._applyOpen = false;
      }
    }
  }

  protected updated(changed: PropertyValues<this>): void {
    if (changed.has("open")) {
      const dlg = this.querySelector<NhDialog>("nh-dialog");
      if (!dlg) return;
      const syncOpen = () => { if (this.open) dlg.show(); else dlg.close(); };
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
    this._expandedRuleId = "";
    this._activeParamKey = "";
    this._statusErrors = {};
    this._statusDraftText = {};
  }

  private _mutateDraft(mutator: (next: NhErrorScriptMap) => void): void {
    const next = cloneErrorScript(this._draftScript);
    if (Array.isArray(this._draftScript.custom_rules)) {
      next.custom_rules = this._draftScript.custom_rules.map((r) => ({ ...r, status_codes: [...r.status_codes], steps: r.steps.map((s) => ({ ...s })) }));
    }
    mutator(next);
    if (next.custom_rules && next.custom_rules.length === 0) delete next.custom_rules;
    this._draftScript = next;
    this._draftPreset = "custom";
    this._dirty = true;
  }

  private _updateTargetSteps(targetKey: string, updater: (steps: ErrorScriptStep[]) => ErrorScriptStep[]): void {
    this._mutateDraft((next) => {
      if (targetKey.startsWith("custom:")) {
        const rid = targetKey.slice(7);
        next.custom_rules = (next.custom_rules || []).map((r) => (r.id === rid ? { ...r, steps: updater([...(r.steps || [])]) } : r));
      } else {
        next[targetKey] = updater([...(next[targetKey] || [])]);
      }
    });
  }

  private readonly _handlers: CustomRulesHandlers = {
    onAddStep: (targetKey: string, action: StepActionKey) => {
      if (targetKey === "turn_limit") {
        if ((action !== "next_leg" && action !== "stop") || (action === "stop" && !this.turnLimitEligible)) return;
        this._updateTargetSteps("turn_limit", () => [{ action }]);
        return;
      }
      const step: ErrorScriptStep =
        action === "retry" ? { action, times: 1 } : action === "cooldown_key" ? { action, seconds: 15 } : { action };
      this._updateTargetSteps(targetKey, (s) => [...s, step]);
    },
    onMoveStep: (targetKey: string, idx: number, delta: -1 | 1) => {
      const target = idx + delta;
      let swapped = false;
      this._updateTargetSteps(targetKey, (steps) => {
        if (target < 0 || target >= steps.length) return steps;
        const copy = [...steps];
        [copy[idx], copy[target]] = [copy[target]!, copy[idx]!];
        swapped = true;
        return copy;
      });
      if (swapped) {
        const a = `${targetKey}:${idx}`;
        const b = `${targetKey}:${target}`;
        if (this._activeParamKey === a) this._activeParamKey = b;
        else if (this._activeParamKey === b) this._activeParamKey = a;
      }
    },
    onRemoveStep: (targetKey: string, idx: number) => {
      this._updateTargetSteps(targetKey, (steps) => steps.filter((_, i) => i !== idx));
      if (this._activeParamKey.startsWith(`${targetKey}:`)) this._activeParamKey = "";
    },
    onSetParam: (targetKey: string, idx: number, key: "times" | "seconds" | "delay_ms" | "after_failures", val: number) => {
      const limits: Record<typeof key, [number, number]> = {
        times: [1, 5], seconds: [1, 3600], delay_ms: [0, 30000], after_failures: [1, 20],
      };
      const [lo, hi] = limits[key];
      const clamped = Math.max(lo, Math.min(hi, Math.round(Number.isFinite(val) ? val : lo)));
      this._updateTargetSteps(targetKey, (steps) => steps.map((st, i) => {
        if (i !== idx) return st;
        const copy = { ...st, [key]: clamped };
        if (key === "delay_ms" && clamped <= 0) { delete copy.delay_ms; delete copy.backoff; }
        if (key === "after_failures" && clamped <= 1) delete copy.after_failures;
        return copy;
      }));
    },
    onSetStepFlag: (targetKey: string, idx: number, key: "backoff" | "respect_retry_after", val: StepBackoffMode | boolean) => {
      this._updateTargetSteps(targetKey, (steps) => steps.map((st, i) => {
        if (i !== idx) return st;
        const copy = { ...st };
        if (key === "backoff") {
          if (val === "exponential") {
            if ((copy.delay_ms ?? 0) <= 0) copy.delay_ms = 500;
            copy.backoff = "exponential";
          } else {
            delete copy.backoff;
          }
        } else if (key === "respect_retry_after") {
          if (val === true) copy.respect_retry_after = true;
          else delete copy.respect_retry_after;
        }
        return copy;
      }));
    },
    onToggleStepGear: (stepKey: string) => {
      this._activeParamKey = this._activeParamKey === stepKey ? "" : stepKey;
    },
    onSetTurnLimitAction: (action: "next_leg" | "stop") => {
      if (action === "stop" && !this.turnLimitEligible) return;
      this._updateTargetSteps("turn_limit", () => [{ action }]);
    },
    onAddCustomRule: (templateId?: string) => {
      this._ruleCounter += 1;
      const rid = `cr-${Date.now().toString(36)}-${this._ruleCounter}`;
      const tpl = templateId ? CUSTOM_RULE_TEMPLATES.find((t) => t.id === templateId)?.rule : undefined;
      const newRule: CustomErrorRule = tpl
        ? { id: rid, name: tpl.name, enabled: true, status_codes: [...tpl.status_codes], body_pattern: tpl.body_pattern, steps: tpl.steps.map((s) => ({ ...s })) }
        : { id: rid, name: `Kịch bản #${(this._draftScript.custom_rules?.length ?? 0) + 1}`, enabled: true, status_codes: [402], body_pattern: "", steps: [{ action: "next_leg" }] };
      this._mutateDraft((next) => {
        next.custom_rules = [...(next.custom_rules || []), newRule];
      });
      this._expandedRuleId = rid;
    },
    onToggleCustomRuleExpand: (ruleId: string) => {
      this._expandedRuleId = this._expandedRuleId === ruleId ? "" : ruleId;
    },
    onToggleCustomRuleEnabled: (ruleId: string, enabled: boolean) => {
      this._mutateDraft((next) => {
        next.custom_rules = (next.custom_rules || []).map((r) => (r.id === ruleId ? { ...r, enabled } : r));
      });
    },
    onMoveCustomRule: (idx: number, delta: -1 | 1) => {
      this._mutateDraft((next) => {
        const list = [...(next.custom_rules || [])];
        const target = idx + delta;
        if (target < 0 || target >= list.length) return;
        [list[idx], list[target]] = [list[target]!, list[idx]!];
        next.custom_rules = list;
      });
    },
    onRemoveCustomRule: (ruleId: string) => {
      this._mutateDraft((next) => {
        next.custom_rules = (next.custom_rules || []).filter((r) => r.id !== ruleId);
      });
      if (this._expandedRuleId === ruleId) this._expandedRuleId = "";
      if (this._activeParamKey.startsWith(`custom:${ruleId}:`)) this._activeParamKey = "";
      const { [ruleId]: _err, ...restErr } = this._statusErrors;
      const { [ruleId]: _txt, ...restTxt } = this._statusDraftText;
      this._statusErrors = restErr;
      this._statusDraftText = restTxt;
    },
    onUpdateCustomRuleField: (ruleId: string, field: "name" | "status_codes" | "body_pattern", rawValue: string) => {
      if (field === "status_codes") {
        const parsed = parseStatusCodesText(rawValue);
        this._statusErrors = { ...this._statusErrors, [ruleId]: parsed.error };
        if (parsed.error) {
          this._statusDraftText = { ...this._statusDraftText, [ruleId]: rawValue };
          return;
        }
        const { [ruleId]: _cleared, ...restDraft } = this._statusDraftText;
        this._statusDraftText = restDraft;
        this._mutateDraft((next) => {
          next.custom_rules = (next.custom_rules || []).map((r) => (r.id === ruleId ? { ...r, status_codes: parsed.codes } : r));
        });
        return;
      }
      this._mutateDraft((next) => {
        next.custom_rules = (next.custom_rules || []).map((r) => (r.id === ruleId ? { ...r, [field]: rawValue } : r));
      });
    },
  };

  private _effectiveTargetLegIds(): string[] {
    const wantsTurnStop = (this._draftScript.turn_limit || []).some((s) => s.action === "stop");
    if (!wantsTurnStop) return this._targetLegIds;
    return this._targetLegIds.filter((lid) => this.otherLegs.find((d) => d.legId === lid)?.turnLimitEligible !== false);
  }

  private _copyFromDonor(donorId: string): void {
    const donor = this.otherLegs.find((d) => d.legId === donorId);
    if (!donor) return;
    this._draftScript = cloneErrorScript(donor.script);
    this._draftPreset = donor.preset || "custom";
    this._dirty = true;
    this._pendingPreset = null;
    this._expandedRuleId = "";
    this._activeParamKey = "";
    this._statusErrors = {};
    this._statusDraftText = {};
  }

  private _save(): void {
    const { errors } = validateErrorScriptMap(this._draftScript, this.turnLimitEligible, this.keyCount);
    if (errors.length > 0 || Object.values(this._statusErrors).some(Boolean)) return;
    const detail = {
      legId: this.legId,
      preset: this._draftPreset,
      script: cloneErrorScript(this._draftScript),
      targetLegIds: this._effectiveTargetLegIds(),
    };
    this.dispatchEvent(new CustomEvent("save-script", { bubbles: true, detail }));
    this.dispatchEvent(new CustomEvent("nh-save-script", { bubbles: true, detail }));
    this._close();
  }

  render() {
    const validation = validateErrorScriptMap(this._draftScript, this.turnLimitEligible, this.keyCount);
    const hasStatusErr = Object.values(this._statusErrors).some(Boolean);
    const allErrors = [...validation.errors, ...Object.values(this._statusErrors).filter(Boolean)];
    const preview = this._testerOpen
      ? simulateErrorRuleMatch(this._draftScript, {
          statusCode: this._testStatus,
          bodyText: this._testBody,
          retryAfterSec: this._testRetryAfter.trim() ? Number(this._testRetryAfter) : null,
          failureCount: this._testFailureCount,
        })
      : null;
    const wantsTurnStop = (this._draftScript.turn_limit || []).some((s) => s.action === "stop");
    const customRules = Array.isArray(this._draftScript.custom_rules) ? this._draftScript.custom_rules : [];
    const autoLock = this._draftScript.auto_lock_keys !== false;

    const body = html`<div>
      <div class="nh-esd__top-meta">
        <p class="nh-esd__subtitle">
          Kịch bản xử lý lỗi cho leg <strong>${this.legId || "—"}</strong>${this.providerLabel ? ` (${this.providerLabel}${this.modelId ? ` · ${this.modelId}` : ""})` : ""}.
        </p>
        <label class="nh-esd__autolock-toggle" title="Tắt công tắc này để bỏ qua mọi bước Cooldown / Đánh dấu key chết trên Leg này">
          <input
            type="checkbox"
            aria-label="Tự động khóa key khi gặp lỗi"
            .checked=${autoLock}
            @change=${(e: Event) => this._mutateDraft((next) => {
              if ((e.target as HTMLInputElement).checked) delete next.auto_lock_keys;
              else next.auto_lock_keys = false;
            })}
          />
          <span>Tự động khóa key</span>
        </label>
      </div>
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
        <div class="nh-esd__toolbar-right">
          <button
            type="button"
            class="nh-esd__tool-btn ${this._testerOpen ? "nh-esd__tool-btn--active" : ""}"
            aria-expanded=${this._testerOpen ? "true" : "false"}
            @click=${() => { this._testerOpen = !this._testerOpen; }}
          >${icons.play(12)} <span>Thử nhanh</span></button>
      ${this.otherLegs.length > 0
            ? html`
                <nh-popover
                  mode="dropdown"
                  trigger-label="Sao chép từ leg khác"
                  trigger-size="sm"
                  .items=${this.otherLegs.map((d) => ({ id: d.legId, label: d.legId, description: d.label }))}
                  @nh-popover-select=${(e: CustomEvent<{ id: string }>) => this._copyFromDonor(e.detail.id)}
                ></nh-popover>
                <button
                  type="button"
                  class="nh-esd__tool-btn ${this._applyOpen || this._effectiveTargetLegIds().length > 0 ? "nh-esd__tool-btn--active" : ""}"
                  aria-expanded=${this._applyOpen ? "true" : "false"}
                  @click=${() => { this._applyOpen = !this._applyOpen; }}
                >${icons.copy(12)} <span>Áp dụng nhiều Leg${this._effectiveTargetLegIds().length > 0 ? ` (+${this._effectiveTargetLegIds().length})` : ""}</span></button>
              `
            : nothing}
        </div>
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
      ${this._testerOpen && preview
        ? renderRuleTesterDrawer({
            statusCode: this._testStatus,
            retryAfter: this._testRetryAfter,
            failureCount: this._testFailureCount,
            bodyText: this._testBody,
            preview,
            onStatusChange: (v) => { this._testStatus = v; },
            onRetryAfterChange: (v) => { this._testRetryAfter = v; },
            onFailureCountChange: (v) => { this._testFailureCount = v; },
            onBodyChange: (v) => { this._testBody = v; },
          })
        : nothing}
      ${this._applyOpen && this.otherLegs.length > 0
        ? renderMultiLegApplyStrip({
            otherLegs: this.otherLegs,
            currentProviderId: this.providerId,
            selectedIds: this._effectiveTargetLegIds(),
            requiresTurnLimitCeiling: wantsTurnStop,
            onToggleLeg: (lid, checked) => {
              this._targetLegIds = checked
                ? [...new Set([...this._targetLegIds, lid])]
                : this._targetLegIds.filter((x) => x !== lid);
            },
            onSelectGroup: (mode) => {
              const eligible = this.otherLegs.filter((d) => !wantsTurnStop || d.turnLimitEligible !== false);
              if (mode === "none") this._targetLegIds = [];
              else if (mode === "provider") this._targetLegIds = eligible.filter((d) => d.providerId === this.providerId).map((d) => d.legId);
              else this._targetLegIds = eligible.map((d) => d.legId);
            },
          })
        : nothing}
      ${renderCustomRulesSection(
        customRules, this._expandedRuleId, preview?.matchedKey || "",
        this._activeParamKey, this._statusErrors, this._statusDraftText, this._handlers,
      )}
      <div class="nh-esd__section-divider"><span>7 lớp lỗi mặc định (Fallback)</span></div>
      ${renderErrorClassRows(this._draftScript, this._handlers, this.turnLimitEligible, preview?.matchedKey || "", this._activeParamKey)}
      <div class="nh-esd__validation ${allErrors.length === 0 ? "nh-esd__validation--ok" : "nh-esd__validation--err"}" role="status">
        <span aria-hidden="true">${allErrors.length === 0 ? icons.check(15) : icons.alertTriangle(15)}</span>
        <span>${allErrors.length === 0
          ? validation.warnings[0] || "Hợp lệ — tất cả kịch bản đều kết thúc bằng Leg kế hoặc Dừng."
          : allErrors.join(" ")}</span>
      </div>
    </div>`;

    const effectiveTargets = this._effectiveTargetLegIds();
    const saveLabel = effectiveTargets.length > 0 ? `Lưu kịch bản (${1 + effectiveTargets.length} Leg)` : "Lưu kịch bản";
    const footer = html`
      <span class="nh-esd__footer-note">Hiệu lực sau khi bấm Áp dụng ở Studio</span>
      <nh-button variant="secondary" label="Hủy bỏ" @nh-click=${() => this._close()}></nh-button>
      <nh-button variant="primary" label=${saveLabel} ?disabled=${allErrors.length > 0 || hasStatusErr} @nh-click=${() => this._save()}></nh-button>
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
