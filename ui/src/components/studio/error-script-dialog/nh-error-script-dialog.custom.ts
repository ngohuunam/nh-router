import { html, nothing } from "lit";
import { icons } from "../../../lib/icons";
import "../../common/badge";
import "../../common/button";
import "../../common/popover";
import {
  formatStatusCodesText,
  formatStepSummaryChip,
  type RuleMatchPreview,
} from "./nh-error-script-dialog.matcher";
import {
  CUSTOM_RULE_TEMPLATES,
  STEP_OPTIONS,
  type CustomErrorRule,
  type NhErrorScriptDonor,
  type StepActionKey,
} from "./nh-error-script-dialog.types";
import {
  renderStepAdvancedBar,
  renderStepChip,
  type ErrorScriptRowHandlers,
} from "./nh-error-script-dialog.views";

export interface CustomRulesHandlers extends ErrorScriptRowHandlers {
  onAddCustomRule: (templateId?: string) => void;
  onToggleCustomRuleExpand: (ruleId: string) => void;
  onToggleCustomRuleEnabled: (ruleId: string, enabled: boolean) => void;
  onMoveCustomRule: (idx: number, delta: -1 | 1) => void;
  onRemoveCustomRule: (ruleId: string) => void;
  onUpdateCustomRuleField: (ruleId: string, field: "name" | "status_codes" | "body_pattern", rawValue: string) => void;
}

export function renderCustomRulesSection(
  rules: CustomErrorRule[],
  expandedRuleId: string,
  matchedKey: string,
  activeParamKey: string,
  statusErrors: Record<string, string>,
  statusDraftText: Record<string, string>,
  h: CustomRulesHandlers,
) {
  const stepMenuItems = STEP_OPTIONS.map((o) => ({ id: o.id, label: o.label, description: o.description }));
  const tplMenuItems = CUSTOM_RULE_TEMPLATES.map((t) => ({ id: t.id, label: t.label, description: t.description }));

  return html`<section class="nh-esd__section" aria-label="Kịch bản tùy chỉnh">
    <div class="nh-esd__section-bar">
      <div class="nh-esd__section-title">
        <span>Kịch bản tùy chỉnh (${rules.length})</span>
        <span class="nh-esd__section-hint">Ưu tiên khớp từ trên xuống trước 7 lớp mặc định</span>
      </div>
      <div class="nh-esd__section-actions">
        <nh-popover
          mode="menu"
          trigger-label="+ Mẫu nhanh"
          trigger-size="sm"
          .items=${tplMenuItems}
          @nh-popover-select=${(e: CustomEvent<{ id: string }>) => h.onAddCustomRule(e.detail.id)}
        ></nh-popover>
        <nh-button size="sm" variant="secondary" label="+ Thêm kịch bản" @nh-click=${() => h.onAddCustomRule()}></nh-button>
      </div>
    </div>

    ${rules.length === 0
      ? html`<div class="nh-esd__empty-custom">
          Chưa có kịch bản tùy chỉnh — dùng <strong>+ Mẫu nhanh</strong> hoặc <strong>+ Thêm kịch bản</strong> để tách riêng 401/402/403 hoặc bắt theo nội dung text/JSON của response.
        </div>`
      : html`<div class="nh-esd__custom-list">
          ${rules.map((rule, idx) => {
            const targetKey = `custom:${rule.id}`;
            const isExpanded = expandedRuleId === rule.id;
            const isMatched = matchedKey === targetKey;
            const codesTxt = formatStatusCodesText(rule.status_codes);
            const patTxt = (rule.body_pattern || "").trim();
            const stepsPreview = (rule.steps || []).map((s) => formatStepSummaryChip(s)).join(" → ");
            const codeErr = statusErrors[rule.id] || "";

            return html`<div
              class="nh-esd__custom-card ${isMatched ? "nh-esd__row--matched" : ""} ${rule.enabled === false ? "nh-esd__custom-card--disabled" : ""}"
              data-custom-rule-id=${rule.id}
            >
              <div class="nh-esd__custom-summary">
                <label class="nh-esd__custom-toggle" title="Bật/tắt kịch bản này">
                  <input
                    type="checkbox"
                    aria-label=${`Bật kịch bản ${rule.name || rule.id}`}
                    .checked=${rule.enabled !== false}
                    @change=${(e: Event) => h.onToggleCustomRuleEnabled(rule.id, (e.target as HTMLInputElement).checked)}
                  />
                  <span class="nh-esd__custom-rank">#${idx + 1}</span>
                </label>
                <button
                  type="button"
                  class="nh-esd__custom-head-btn"
                  aria-expanded=${isExpanded ? "true" : "false"}
                  @click=${() => h.onToggleCustomRuleExpand(rule.id)}
                >
                  <span class="nh-esd__custom-name">${rule.name || `Rule #${idx + 1}`}</span>
                  ${codesTxt ? html`<span class="nh-esd__cond-pill">HTTP ${codesTxt}</span>` : html`<span class="nh-esd__cond-pill nh-esd__cond-pill--muted">Mọi mã</span>`}
                  ${patTxt ? html`<span class="nh-esd__cond-pill nh-esd__cond-pill--pat" title=${patTxt}>~ ${patTxt.length > 26 ? `${patTxt.slice(0, 26)}…` : patTxt}</span>` : nothing}
                  <span class="nh-esd__custom-preview">${stepsPreview}</span>
                </button>
                <div class="nh-esd__custom-tools">
                  <button type="button" class="nh-esd__chip-btn" aria-label="Đưa kịch bản lên" ?disabled=${idx === 0} @click=${() => h.onMoveCustomRule(idx, -1)}>${icons.arrowUp(12)}</button>
                  <button type="button" class="nh-esd__chip-btn" aria-label="Đưa kịch bản xuống" ?disabled=${idx === rules.length - 1} @click=${() => h.onMoveCustomRule(idx, 1)}>${icons.arrowDown(12)}</button>
                  <button type="button" class="nh-esd__chip-btn" aria-label=${isExpanded ? "Thu gọn kịch bản" : "Sửa kịch bản"} @click=${() => h.onToggleCustomRuleExpand(rule.id)}>${isExpanded ? icons.chevronDown(13) : icons.pencil(12)}</button>
                  <button type="button" class="nh-esd__chip-btn" aria-label="Xóa kịch bản tùy chỉnh" @click=${() => h.onRemoveCustomRule(rule.id)}>${icons.trash(12)}</button>
                </div>
              </div>

              ${isExpanded
                ? html`<div class="nh-esd__custom-body">
                    <div class="nh-esd__custom-grid">
                      <label class="nh-esd__field">
                        <span>Tên kịch bản</span>
                        <input
                          type="text"
                          class="nh-esd__text-input"
                          placeholder="vd: 402 Hết số dư"
                          aria-label="Tên kịch bản tùy chỉnh"
                          .value=${rule.name || ""}
                          @input=${(e: Event) => h.onUpdateCustomRuleField(rule.id, "name", (e.target as HTMLInputElement).value)}
                        />
                      </label>
                      <label class="nh-esd__field">
                        <span>Mã HTTP (cách dấu phẩy, để trống = mọi mã)</span>
                        <input
                          type="text"
                          class="nh-esd__text-input nh-esd__text-input--mono"
                          placeholder="vd: 401, 402 hoặc 4xx"
                          aria-label="Mã HTTP khớp kịch bản"
                          .value=${statusDraftText[rule.id] ?? codesTxt}
                          @change=${(e: Event) => h.onUpdateCustomRuleField(rule.id, "status_codes", (e.target as HTMLInputElement).value)}
                        />
                        ${codeErr ? html`<span class="nh-esd__field-err">${codeErr}</span>` : nothing}
                      </label>
                      <label class="nh-esd__field">
                        <span>Nội dung response (chuỗi chứa hoặc re:regex)</span>
                        <input
                          type="text"
                          class="nh-esd__text-input nh-esd__text-input--mono"
                          placeholder="vd: RESOURCE_EXHAUSTED hoặc re:quota|balance"
                          aria-label="Mẫu nội dung response"
                          .value=${rule.body_pattern || ""}
                          @input=${(e: Event) => h.onUpdateCustomRuleField(rule.id, "body_pattern", (e.target as HTMLInputElement).value)}
                        />
                      </label>
                    </div>
                    <ol class="nh-esd__chain" aria-label=${`Chuỗi bước cho kịch bản ${rule.name || rule.id}`}>
                      ${(rule.steps || []).map((st, sIdx) => renderStepChip(targetKey, st, sIdx, rule.steps.length, h, activeParamKey))}
                      <li>
                        <nh-popover
                          mode="menu"
                          trigger-label="+ bước"
                          trigger-size="sm"
                          .items=${stepMenuItems}
                          @nh-popover-select=${(e: CustomEvent<{ id: string }>) => h.onAddStep(targetKey, e.detail.id as StepActionKey)}
                        ></nh-popover>
                      </li>
                    </ol>
                    ${renderStepAdvancedBar(targetKey, rule.steps || [], activeParamKey, h)}
                  </div>`
                : nothing}
            </div>`;
          })}
        </div>`}
  </section>`;
}

export function renderRuleTesterDrawer(opts: {
  statusCode: number;
  retryAfter: string;
  failureCount: number;
  bodyText: string;
  preview: RuleMatchPreview;
  onStatusChange: (val: number) => void;
  onRetryAfterChange: (val: string) => void;
  onFailureCountChange: (val: number) => void;
  onBodyChange: (val: string) => void;
}) {
  return html`<div class="nh-esd__tester" data-rule-tester>
    <div class="nh-esd__tester-grid">
      <label class="nh-esd__field">
        <span>Mã HTTP giả lập</span>
        <input
          type="number"
          class="nh-esd__text-input nh-esd__text-input--mono"
          min="100"
          max="599"
          aria-label="Mã HTTP thử nghiệm"
          .value=${String(opts.statusCode)}
          @input=${(e: Event) => opts.onStatusChange(Number((e.target as HTMLInputElement).value || 500))}
        />
      </label>
      <label class="nh-esd__field">
        <span>Header Retry-After (giây)</span>
        <input
          type="number"
          class="nh-esd__text-input nh-esd__text-input--mono"
          min="0"
          max="3600"
          placeholder="Tùy chọn"
          aria-label="Retry-After thử nghiệm"
          .value=${opts.retryAfter}
          @input=${(e: Event) => opts.onRetryAfterChange((e.target as HTMLInputElement).value)}
        />
      </label>
      <label class="nh-esd__field">
        <span>Lần lỗi liên tiếp thứ</span>
        <input
          type="number"
          class="nh-esd__text-input nh-esd__text-input--mono"
          min="1"
          max="20"
          aria-label="Số lần lỗi liên tiếp thử nghiệm"
          .value=${String(opts.failureCount)}
          @input=${(e: Event) => opts.onFailureCountChange(Number((e.target as HTMLInputElement).value || 1))}
        />
      </label>
      <label class="nh-esd__field nh-esd__field--wide">
        <span>Nội dung response lỗi (dán JSON hoặc text từ Logs / Providers)</span>
        <input
          type="text"
          class="nh-esd__text-input nh-esd__text-input--mono"
          placeholder='vd: {"error":{"code":429,"status":"RESOURCE_EXHAUSTED"}}'
          aria-label="Nội dung response thử nghiệm"
          .value=${opts.bodyText}
          @input=${(e: Event) => opts.onBodyChange((e.target as HTMLInputElement).value)}
        />
      </label>
    </div>
    <div class="nh-esd__tester-result" role="status">
      <span class="nh-esd__tester-match">${opts.preview.matchedLabel}</span>
      <span class="nh-esd__tester-steps">→ ${opts.preview.stepsTrace.join(" → ")}</span>
      <span class="nh-esd__tester-lock">(${opts.preview.lockSummary})</span>
    </div>
  </div>`;
}

export function renderMultiLegApplyStrip(opts: {
  otherLegs: NhErrorScriptDonor[];
  currentProviderId: string;
  selectedIds: string[];
  requiresTurnLimitCeiling: boolean;
  onToggleLeg: (legId: string, checked: boolean) => void;
  onSelectGroup: (mode: "provider" | "all" | "none") => void;
}) {
  const hasSameProv = Boolean(opts.currentProviderId && opts.otherLegs.some((d) => d.providerId === opts.currentProviderId));
  return html`<div class="nh-esd__apply-strip" data-multi-leg-strip>
    <div class="nh-esd__apply-head">
      <span>Áp dụng kịch bản này thêm cho các Leg khác (${opts.selectedIds.length} đã chọn):</span>
      <div class="nh-esd__apply-quick">
        ${hasSameProv
          ? html`<button type="button" class="nh-esd__mini-btn" @click=${() => opts.onSelectGroup("provider")}>Cùng Provider</button>`
          : nothing}
        <button type="button" class="nh-esd__mini-btn" @click=${() => opts.onSelectGroup("all")}>Chọn tất cả</button>
        <button type="button" class="nh-esd__mini-btn" @click=${() => opts.onSelectGroup("none")}>Bỏ chọn</button>
      </div>
    </div>
    <div class="nh-esd__apply-list">
      ${opts.otherLegs.map((d) => {
        const ineligible = opts.requiresTurnLimitCeiling && d.turnLimitEligible === false;
        const checked = !ineligible && opts.selectedIds.includes(d.legId);
        return html`<label
          class="nh-esd__apply-item ${ineligible ? "nh-esd__apply-item--disabled" : ""}"
          title=${ineligible ? "Leg này chưa đặt giới hạn lượt > 0 nên không nhận được Hết lượt → Dừng (HTTP 400)" : d.label}
        >
          <input
            type="checkbox"
            ?disabled=${ineligible}
            .checked=${checked}
            @change=${(e: Event) => opts.onToggleLeg(d.legId, (e.target as HTMLInputElement).checked)}
          />
          <span><strong>${d.legId}</strong> · ${d.label}</span>
        </label>`;
      })}
    </div>
  </div>`;
}
