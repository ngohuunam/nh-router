import { html, nothing } from "lit";
import { icons } from "../../../lib/icons";
import "../../common/badge";
import "../../common/popover";
import type { NhSegmentedOption } from "../../common/segmented";
import {
  ERROR_CLASSES,
  STEP_OPTIONS,
  TURN_LIMIT_STEP_OPTIONS,
  type ErrorClassKey,
  type ErrorScriptStep,
  type NhErrorScriptMap,
  type StepActionKey,
  type StepBackoffMode,
} from "./nh-error-script-dialog.types";

export const PRESET_OPTIONS: NhSegmentedOption[] = [
  { value: "standard", label: "Chuẩn" },
  { value: "persistent", label: "Kiên trì" },
  { value: "fail_fast", label: "Dừng ngay" },
];

export interface ErrorScriptRowHandlers {
  onMoveStep: (targetKey: string, idx: number, delta: -1 | 1) => void;
  onRemoveStep: (targetKey: string, idx: number) => void;
  onSetParam: (targetKey: string, idx: number, key: "times" | "seconds" | "delay_ms" | "after_failures", val: number) => void;
  onSetStepFlag: (targetKey: string, idx: number, key: "backoff" | "respect_retry_after", val: StepBackoffMode | boolean) => void;
  onToggleStepGear: (stepKey: string) => void;
  onAddStep: (targetKey: string, action: StepActionKey) => void;
  onSetTurnLimitAction: (action: "next_leg" | "stop") => void;
}

export function renderStepChip(
  targetKey: string,
  step: ErrorScriptStep,
  idx: number,
  total: number,
  h: ErrorScriptRowHandlers,
  activeParamKey = "",
) {
  const stepKey = `${targetKey}:${idx}`;
  const isAdvancedCapable = step.action === "retry" || step.action === "cooldown_key" || step.action === "mark_key_dead";
  const isGearOpen = activeParamKey === stepKey;
  const hasExtras =
    (step.action === "retry" && (step.delay_ms ?? 0) > 0) ||
    (step.action === "cooldown_key" && (step.respect_retry_after || (step.after_failures ?? 1) > 1)) ||
    (step.action === "mark_key_dead" && (step.after_failures ?? 1) > 1);
  const cls = [
    "nh-esd__chip",
    step.action === "stop" ? "nh-esd__chip--stop" : "",
    step.action === "next_leg" ? "nh-esd__chip--next-leg" : "",
    isGearOpen ? "nh-esd__chip--editing" : "",
  ].filter(Boolean).join(" ");

  return html`<li class="nh-esd__step-item">
    ${idx > 0 ? html`<span class="nh-esd__arrow" aria-hidden="true">${icons.arrowRight(11)}</span>` : nothing}
    <span class=${cls}>
      ${step.action === "retry"
        ? html`<span>Thử lại ×</span>
            <input
              type="number"
              class="nh-esd__param-input"
              min="1"
              max="5"
              aria-label=${`Số lần thử lại cho ${targetKey}`}
              .value=${String(step.times ?? 1)}
              @change=${(e: Event) => h.onSetParam(targetKey, idx, "times", Number((e.target as HTMLInputElement).value))}
            />
            ${(step.delay_ms ?? 0) > 0
              ? html`<span class="nh-esd__chip-tag" title="Độ trễ giữa các lần thử lại">${step.delay_ms}ms${step.backoff === "exponential" ? "↗" : ""}</span>`
              : nothing}`
        : step.action === "cooldown_key"
          ? html`<span>Cooldown</span>
              <input
                type="number"
                class="nh-esd__param-input"
                min="1"
                max="3600"
                aria-label=${`Số giây cooldown cho ${targetKey}`}
                .value=${String(step.seconds ?? 15)}
                @change=${(e: Event) => h.onSetParam(targetKey, idx, "seconds", Number((e.target as HTMLInputElement).value))}
              />
              <span>s</span>
              ${step.respect_retry_after ? html`<span class="nh-esd__chip-tag" title="Ưu tiên header Retry-After">RA</span>` : nothing}
              ${(step.after_failures ?? 1) > 1 ? html`<span class="nh-esd__chip-tag" title="Khóa sau N lần lỗi liên tiếp">≥${step.after_failures}</span>` : nothing}`
          : html`<span>${
              step.action === "mark_key_dead" ? "Đánh dấu key chết"
              : step.action === "next_key" ? "Key kế"
              : step.action === "next_leg" ? "Leg kế"
              : "Dừng"
            }</span>
            ${step.action === "mark_key_dead" && (step.after_failures ?? 1) > 1
              ? html`<span class="nh-esd__chip-tag" title="Khóa chết sau N lần lỗi liên tiếp">≥${step.after_failures}</span>`
              : nothing}`}
      ${isAdvancedCapable
        ? html`<button
            type="button"
            class="nh-esd__chip-btn ${hasExtras || isGearOpen ? "nh-esd__chip-btn--active" : ""}"
            aria-label="Tùy chỉnh tham số bước"
            title="Chỉnh trễ / Retry-After / ngưỡng số lần lỗi"
            @click=${() => h.onToggleStepGear(stepKey)}
          >${icons.sliders(11)}</button>`
        : nothing}
      <button type="button" class="nh-esd__chip-btn" aria-label="Đưa bước sang trái" ?disabled=${idx === 0} @click=${() => h.onMoveStep(targetKey, idx, -1)}>${icons.arrowLeft(11)}</button>
      <button type="button" class="nh-esd__chip-btn" aria-label="Đưa bước sang phải" ?disabled=${idx === total - 1} @click=${() => h.onMoveStep(targetKey, idx, 1)}>${icons.arrowRight(11)}</button>
      <button type="button" class="nh-esd__chip-btn" aria-label="Gỡ bước" @click=${() => h.onRemoveStep(targetKey, idx)}>${icons.x(11)}</button>
    </span>
  </li>`;
}

export function renderStepAdvancedBar(
  targetKey: string,
  steps: ErrorScriptStep[],
  activeParamKey: string,
  h: ErrorScriptRowHandlers,
) {
  if (!activeParamKey.startsWith(`${targetKey}:`)) return nothing;
  const idx = Number(activeParamKey.slice(targetKey.length + 1));
  const step = steps[idx];
  if (!step || (step.action !== "retry" && step.action !== "cooldown_key" && step.action !== "mark_key_dead")) {
    return nothing;
  }
  return html`<div class="nh-esd__step-adv" data-step-adv=${activeParamKey}>
    ${step.action === "retry"
      ? html`
          <label class="nh-esd__adv-field">
            <span>Trễ mỗi lần retry (ms):</span>
            <input
              type="number"
              class="nh-esd__adv-input"
              min="0"
              max="30000"
              step="250"
              .value=${String(step.delay_ms ?? 0)}
              @change=${(e: Event) => h.onSetParam(targetKey, idx, "delay_ms", Number((e.target as HTMLInputElement).value))}
            />
          </label>
          <label class="nh-esd__adv-field">
            <span>Kiểu backoff:</span>
            <select
              class="nh-esd__adv-select"
              .value=${step.backoff || "fixed"}
              @change=${(e: Event) => h.onSetStepFlag(targetKey, idx, "backoff", (e.target as HTMLSelectElement).value as StepBackoffMode)}
            >
              <option value="fixed">Cố định</option>
              <option value="exponential">Tăng dần ×2 (Exponential)</option>
            </select>
          </label>
        `
      : nothing}
    ${step.action === "cooldown_key"
      ? html`
          <label class="nh-esd__adv-check">
            <input
              type="checkbox"
              .checked=${Boolean(step.respect_retry_after)}
              @change=${(e: Event) => h.onSetStepFlag(targetKey, idx, "respect_retry_after", (e.target as HTMLInputElement).checked)}
            />
            <span>Ưu tiên đọc header <code>Retry-After</code> từ upstream</span>
          </label>
        `
      : nothing}
    ${step.action === "cooldown_key" || step.action === "mark_key_dead"
      ? html`
          <label class="nh-esd__adv-field">
            <span>Chỉ khóa sau (lần lỗi liên tiếp):</span>
            <input
              type="number"
              class="nh-esd__adv-input"
              min="1"
              max="20"
              .value=${String(step.after_failures ?? 1)}
              @change=${(e: Event) => h.onSetParam(targetKey, idx, "after_failures", Number((e.target as HTMLInputElement).value))}
            />
          </label>
        `
      : nothing}
    <button type="button" class="nh-esd__adv-close" @click=${() => h.onToggleStepGear(activeParamKey)}>Đóng</button>
  </div>`;
}

export function renderErrorClassRows(
  draftScript: NhErrorScriptMap,
  h: ErrorScriptRowHandlers,
  turnLimitEligible = false,
  matchedKey = "",
  activeParamKey = "",
) {
  const lockReason = "Cần đặt giới hạn lượt > 0 ở Leg, Provider hoặc Key trước.";
  const popoverItems = STEP_OPTIONS.map((o) => ({ id: o.id, label: o.label, description: o.description }));
  return html`<div class="nh-esd__rows">
    ${ERROR_CLASSES.map((ec) => {
      const steps = draftScript[ec.key] || [];
      const isTurnLimit = ec.key === "turn_limit";
      const curTurnAct = steps[steps.length - 1]?.action === "stop" ? "stop" : "next_leg";
      const isMatched = matchedKey === `builtin:${ec.key}`;
      return html`<div class="nh-esd__row ${isMatched ? "nh-esd__row--matched" : ""}" data-error-class=${ec.key}>
        <div class="nh-esd__row-meta">
          <div class="nh-esd__row-head">
            <nh-badge size="xs" variant=${ec.severity} label=${ec.label}></nh-badge>
            <span class="nh-esd__row-desc">${ec.desc}</span>
          </div>
          ${ec.note ? html`<span class="nh-esd__row-note">${ec.note}</span>` : nothing}
          ${isTurnLimit && !turnLimitEligible
            ? html`<span class="nh-esd__row-lock">Đã khóa "Dừng (HTTP 400)" — ${lockReason}</span>`
            : nothing}
        </div>
        ${isTurnLimit
          ? html`<div class="nh-esd__turn-actions" role="group" aria-label="Hành động khi hết lượt">
              ${TURN_LIMIT_STEP_OPTIONS.map((opt) => {
                const locked = opt.id === "stop" && !turnLimitEligible;
                const active = curTurnAct === opt.id;
                return html`<button
                  type="button"
                  class="nh-esd__turn-btn ${active ? "nh-esd__turn-btn--active" : ""}"
                  ?disabled=${locked}
                  title=${locked ? lockReason : opt.description}
                  @click=${() => h.onSetTurnLimitAction(opt.id)}
                >${opt.label}</button>`;
              })}
            </div>`
          : html`<ol class="nh-esd__chain" aria-label=${`Chuỗi bước cho lớp ${ec.label}`}>
              ${steps.map((st, idx) => renderStepChip(ec.key, st, idx, steps.length, h, activeParamKey))}
              <li>
                <nh-popover
                  mode="menu"
                  trigger-label="+ bước"
                  trigger-size="sm"
                  .items=${popoverItems}
                  @nh-popover-select=${(e: CustomEvent<{ id: string }>) => h.onAddStep(ec.key, e.detail.id as StepActionKey)}
                ></nh-popover>
              </li>
            </ol>
            ${renderStepAdvancedBar(ec.key, steps, activeParamKey, h)}`}
      </div>`;
    })}
  </div>`;
}
