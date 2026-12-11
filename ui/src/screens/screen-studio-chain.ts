import { html, nothing } from "lit";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/form-field";
import "../components/common/note-box";
import "../components/common/select";
import {
  expandTemplateLegIds,
  getChainItems,
  type ChainHookItem,
  type ChainTemplateItem,
  type DraftTemplate,
} from "../lib/draft-store";
import { icons } from "../lib/icons";
import {
  UA_MODE_OPTIONS,
  formatExtraHeadersText,
  parseExtraHeadersText,
  type UaMode,
} from "./screen-providers-dialogs";

import { renderTimeLockFields, summarizeTimeLock, timeLockToForm, type TimeLockFormDraft } from "./screen-studio-time-lock";

export interface HookFormDraft extends TimeLockFormDraft {
  hook_type: ChainHookItem["hook_type"];
  ua_mode: UaMode;
  user_agent: string;
  headers_text: string;
}

export function hookToFormDraft(item: ChainHookItem): HookFormDraft {
  const uaRaw = String(item.ua_mode || "override");
  const ua_mode: UaMode = uaRaw === "passthrough" || uaRaw === "fallback" ? uaRaw : "override";
  return {
    hook_type: item.hook_type,
    ua_mode,
    user_agent: item.user_agent || "",
    headers_text: formatExtraHeadersText(item.headers),
    ...timeLockToForm(item),
  };
}

export const HOOK_ADD_ITEMS = [
  { id: "override_ua", label: "Hook đổi User-Agent", description: "Thêm cuối dây · Kéo thả hoặc bấm ← → để đổi vị trí" },
  { id: "set_headers", label: "Hook thêm Headers", description: "Thêm cuối dây · Kéo thả hoặc bấm ← → để đổi vị trí" },
  { id: "time_lock", label: "Khóa thời gian", description: "Thêm cuối dây · Chỉ khóa leg kế tiếp sau khi mở rộng dây con" },
];

export function renderHookChainNode(opts: {
  item: ChainHookItem;
  idx: number;
  total: number;
  selected: boolean;
  onSelect: () => void;
  onMove: (delta: -1 | 1) => void;
  onRemove: () => void;
}) {
  const { item, idx, total } = opts;
  const isHeaders = item.hook_type === "set_headers";
  const isTimeLock = item.hook_type === "time_lock";
  const headerCount = Object.keys(item.headers || {}).length;
  const summary = isTimeLock ? summarizeTimeLock(item) : isHeaders
    ? `${headerCount} header${headerCount > 0 ? ` (${Object.keys(item.headers || {})[0]})` : ""}`
    : `${item.ua_mode || "override"}${item.user_agent ? ` · ${item.user_agent}` : " · chưa nhập UA"}`;

  return html`<div
    class=${`nh-chain-node nh-chain-node--hook ${opts.selected ? "nh-chain-node--selected" : ""}`}
    data-chain-type="hook"
    data-chain-index=${idx}
    tabindex="0"
    role="button"
    aria-pressed=${opts.selected ? "true" : "false"}
    @click=${(e: Event) => { e.stopPropagation(); opts.onSelect(); }}
    @keydown=${(e: KeyboardEvent) => {
      if (e.target !== e.currentTarget) return;
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); opts.onSelect(); }
    }}
  >
    <div class="nh-chain-node__top">
      <button type="button" class="nh-chain-node__handle" aria-label="Kéo thả sắp xếp Hook" @click=${(e: Event) => e.stopPropagation()}>${icons.gripVertical(13)}</button>
      <nh-badge size="xs" variant="info" label=${isTimeLock ? "Hook · Thời gian" : isHeaders ? "Hook · Headers" : "Hook · UA"}></nh-badge>
      <div class="nh-chain-node__actions">
        <button type="button" class="nh-chain-node__btn" aria-label="Đưa Hook sang trái" ?disabled=${idx === 0} @click=${(e: Event) => { e.stopPropagation(); opts.onMove(-1); }}>${icons.arrowLeft(12)}</button>
        <button type="button" class="nh-chain-node__btn" aria-label="Đưa Hook sang phải" ?disabled=${idx >= total - 1} @click=${(e: Event) => { e.stopPropagation(); opts.onMove(1); }}>${icons.arrowRight(12)}</button>
        <button type="button" class="nh-chain-node__btn nh-chain-node__btn--danger" aria-label="Xóa Hook" @click=${(e: Event) => { e.stopPropagation(); opts.onRemove(); }}>${icons.x(12)}</button>
      </div>
    </div>
    <div class="nh-chain-node__title">${isTimeLock ? "Khóa thời gian" : isHeaders ? "Custom Headers" : "Ghi đè User-Agent"}</div>
    <div class="nh-chain-node__meta" title=${summary}>${summary}</div>
  </div>`;
}

export function renderSubchainNode(opts: {
  item: ChainTemplateItem;
  templates: DraftTemplate[];
  idx: number;
  total: number;
  selected: boolean;
  onSelect: () => void;
  onMove: (delta: -1 | 1) => void;
  onRemove: () => void;
}) {
  const { item, templates, idx, total } = opts;
  const subTpl = templates.find((t) => t.id === item.template_id);
  const subTitle = subTpl?.name || item.template_id;
  const legCount = expandTemplateLegIds(item.template_id, templates).length;

  return html`<div
    class=${`nh-chain-node nh-chain-node--subchain ${opts.selected ? "nh-chain-node--selected" : ""}`}
    data-chain-type="template"
    data-chain-index=${idx}
    tabindex="0"
    role="button"
    aria-pressed=${opts.selected ? "true" : "false"}
    @click=${(e: Event) => { e.stopPropagation(); opts.onSelect(); }}
    @keydown=${(e: KeyboardEvent) => {
      if (e.target !== e.currentTarget) return;
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); opts.onSelect(); }
    }}
  >
    <div class="nh-chain-node__top">
      <button type="button" class="nh-chain-node__handle" aria-label="Kéo thả sắp xếp Dây con" @click=${(e: Event) => e.stopPropagation()}>${icons.gripVertical(13)}</button>
      <nh-badge size="xs" variant="chain-text" label="Dây con"></nh-badge>
      <div class="nh-chain-node__actions">
        <button type="button" class="nh-chain-node__btn" aria-label="Đưa Dây con sang trái" ?disabled=${idx === 0} @click=${(e: Event) => { e.stopPropagation(); opts.onMove(-1); }}>${icons.arrowLeft(12)}</button>
        <button type="button" class="nh-chain-node__btn" aria-label="Đưa Dây con sang phải" ?disabled=${idx >= total - 1} @click=${(e: Event) => { e.stopPropagation(); opts.onMove(1); }}>${icons.arrowRight(12)}</button>
        <button type="button" class="nh-chain-node__btn nh-chain-node__btn--danger" aria-label=${`Gỡ dây con ${subTitle}`} @click=${(e: Event) => { e.stopPropagation(); opts.onRemove(); }}>${icons.x(12)}</button>
      </div>
    </div>
    <div class="nh-chain-node__title" title=${subTitle}>${subTitle}</div>
    <div class="nh-chain-node__meta">${legCount} leg</div>
  </div>`;
}

export function renderHookInspector(opts: {
  tpl: DraftTemplate;
  index: number;
  hookDraft: HookFormDraft;
  busy: boolean;
  onChange: (patch: Partial<HookFormDraft>) => void;
  onSave: () => void;
  onRemove: () => void;
}) {
  const { tpl, index, hookDraft } = opts;
  const isTimeLock = hookDraft.hook_type === "time_lock";
  const parsedHeaders = parseExtraHeadersText(isTimeLock ? "" : hookDraft.headers_text);
  return html`<div class="nh-stack" data-inspector-kind="hook">
    <div class="nh-between">
      <div>
        <strong>Hook bước #${index + 1}</strong>
        <div class="nh-kpi-sub">Trong dây: ${tpl.name} · ${isTimeLock ? "Chỉ leg kế tiếp sau khi mở rộng dây con" : "Áp dụng cho các leg phía sau"}</div>
      </div>
      <nh-badge size="sm" variant="info" label=${isTimeLock ? "Thời gian" : hookDraft.hook_type === "set_headers" ? "Headers" : "UA"}></nh-badge>
    </div>
    <p class="nh-kpi-sub" style="margin:0;">${isTimeLock
      ? "Khóa chỉ áp dụng cho leg kế tiếp sau khi mở rộng dây con, kể cả leg đã tắt. Khi chặn, bỏ qua leg đó để tới fallback tiếp theo; khóa được tiêu thụ và không khóa các leg sau. Nhiều khóa liên tiếp kết hợp AND. UA/header vẫn cộng dồn như trước."
      : "Đặt Hook trước leg cần áp dụng. Hook phía sau ghi đè UA/header cùng tên; các header khác tiếp tục được giữ."}
      Kéo thả hoặc bấm ← → trên thẻ để đổi vị trí.
    </p>
    ${index === getChainItems(tpl).length - 1
      ? html`<nh-note-box variant="info" heading="Hook ở cuối template này" message=${isTimeLock
        ? "Khi chạy riêng template này, hook không có leg phía sau để áp dụng. Khi dùng làm dây con, khóa vẫn có thể áp dụng cho duy nhất leg tiếp theo trong dây cha sau khi mở rộng."
        : "Khi chạy riêng template này, hook không có leg phía sau để áp dụng. Khi dùng làm dây con, hook vẫn có thể áp dụng cho leg tiếp theo trong dây cha. Chỉ di chuyển hook sang trái nếu muốn áp dụng cho leg trước đó trong template này."}></nh-note-box>`
      : nothing}
    <nh-select
      label="Loại Hook"
      .options=${[
        { value: "override_ua", label: "Đổi User-Agent (override_ua)" },
        { value: "set_headers", label: "Gắn Headers tùy chỉnh (set_headers)" },
        { value: "time_lock", label: "Khóa thời gian (time_lock)" },
      ]}
      .value=${hookDraft.hook_type}
      @nh-change=${(e: CustomEvent<{ value: string }>) => {
        const hook_type = e.detail.value === "time_lock" ? "time_lock" : e.detail.value === "set_headers" ? "set_headers" : "override_ua";
        if (hook_type === hookDraft.hook_type) return;
        if (hook_type === "time_lock" || isTimeLock) opts.onChange(hookToFormDraft({ type: "hook", hook_type }));
        else opts.onChange({ hook_type });
      }}
    ></nh-select>
    ${isTimeLock ? renderTimeLockFields({ draft: hookDraft, busy: opts.busy, onChange: opts.onChange }) : nothing}
    ${hookDraft.hook_type === "override_ua"
      ? html`
          <nh-select
            label="Chế độ User-Agent"
            .options=${UA_MODE_OPTIONS}
            .value=${hookDraft.ua_mode}
            @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onChange({ ua_mode: e.detail.value as UaMode })}
          ></nh-select>
          <nh-form-field
            label="User-Agent"
            monospace
            placeholder="vd: codex_cli_rs/0.39.0"
            .value=${hookDraft.user_agent}
            @nh-input=${(e: CustomEvent<{ value: string }>) => opts.onChange({ user_agent: e.detail.value })}
          ></nh-form-field>
        `
      : nothing}
    ${!isTimeLock ? html`<nh-form-field
      kind="textarea"
      monospace
      label="Headers tùy chỉnh (Tên: giá trị)"
      placeholder="X-Client-Profile: enterprise&#10;X-Route-Hint: fast"
      hint="Ghi đè headers của Provider và các Hook đứng trước"
      error=${parsedHeaders.error}
      .value=${hookDraft.headers_text}
      @nh-input=${(e: CustomEvent<{ value: string }>) => opts.onChange({ headers_text: e.detail.value })}
    ></nh-form-field>` : nothing}
    <div class="nh-row-wrap">
      <nh-button size="sm" variant="primary" label="Lưu Hook" ?disabled=${Boolean(parsedHeaders.error) || opts.busy} @nh-click=${opts.onSave}></nh-button>
      <nh-button size="sm" variant="secondary-danger" label="Xóa Hook" ?disabled=${opts.busy} @nh-click=${opts.onRemove}></nh-button>
    </div>
  </div>`;
}

export function renderSubchainInspector(opts: {
  tpl: DraftTemplate;
  item: ChainTemplateItem;
  index: number;
  templates: DraftTemplate[];
  busy: boolean;
  onOpenSubtemplate: (subTplId: string) => void;
  onRemove: () => void;
}) {
  const { tpl, item, index, templates } = opts;
  const subTpl = templates.find((t) => t.id === item.template_id);
  const subItems = getChainItems(subTpl);
  const expandedLegs = expandTemplateLegIds(item.template_id, templates);

  return html`<div class="nh-stack" data-inspector-kind="subchain">
    <div class="nh-between">
      <div>
        <strong>Dây con: ${subTpl?.name || item.template_id}</strong>
        <div class="nh-kpi-sub">Vị trí #${index + 1} trong "${tpl.name}" · Tổng ${expandedLegs.length} leg khi mở rộng</div>
      </div>
      <nh-badge size="sm" variant="chain-text" label=${`${expandedLegs.length} leg`}></nh-badge>
    </div>
    ${subItems.length > 0
      ? html`<div class="nh-inspector-bounds">
          <span class="nh-kpi-sub" style="font-weight:600;">Các bước bên trong "${subTpl?.name || item.template_id}":</span>
          <ol style="margin:0.25rem 0 0;padding-left:1.125rem;font-size:0.75rem;">
            ${subItems.map((si) => si.type === "leg"
              ? html`<li>Leg <code>${si.leg_id}</code>${si.enabled === false ? html` <nh-badge size="xs" variant="neutral" label="Đã tắt"></nh-badge>` : nothing}</li>`
              : si.type === "hook"
                ? html`<li>Hook (${si.hook_type})</li>`
                : html`<li>Dây con <code>${templates.find((x) => x.id === si.template_id)?.name || si.template_id}</code></li>`)}
          </ol>
        </div>`
      : html`<p class="nh-kpi-sub" style="margin:0;">Dây con hiện chưa có bước nào.</p>`}
    <div class="nh-row-wrap">
      ${subTpl
        ? html`<nh-button size="sm" variant="secondary" label="Mở dây này để sửa →" @nh-click=${() => opts.onOpenSubtemplate(subTpl.id)}></nh-button>`
        : nothing}
      <nh-button size="sm" variant="secondary-danger" label="Gỡ khỏi dây" ?disabled=${opts.busy} @nh-click=${opts.onRemove}></nh-button>
    </div>
  </div>`;
}
