import { html, nothing } from "lit";
import { icons } from "../../../lib/icons";
import "../../common/badge";
import "../../common/popover";
import type { NhSegmentedOption } from "../../common/segmented";
import {
  ERROR_CLASSES,
  STEP_OPTIONS,
  type ErrorClassKey,
  type ErrorScriptStep,
  type NhErrorScriptMap,
  type StepActionKey,
} from "./nh-error-script-dialog.types";

export const PRESET_OPTIONS: NhSegmentedOption[] = [
  { value: "standard", label: "Chuẩn" },
  { value: "persistent", label: "Kiên trì" },
  { value: "fail_fast", label: "Dừng ngay" },
];

export interface ErrorScriptRowHandlers {
  onMoveStep: (errClass: ErrorClassKey, idx: number, delta: -1 | 1) => void;
  onRemoveStep: (errClass: ErrorClassKey, idx: number) => void;
  onSetParam: (errClass: ErrorClassKey, idx: number, key: "times" | "seconds", val: number) => void;
  onAddStep: (errClass: ErrorClassKey, action: StepActionKey) => void;
}

export function renderStepChip(
  errClass: ErrorClassKey,
  step: ErrorScriptStep,
  idx: number,
  total: number,
  h: ErrorScriptRowHandlers,
) {
  const cls = [
    "nh-esd__chip",
    step.action === "stop" ? "nh-esd__chip--stop" : "",
    step.action === "next_leg" ? "nh-esd__chip--next-leg" : "",
  ].filter(Boolean).join(" ");

  return html`<li class="nh-esd__step-item">
    ${idx > 0 ? html`<span class="nh-esd__arrow" aria-hidden="true">${icons.arrowRight(12)}</span>` : nothing}
    <span class=${cls}>
      ${step.action === "retry"
        ? html`<span>Thử lại ×</span>
            <input
              type="number"
              class="nh-esd__param-input"
              min="1"
              max="5"
              aria-label=${`Số lần thử lại cho ${errClass}`}
              .value=${String(step.times ?? 1)}
              @change=${(e: Event) => h.onSetParam(errClass, idx, "times", Number((e.target as HTMLInputElement).value))}
            />`
        : step.action === "cooldown_key"
          ? html`<span>Cooldown</span>
              <input
                type="number"
                class="nh-esd__param-input"
                min="1"
                max="3600"
                aria-label=${`Số giây cooldown cho ${errClass}`}
                .value=${String(step.seconds ?? 15)}
                @change=${(e: Event) => h.onSetParam(errClass, idx, "seconds", Number((e.target as HTMLInputElement).value))}
              />
              <span>s</span>`
          : html`<span>${
              step.action === "mark_key_dead" ? "Đánh dấu key chết"
              : step.action === "next_key" ? "Key kế"
              : step.action === "next_leg" ? "Leg kế"
              : "Dừng"
            }</span>`}
      <button type="button" class="nh-esd__chip-btn" aria-label="Đưa bước sang trái" ?disabled=${idx === 0} @click=${() => h.onMoveStep(errClass, idx, -1)}>${icons.arrowLeft(12)}</button>
      <button type="button" class="nh-esd__chip-btn" aria-label="Đưa bước sang phải" ?disabled=${idx === total - 1} @click=${() => h.onMoveStep(errClass, idx, 1)}>${icons.arrowRight(12)}</button>
      <button type="button" class="nh-esd__chip-btn" aria-label="Gỡ bước" @click=${() => h.onRemoveStep(errClass, idx)}>${icons.x(12)}</button>
    </span>
  </li>`;
}

export function renderErrorClassRows(draftScript: NhErrorScriptMap, h: ErrorScriptRowHandlers) {
  return html`<div class="nh-esd__rows">
    ${ERROR_CLASSES.map((ec) => {
      const steps = draftScript[ec.key] || [];
      return html`<div class="nh-esd__row" data-error-class=${ec.key}>
        <div class="nh-esd__row-meta">
          <div><nh-badge size="sm" variant=${ec.severity} label=${ec.label}></nh-badge></div>
          <span class="nh-esd__row-desc">${ec.desc}</span>
          ${ec.note ? html`<span class="nh-esd__row-note">${ec.note}</span>` : nothing}
        </div>
        <ol class="nh-esd__chain" aria-label=${`Chuỗi bước cho lớp ${ec.label}`}>
          ${steps.map((st, idx) => renderStepChip(ec.key, st, idx, steps.length, h))}
          <li>
            <nh-popover
              mode="menu"
              trigger-label="+ bước"
              trigger-size="sm"
              .items=${STEP_OPTIONS.map((o) => ({ id: o.id, label: o.label, description: o.description }))}
              @nh-popover-select=${(e: CustomEvent<{ id: string }>) => h.onAddStep(ec.key, e.detail.id as StepActionKey)}
            ></nh-popover>
          </li>
        </ol>
      </div>`;
    })}
  </div>`;
}
