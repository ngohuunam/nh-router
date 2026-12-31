import { errorScriptLibrary } from "../lib/error-script-library";
import { html, nothing } from "lit";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/dialog";
import "../components/common/form-field";
import "../components/common/popover";
import "../components/common/segmented";
import "../components/common/select";
import "../components/providers/danger-zone";
import "../components/providers/masked-secret";
import "../components/studio/error-script-dialog";
import type { ErrorClassKey, ErrorPresetKey, ErrorScriptStep, NhErrorScriptMap } from "../components/studio/error-script-dialog";
import { getProtocolDisplayInfo, getProtocolSelectOptions, previewProviderUrls } from "../lib/provider-protocol";

export type LegCapKey = "TEXT" | "TOOL" | "VISION" | "IMAGE" | "VIDEO";
export type LegCapsMap = Record<LegCapKey, { supported: boolean; mode: "allow" | "block" }>;
export const LEG_CAP_KEYS: readonly LegCapKey[] = ["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"];
export const LEG_CAP_META: Record<LegCapKey, { name: string; desc: string }> = {
  TEXT: { name: "TEXT", desc: "Văn bản" },
  TOOL: { name: "TOOL", desc: "Gọi công cụ" },
  VISION: { name: "VISION", desc: "Đọc ảnh" },
  IMAGE: { name: "IMAGE", desc: "Sinh ảnh" },
  VIDEO: { name: "VIDEO", desc: "Sinh video" },
};

export type UaMode = "passthrough" | "fallback" | "override";
export type TurnLimitScope = "turn" | "session";
export type TriBoolChoice = "" | "true" | "false";

export const PROV_REASONING_TOOLS_OPTIONS: Array<{ value: TriBoolChoice; label: string }> = [
  { value: "", label: "Mặc định theo giao thức" },
  { value: "true", label: "Bật (true) — cho phép gửi kèm" },
  { value: "false", label: "Tắt (false) — hạ về none" },
];

export const LEG_REASONING_TOOLS_OPTIONS: Array<{ value: TriBoolChoice; label: string }> = [
  { value: "", label: "Mặc định (kế thừa Provider)" },
  { value: "true", label: "Bật (true) — cho phép gửi kèm" },
  { value: "false", label: "Tắt (false) — hạ về none" },
];

export const UA_MODE_OPTIONS: Array<{ value: UaMode; label: string }> = [
  { value: "passthrough", label: "Passthrough (giữ UA client)" },
  { value: "fallback", label: "Fallback (thay khi thiếu / SDK thô)" },
  { value: "override", label: "Override (ghi đè khi có UA cấu hình)" },
];

export const TURN_SCOPE_OPTIONS: Array<{ value: TurnLimitScope; label: string }> = [
  { value: "turn", label: "Theo lượt prompt" },
  { value: "session", label: "Theo phiên" },
];

export function formatExtraHeadersText(rawObj: unknown): string {
  if (!rawObj || typeof rawObj !== "object" || Array.isArray(rawObj)) return "";
  return Object.entries(rawObj as Record<string, unknown>)
    .filter(([k, v]) => k.trim() !== "" && v !== undefined && v !== null && typeof v !== "object")
    .map(([k, v]) => `${k.trim()}: ${String(v).trim()}`)
    .join("\n");
}

export function formatPromptRulesText(raw: unknown): string {
  return Array.isArray(raw) && raw.length > 0 ? JSON.stringify(raw, null, 2) : "";
}

/** Shape check only; the backend owns full validation of `extra.prompt_replacements`. */
export function parsePromptRulesText(raw: string): { rules: Array<Record<string, unknown>>; error: string } {
  const trimmed = raw.trim();
  if (!trimmed) return { rules: [], error: "" };
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return { rules: [], error: "JSON không hợp lệ." };
  }
  if (!Array.isArray(parsed)) return { rules: [], error: "Phải là mảng JSON [{\"find\": \"...\", \"replace\": \"...\"}]." };
  for (const [i, item] of parsed.entries()) {
    if (!item || typeof item !== "object" || Array.isArray(item)) return { rules: [], error: `Rule #${i + 1} phải là object.` };
    const find = (item as Record<string, unknown>).find;
    if (typeof find !== "string" || !find.trim()) return { rules: [], error: `Rule #${i + 1} thiếu "find".` };
  }
  return { rules: parsed as Array<Record<string, unknown>>, error: "" };
}

export function parseExtraHeadersText(raw: string): { headers: Record<string, string>; error: string } {
  const trimmed = raw.trim();
  if (!trimmed) return { headers: {}, error: "" };
  if (trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed) as unknown;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        return { headers: {}, error: "JSON headers phải là object dạng {\"Tên-Header\": \"giá trị\"}." };
      }
      const out: Record<string, string> = {};
      for (const [k, v] of Object.entries(parsed as Record<string, unknown>)) {
        const key = k.trim();
        if (!key || /\s/.test(key)) {
          return { headers: {}, error: `Tên header "${key || k}" không hợp lệ (không chứa khoảng trắng).` };
        }
        if (v === null || v === undefined || typeof v === "object") {
          return { headers: {}, error: `Giá trị header "${key}" phải là chuỗi hoặc số.` };
        }
        out[key] = String(v).trim();
      }
      return { headers: out, error: "" };
    } catch {
      return { headers: {}, error: "JSON headers không hợp lệ." };
    }
  }
  const out: Record<string, string> = {};
  for (const line of raw.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const idx = line.indexOf(":");
    if (idx <= 0) {
      return { headers: {}, error: "Mỗi dòng header cần dạng Tên-Header: giá trị" };
    }
    const name = line.slice(0, idx).trim();
    const val = line.slice(idx + 1).trim();
    if (!name || /\s/.test(name)) {
      return { headers: {}, error: `Tên header "${name || line}" không hợp lệ (không chứa khoảng trắng).` };
    }
    out[name] = val;
  }
  return { headers: out, error: "" };
}

export interface ProviderFormState {
  id: string;
  name: string;
  prefix: string;
  base_url: string;
  protocol: string;
  auth_mode: string;
  billing_mode: string;
  status: string;
  topup_url: string;
  manage_url: string;
  plan_name: string;
  quota_limit: string;
  max_requests_per_turn: string;
  allow_requests_per_turn: string;
  turn_limit_scope: TurnLimitScope;
  turn_limit_error_patterns: string;
  ua_mode: UaMode;
  user_agent: string;
  extra_headers_text: string;
  prompt_rules_text: string;
  supports_chat_tools_with_reasoning: TriBoolChoice;
  raw_extra: Record<string, unknown>;
  raw_protocol_capabilities: Record<string, unknown>;
}

export type ProviderFieldKey = Exclude<keyof ProviderFormState, "raw_extra" | "raw_protocol_capabilities">;

export interface LegFormState {
  id: string;
  provider_id: string;
  name: string;
  model_id: string;
  enabled: boolean;
  max_context: string;
  allow_context_up_to: string;
  max_output: string;
  allow_output_up_to: string;
  max_requests_per_turn: string;
  allow_requests_per_turn: string;
  turn_limit_scope: TurnLimitScope;
  capabilities: LegCapsMap;
  supports_chat_tools_with_reasoning: TriBoolChoice;
  raw_protocol_capabilities: Record<string, unknown>;
  error_script_preset: ErrorPresetKey;
  error_script: NhErrorScriptMap;
  antigravity_enabled: boolean;
  antigravity_alias: string;
  antigravity_display_name: string;
  antigravity_roles: string;
  raw_antigravity_config: Record<string, unknown>;
  copy_keys_from_leg_id: string;
  copy_provider_keys: boolean;
}

export type LegFieldKey =
  | "name"
  | "model_id"
  | "max_context"
  | "allow_context_up_to"
  | "max_output"
  | "allow_output_up_to"
  | "max_requests_per_turn"
  | "allow_requests_per_turn"
  | "turn_limit_scope"
  | "supports_chat_tools_with_reasoning"
  | "antigravity_alias"
  | "antigravity_display_name"
  | "antigravity_roles";

export function syncTurnLimitPair(prevMax: string, prevAllow: string, nextMax: string): string {
  const trimmed = nextMax.trim();
  if (trimmed === "") return "";
  const m = Number(trimmed);
  if (!Number.isInteger(m) || m < 1) return prevAllow;
  const defNext = String(Math.max(1, m - 2));
  const oldM = Number(prevMax.trim());
  const oldDef = Number.isInteger(oldM) && oldM >= 1 ? String(Math.max(1, oldM - 2)) : "";
  const curAllow = prevAllow.trim();
  if (curAllow === "" || curAllow === oldDef || Number(curAllow) > m) return defNext;
  return prevAllow;
}

export function validateTurnLimitPair(maxRaw: string, allowRaw: string): { maxErr: string; allowErr: string } {
  const mTrim = maxRaw.trim();
  const aTrim = allowRaw.trim();
  const m = mTrim === "" ? null : Number(mTrim);
  const a = aTrim === "" ? null : Number(aTrim);
  const mBad = m !== null && (!Number.isInteger(m) || m < 1);
  const aBad = a !== null && (!Number.isInteger(a) || a < 1);
  const maxErr = mBad ? "Phải là số nguyên >= 1" : "";
  let allowErr = aBad ? "Phải là số nguyên >= 1" : "";
  if (!allowErr && m === null && a !== null) {
    allowErr = "Cần nhập giới hạn tối đa trước";
  } else if (!maxErr && !allowErr && m !== null && a !== null && a > m) {
    allowErr = `Không vượt quá giới hạn tối đa (${m})`;
  }
  return { maxErr, allowErr };
}

export function renderProviderDialogs(opts: {
  provForm: ProviderFormState;
  provIsEdit: boolean;
  provHasLegs: boolean;
  legForm: LegFormState;
  legIsEdit: boolean;
  probedModels: string[];
  cloneKeyCount: number;
  providerKeyOptions: Array<{ value: string; label: string }>;
  keyTargetLegId: string;
  keyTargetLegLabel?: string;
  keyEditCredId?: string;
  keyLabel: string;
  keySecret: string;
  keyMaxTurns?: string;
  keyAllowTurns?: string;
  keyTurnLimitScope?: TurnLimitScope;
  keyCopyFromId: string;
  keyStatus?: string;
  deleteConfirmTitle: string;
  busy: boolean;
  onProvField: (k: ProviderFieldKey, v: string) => void;
  onProvSave: () => void;
  onProvDelete: () => void;
  onProvClose: () => void;
  onLegField: (k: LegFieldKey, v: string) => void;
  onLegEnabledToggle: (checked: boolean) => void;
  onLegAntigravityToggle: (checked: boolean) => void;
  onLegCapChange: (k: LegCapKey, mode: "allow" | "block") => void;
  onLegCopyKeysToggle: (checked: boolean) => void;
  onLegErrorPresetChange: (preset: ErrorPresetKey) => void;
  scriptDlgOpen: boolean;
  turnLimitEligible: boolean;
  legKeyCount: number;
  onOpenErrorScript: () => void;
  onSaveErrorScript: (preset: ErrorPresetKey, script: NhErrorScriptMap) => void;
  onCloseErrorScript: () => void;
  onLegSave: () => void;
  onLegDelete: () => void;
  onLegClose: () => void;
  onProbeModels: () => void;
  onKeyField: (k: "label" | "secret" | "max_requests_per_turn" | "allow_requests_per_turn" | "turn_limit_scope", v: string) => void;
  onKeyCopyFromChange: (credId: string) => void;
  onKeyStatusToggle?: (active: boolean) => void;
  onKeySave: () => void;
  onKeyClose: () => void;
  onDeleteKeyConfirm: () => void;
  onDeleteKeyCancel: () => void;
}) {
  const pf = opts.provForm;
  const legacy = pf.raw_extra.buffered_stream_recovery === true;
  const duration = pf.raw_extra.buffered_stream_max_duration_s;
  const seconds = typeof duration === "number" && Number.isInteger(duration) && duration >= 1 && duration <= 3600 ? duration : 240;
  const lf = opts.legForm;
  const keyEditId = String(opts.keyEditCredId || "");
  const keyMax = String(opts.keyMaxTurns ?? "");
  const keyAllow = String(opts.keyAllowTurns ?? "");
  const keyScope: TurnLimitScope = opts.keyTurnLimitScope === "session" ? "session" : "turn";
  const mc = Number(lf.max_context);
  const ac = Number(lf.allow_context_up_to);
  const mo = Number(lf.max_output);
  const ao = Number(lf.allow_output_up_to);
  const mcErr = !Number.isInteger(mc) || mc <= 0 ? "Phải là số nguyên > 0" : "";
  const acErr = !Number.isInteger(ac) || ac <= 0
    ? "Phải là số nguyên > 0"
    : (!mcErr && ac > mc ? `Không vượt quá Max context (${mc})` : "");
  const moErr = !Number.isInteger(mo) || mo <= 0 ? "Phải là số nguyên > 0" : "";
  const aoErr = !Number.isInteger(ao) || ao <= 0
    ? "Phải là số nguyên > 0"
    : (!moErr && ao > mo ? `Không vượt quá Max output (${mo})` : "");
  const provTurnErr = validateTurnLimitPair(pf.max_requests_per_turn, pf.allow_requests_per_turn);
  const legTurnErr = validateTurnLimitPair(lf.max_requests_per_turn, lf.allow_requests_per_turn);
  const keyTurnErr = validateTurnLimitPair(keyMax, keyAllow);
  const headersParsed = parseExtraHeadersText(pf.extra_headers_text);
  const promptRulesErr = parsePromptRulesText(pf.prompt_rules_text).error;
  const provInvalid = !pf.name.trim() || !pf.base_url.trim()
    || Boolean(provTurnErr.maxErr || provTurnErr.allowErr || headersParsed.error || promptRulesErr);
  const legInvalid = !lf.model_id.trim() || Boolean(mcErr || acErr || moErr || aoErr || legTurnErr.maxErr || legTurnErr.allowErr);
  const keyInvalid = Boolean(keyTurnErr.maxErr || keyTurnErr.allowErr) || (!keyEditId && !opts.keyCopyFromId && !opts.keySecret.trim());
  const copySwitchLabel = lf.copy_keys_from_leg_id
    ? `Sao chép ${opts.cloneKeyCount} key từ leg gốc (${lf.copy_keys_from_leg_id}) sang leg mới`
    : `Gắn sẵn ${opts.cloneKeyCount} key hiện có của Provider này`;
  const protocolOptions = getProtocolSelectOptions(pf.protocol);
  const protoInfo = getProtocolDisplayInfo(pf.protocol);
  const urlPreview = previewProviderUrls(pf.base_url, pf.protocol, pf.auth_mode);
  const errorRows: Array<{ key: ErrorClassKey; label: string }> = [
    { key: "5xx", label: "5xx" }, { key: "429", label: "429" }, { key: "timeout", label: "Timeout" },
    { key: "stream_error", label: "Stream đứt" }, { key: "key_exhausted", label: "Key hết hạn mức" },
    { key: "4xx", label: "4xx" }, { key: "turn_limit", label: "Hết lượt" },
  ];

  return html`
    <nh-dialog
      id="prov-dlg"
      size="wide"
      closedby="closerequest"
      heading=${opts.provIsEdit ? `Sửa Provider: ${pf.name}` : "Thêm Provider mới"}
      .body=${html`<div class="nh-stack">
        <div class="nh-grid-2">
          <nh-form-field label="Tên Provider" required .value=${pf.name} @nh-input=${(e: CustomEvent) => opts.onProvField("name", e.detail.value)}></nh-form-field>
          <nh-form-field label="Ký hiệu Prefix" monospace placeholder="A, B..." .value=${pf.prefix} @nh-input=${(e: CustomEvent) => opts.onProvField("prefix", e.detail.value)}></nh-form-field>
          <nh-form-field label="Base URL" type="url" monospace required placeholder=${protoInfo.placeholderUrl} hint="Nhập domain gốc, /v1, hoặc URL endpoint đầy đủ." .value=${pf.base_url} @nh-input=${(e: CustomEvent) => opts.onProvField("base_url", e.detail.value)}></nh-form-field>
          <nh-select label="Giao thức" hint=${protoInfo.hint} .options=${protocolOptions} .value=${pf.protocol} @nh-change=${(e: CustomEvent) => opts.onProvField("protocol", e.detail.value)}></nh-select>
          <nh-select label="Thanh toán" .options=${[{ value: "topup", label: "Top-up (Nạp tiền)" }, { value: "subscription", label: "Subscription (Gói tháng)" }]} .value=${pf.billing_mode} @nh-change=${(e: CustomEvent) => opts.onProvField("billing_mode", e.detail.value)}></nh-select>
          <nh-select label="Xác thực" .options=${[{ value: "api_key", label: "API Key" }, { value: "oauth", label: "OAuth" }, { value: "both", label: "Cả hai (Both)" }]} .value=${pf.auth_mode} @nh-change=${(e: CustomEvent) => opts.onProvField("auth_mode", e.detail.value)}></nh-select>
          <nh-form-field label="Link nạp tiền / quản trị" type="url" monospace .value=${pf.billing_mode === "topup" ? pf.topup_url : pf.manage_url} @nh-input=${(e: CustomEvent) => opts.onProvField(pf.billing_mode === "topup" ? "topup_url" : "manage_url", e.detail.value)}></nh-form-field>
          ${pf.billing_mode === "subscription"
            ? html`<nh-form-field label="Hạn mức gói (số)" type="number" .value=${pf.quota_limit} @nh-input=${(e: CustomEvent) => opts.onProvField("quota_limit", e.detail.value)}></nh-form-field>`
            : nothing}
        </div>
        <nh-select
          label="Reasoning kèm Tools (Chat API)"
          hint="supports_chat_tools_with_reasoning — Mặc định OpenAI Chat tắt; bật nếu upstream hỗ trợ reasoning_effort cùng tools"
          .options=${PROV_REASONING_TOOLS_OPTIONS}
          .value=${pf.supports_chat_tools_with_reasoning}
          @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onProvField("supports_chat_tools_with_reasoning", e.detail.value)}
        ></nh-select>
        <div class="nh-turn-limit-box">
          <span>Chọn cách trả stream tại <a href="#clients" target="_blank" rel="noopener">Clients → Bảo vệ phiên</a> (thẻ mới).
            ${pf.id ? html`Chọn ứng dụng rồi tìm Provider <code>${pf.id}</code>.` : nothing}</span>
          ${"buffered_stream_recovery" in pf.raw_extra || duration !== undefined ? html`<span class="nh-kpi-sub">Cấu hình cũ đang ${legacy ? "bật" : "tắt"} đệm
            (${seconds} giây). Cờ chỉ có hiệu lực khi hồ sơ chưa có stream và không có quy tắc quản trị khớp. Lưu Provider giữ nguyên cấu hình này.</span>` : nothing}
        </div>
        <div class="nh-turn-limit-box">
          <div class="nh-grid-2">
            <nh-form-field label="Giới hạn lượt/prompt tối đa (max)" type="number" placeholder="Để trống = không giới hạn" hint="Ví dụ: 20 lượt" error=${provTurnErr.maxErr} .value=${pf.max_requests_per_turn} @nh-input=${(e: CustomEvent) => opts.onProvField("max_requests_per_turn", e.detail.value)}></nh-form-field>
            <nh-form-field label="Ngưỡng xoay sớm (allow, mặc định max-2)" type="number" placeholder="Tự động max - 2" hint="Áp dụng chung toàn bộ leg thuộc Provider" error=${provTurnErr.allowErr} .value=${pf.allow_requests_per_turn} @nh-input=${(e: CustomEvent) => opts.onProvField("allow_requests_per_turn", e.detail.value)}></nh-form-field>
          </div>
          <div class="nh-turn-limit-box__scope">
            <nh-segmented
              size="sm"
              label="Phạm vi giới hạn lượt"
              .options=${TURN_SCOPE_OPTIONS}
              .value=${pf.turn_limit_scope || "turn"}
              @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onProvField("turn_limit_scope", e.detail.value)}
            ></nh-segmented>
          </div>
        </div>
        <div class="nh-grid-2">
          <nh-select
            label="Chế độ User-Agent"
            hint="passthrough: giữ UA client; fallback: thay khi thiếu/SDK thô; override: ép UA cấu hình"
            .options=${UA_MODE_OPTIONS}
            .value=${pf.ua_mode || "passthrough"}
            @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onProvField("ua_mode", e.detail.value)}
          ></nh-select>
          <nh-form-field
            label="User-Agent cấu hình"
            monospace
            placeholder="vd: HermesAgent/1.0"
            hint="Để trống để giữ UA client. Hook đặt UA được ưu tiên hơn Provider."
            .value=${pf.user_agent}
            @nh-input=${(e: CustomEvent) => opts.onProvField("user_agent", e.detail.value)}
          ></nh-form-field>
        </div>
        <nh-form-field
          kind="textarea"
          monospace
          label="Headers tùy chỉnh (mỗi dòng Tên: giá trị)"
          placeholder="X-Custom-Header: value&#10;Accept-Language: vi-VN"
          hint="Hỗ trợ từng dòng Tên: giá trị hoặc JSON object; auth/hop-by-hop headers bị bỏ qua ở backend"
          error=${headersParsed.error}
          .value=${pf.extra_headers_text}
          @nh-input=${(e: CustomEvent) => opts.onProvField("extra_headers_text", e.detail.value)}
        ></nh-form-field>
        <nh-form-field
          kind="textarea"
          monospace
          label="Thay câu prompt (JSON)"
          placeholder='[{"find": "câu client tự chèn", "replace": "", "scope": "system"}]'
          hint="Tìm chuỗi literal (phân biệt hoa thường) trong prompt gửi tới provider này và thay bằng replace (rỗng = xóa). deduplicate: true khử trùng toàn scope, giữ replace có sẵn hoặc thay find đầu tiên; mặc định tắt. scope system: chỉ system/developer; all: thêm tin nhắn user. Không sửa assistant, tool, reasoning. Có thể làm miss prompt cache."
          error=${promptRulesErr}
          .value=${pf.prompt_rules_text}
          @nh-input=${(e: CustomEvent) => opts.onProvField("prompt_rules_text", e.detail.value)}
        ></nh-form-field>
        <div class="nh-url-preview" aria-live="polite">
          <div class="nh-url-preview__head">
            <span>URL &amp; Header thực tế router sẽ gửi</span>
            ${urlPreview.isExample ? html`<span class="nh-url-preview__tag">Ví dụ theo ${protoInfo.shortName}</span>` : nothing}
          </div>
          ${urlPreview.invalidUrl
            ? html`<div class="nh-url-preview__err">Base URL chưa hợp lệ (cần bắt đầu bằng http:// hoặc https://).</div>`
            : html`
              <div class="nh-url-preview__row">
                <span class="nh-url-preview__method">POST</span>
                <code class="nh-url-preview__code">${urlPreview.requestUrl}</code>
              </div>
              ${urlPreview.streamUrl
                ? html`<div class="nh-url-preview__row">
                    <span class="nh-url-preview__method">SSE</span>
                    <code class="nh-url-preview__code">${urlPreview.streamUrl}</code>
                  </div>`
                : nothing}
              <div class="nh-url-preview__row">
                <span class="nh-url-preview__method">GET</span>
                <code class="nh-url-preview__code">${urlPreview.probeUrl}</code>
              </div>
              <div class="nh-url-preview__row">
                <span class="nh-url-preview__method">Auth</span>
                <code class="nh-url-preview__code">${urlPreview.authHeaderSummary}</code>
              </div>
            `}
          ${urlPreview.warnings.map((w) => html`<div class="nh-url-preview__warn">${w}</div>`)}
        </div>
        <nh-form-field kind="textarea" label="Mẫu lỗi hết lượt tùy chỉnh (mỗi dòng 1 chuỗi hoặc re:...)" placeholder="max turns exceeded&#10;re:turn_limit.*reached" hint="Dùng để phát hiện reactive khi upstream trả lỗi vượt lượt" .value=${pf.turn_limit_error_patterns} @nh-input=${(e: CustomEvent) => opts.onProvField("turn_limit_error_patterns", e.detail.value)}></nh-form-field>
        ${opts.provIsEdit
          ? html`<nh-form-field
              kind="switch"
              label="Provider đang hoạt động (tắt = cổng chặn toàn bộ leg)"
              .checked=${pf.status === "active"}
              @nh-change=${(e: CustomEvent<{ checked: boolean }>) => opts.onProvField("status", e.detail.checked ? "active" : "paused")}
            ></nh-form-field>`
          : nothing}
        ${opts.provIsEdit
          ? html`<nh-danger-zone heading="Xóa Provider" description="Xóa vĩnh viễn provider khỏi catalog." action-label="Xóa Provider" ?locked=${opts.provHasLegs} lock-reason="Cần xóa hết leg thuộc provider này trước." @nh-danger-confirm=${opts.onProvDelete}></nh-danger-zone>`
          : nothing}
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onProvClose}></nh-button>
        <nh-button variant="primary" label=${opts.provIsEdit ? "Lưu Provider" : "Tạo Provider"} ?loading=${opts.busy} ?disabled=${provInvalid} @nh-click=${opts.onProvSave}></nh-button>
      `}
      @nh-dialog-close=${opts.onProvClose}
    ></nh-dialog>

    <nh-dialog
      id="leg-dlg"
      size="wide"
      closedby="closerequest"
      heading=${opts.legIsEdit ? `Sửa Leg: ${lf.id}` : (lf.copy_keys_from_leg_id ? `Nhân bản Leg từ ${lf.copy_keys_from_leg_id}` : "Thêm Leg mới")}
      .body=${html`<div class="nh-stack">
        <nh-form-field label="Tên hiển thị" .value=${lf.name} @nh-input=${(e: CustomEvent) => opts.onLegField("name", e.detail.value)}></nh-form-field>
        <div class="nh-row-wrap" style="align-items:flex-end;">
          <div style="flex:1;min-width:12rem;">
            <nh-form-field label="Model ID" monospace required .value=${lf.model_id} @nh-input=${(e: CustomEvent) => opts.onLegField("model_id", e.detail.value)}></nh-form-field>
          </div>
          <nh-popover
            mode="dropdown"
            trigger-label="Lấy từ API ▾"
            searchable
            .items=${opts.probedModels.map((m) => ({ id: m, label: m }))}
            @nh-popover-toggle=${(e: CustomEvent<{ open: boolean }>) => { if (e.detail.open) opts.onProbeModels(); }}
            @nh-popover-select=${(e: CustomEvent<{ id: string }>) => opts.onLegField("model_id", e.detail.id)}
          ></nh-popover>
        </div>
        <div class="nh-grid-2">
          <nh-form-field label="Max context tối đa (token)" type="number" error=${mcErr} .value=${lf.max_context} @nh-input=${(e: CustomEvent) => opts.onLegField("max_context", e.detail.value)}></nh-form-field>
          <nh-form-field label="Cổng cho phép context tới" type="number" hint="Request vượt ngưỡng sẽ bị chặn ở AND-Gate" error=${acErr} .value=${lf.allow_context_up_to} @nh-input=${(e: CustomEvent) => opts.onLegField("allow_context_up_to", e.detail.value)}></nh-form-field>
          <nh-form-field label="Max output tối đa (token)" type="number" error=${moErr} .value=${lf.max_output} @nh-input=${(e: CustomEvent) => opts.onLegField("max_output", e.detail.value)}></nh-form-field>
          <nh-form-field label="Cổng cho phép output tới" type="number" hint="Request đòi max_tokens vượt ngưỡng sẽ bị chặn" error=${aoErr} .value=${lf.allow_output_up_to} @nh-input=${(e: CustomEvent) => opts.onLegField("allow_output_up_to", e.detail.value)}></nh-form-field>
        </div>
        <div class="nh-turn-limit-box">
          <div class="nh-grid-2">
            <nh-form-field label="Giới hạn lượt/prompt tối đa (max)" type="number" placeholder="Để trống = theo Provider/không giới hạn" error=${legTurnErr.maxErr} .value=${lf.max_requests_per_turn} @nh-input=${(e: CustomEvent) => opts.onLegField("max_requests_per_turn", e.detail.value)}></nh-form-field>
            <nh-form-field label="Ngưỡng xoay sớm (allow, mặc định max-2)" type="number" placeholder="Tự động max - 2" error=${legTurnErr.allowErr} .value=${lf.allow_requests_per_turn} @nh-input=${(e: CustomEvent) => opts.onLegField("allow_requests_per_turn", e.detail.value)}></nh-form-field>
          </div>
          <div class="nh-turn-limit-box__scope">
            <nh-segmented
              size="sm"
              label="Phạm vi giới hạn lượt"
              .options=${TURN_SCOPE_OPTIONS}
              .value=${lf.turn_limit_scope || "turn"}
              @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onLegField("turn_limit_scope", e.detail.value)}
            ></nh-segmented>
          </div>
        </div>
        ${opts.legIsEdit
          ? html`<nh-form-field
              kind="switch"
              label="Cho phép Leg tham gia định tuyến"
              .checked=${lf.enabled}
              @nh-change=${(e: CustomEvent<{ checked: boolean }>) => opts.onLegEnabledToggle(Boolean(e.detail.checked))}
            ></nh-form-field>`
          : nothing}
        <div class="nh-stack">
          <span class="nh-kpi-sub" style="font-weight:600;">Năng lực Model &amp; Cổng (AND Gate)</span>
          <div class="nh-grid-2">
            ${LEG_CAP_KEYS.map((k) => {
              const meta = LEG_CAP_META[k];
              return html`<div class="nh-cap-gate-row">
                <div class="nh-cap-gate-row__info">
                  <span class="nh-cap-gate-row__name">${meta.name}</span>
                  <span class="nh-cap-gate-row__desc">${meta.desc}</span>
                </div>
                <nh-segmented
                  size="sm"
                  variant="allow-block"
                  label=${`Cổng ${meta.name} (${meta.desc})`}
                  .value=${lf.capabilities[k]?.mode === "allow" ? "allow" : "block"}
                  @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onLegCapChange(k, e.detail.value === "allow" ? "allow" : "block")}
                ></nh-segmented>
              </div>`;
            })}
          </div>
        </div>
        <nh-select
          label="Reasoning kèm Tools (Chat API)"
          hint="Ghi đè riêng cho model/leg này (Mặc định = kế thừa từ Provider)"
          .options=${LEG_REASONING_TOOLS_OPTIONS}
          .value=${lf.supports_chat_tools_with_reasoning}
          @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onLegField("supports_chat_tools_with_reasoning", e.detail.value)}
        ></nh-select>
        <fieldset class="nh-turn-limit-box">
          <legend>Kịch bản lỗi</legend>
          <nh-select
            label="Preset mặc định"
            .options=${[
              { value: "standard", label: "Chuẩn" },
              { value: "persistent", label: "Kiên trì" },
              { value: "fail_fast", label: "Dừng ngay" },
              { value: "custom", label: "Tùy chỉnh" },
            ]}
            .value=${lf.error_script_preset}
            @nh-change=${(e: CustomEvent<{ value: ErrorPresetKey }>) => opts.onLegErrorPresetChange(e.detail.value)}
          ></nh-select>
          <div class="nh-error-script-summary__scroll" role="region" tabindex="0" aria-label="Các lớp lỗi và hành động mặc định">
            <table class="nh-error-script-summary__table">
              <caption class="sr-only">Kịch bản xử lý mặc định theo lớp lỗi</caption>
              <thead><tr><th scope="col">Lớp lỗi</th><th scope="col">Chuỗi hành động</th></tr></thead>
              <tbody>${errorRows.map((row) => html`<tr>
                <th scope="row">${row.label}</th>
                <td><div class="nh-error-script-summary__actions">${((lf.error_script[row.key] || []) as ErrorScriptStep[]).map((step) => {
                  const action = step.action === "retry" ? `Thử lại ×${step.times ?? 1}`
                    : step.action === "cooldown_key" ? `Cooldown key ${step.seconds ?? 15}s`
                      : step.action === "mark_key_dead" ? "Đánh dấu key chết"
                        : step.action === "next_key" ? "Key kế"
                          : step.action === "next_leg" ? "Leg kế" : step.action === "stop" ? "Dừng" : step.action;
                  return html`<nh-badge size="xs" variant="neutral">${action}</nh-badge>`;
                })}</div></td>
              </tr>`)}</tbody>
            </table>
          </div>
          <p class="nh-kpi-sub" style="margin:0;">Bảng thể hiện cấu hình hiện tại. Dùng trình sửa để đổi thứ tự, tham số và quy tắc chi tiết.</p>
          <nh-button
            variant="secondary"
            label="Sửa chi tiết từng lớp lỗi…"
            @nh-click=${opts.onOpenErrorScript}
          ></nh-button>
        </fieldset>
        <details ?open=${lf.antigravity_enabled}>
          <summary class="nh-kpi-sub" style="cursor:pointer;font-weight:600;">Google Antigravity (BYOM)</summary>
          <div class="nh-stack" style="margin-top:0.5rem;">
            <nh-form-field
              kind="switch"
              label="Xuất model này sang Antigravity BYOM picker"
              .checked=${lf.antigravity_enabled}
              @nh-change=${(e: CustomEvent<{ checked: boolean }>) => opts.onLegAntigravityToggle(Boolean(e.detail.checked))}
            ></nh-form-field>
            <div class="nh-grid-2">
              <nh-form-field label="Alias trên Antigravity" placeholder="Để trống = slug từ model_id" .value=${lf.antigravity_alias} @nh-input=${(e: CustomEvent) => opts.onLegField("antigravity_alias", e.detail.value)}></nh-form-field>
              <nh-form-field label="Tên hiển thị (BYOM)" placeholder="Để trống = tên Leg" .value=${lf.antigravity_display_name} @nh-input=${(e: CustomEvent) => opts.onLegField("antigravity_display_name", e.detail.value)}></nh-form-field>
            </div>
            <nh-form-field label="Vai trò (roles, ngăn cách dấu phẩy)" placeholder="orchestrator,executor" .value=${lf.antigravity_roles} @nh-input=${(e: CustomEvent) => opts.onLegField("antigravity_roles", e.detail.value)}></nh-form-field>
          </div>
        </details>
        ${!opts.legIsEdit && opts.cloneKeyCount > 0
          ? html`<nh-form-field
              kind="switch"
              label=${copySwitchLabel}
              .checked=${lf.copy_provider_keys}
              @nh-change=${(e: CustomEvent<{ checked: boolean }>) => opts.onLegCopyKeysToggle(Boolean(e.detail.checked))}
            ></nh-form-field>`
          : nothing}
        <p class="nh-kpi-sub" style="margin:0;">Thứ tự ưu tiên gọi giữa các Model được sắp xếp tại tab Studio.</p>
        ${opts.legIsEdit
          ? html`<nh-danger-zone heading="Xóa Leg" description="Gỡ vĩnh viễn leg khỏi catalog." action-label="Xóa Leg" @nh-danger-confirm=${opts.onLegDelete}></nh-danger-zone>`
          : nothing}
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onLegClose}></nh-button>
        <nh-button variant="primary" label=${opts.legIsEdit ? "Lưu Leg" : "Tạo Leg"} ?loading=${opts.busy} ?disabled=${legInvalid} @nh-click=${opts.onLegSave}></nh-button>
      `}
      @nh-dialog-close=${opts.onLegClose}
    ></nh-dialog>

    <nh-error-script-dialog
      ?open=${opts.scriptDlgOpen}
      leg-id=${lf.id || "Leg mới"}
      provider-id=${lf.provider_id}
      provider-label=${opts.provForm.name}
      model-id=${lf.model_id}
      key-count=${opts.legKeyCount}
      ?turn-limit-eligible=${opts.turnLimitEligible}
      .presetLibrary=${errorScriptLibrary}
      .preset=${lf.error_script_preset}
      .script=${lf.error_script}
      @nh-close=${opts.onCloseErrorScript}
      @nh-save-script=${(e: CustomEvent<{ preset: ErrorPresetKey; script: NhErrorScriptMap }>) => opts.onSaveErrorScript(e.detail.preset, e.detail.script)}
    ></nh-error-script-dialog>

    <nh-dialog
      id="key-dlg"
      closedby="closerequest"
      heading=${keyEditId ? "Sửa API Key" : `Thêm API Key cho ${opts.keyTargetLegLabel || opts.keyTargetLegId}`}
      .body=${html`<div class="nh-stack">
        ${!keyEditId && opts.providerKeyOptions.length > 0
          ? html`<nh-select
              label="Chép nhanh Key đã có trong Provider"
              .options=${[{ value: "", label: "Nhập key mới..." }, ...opts.providerKeyOptions]}
              .value=${opts.keyCopyFromId}
              @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onKeyCopyFromChange(e.detail.value)}
            ></nh-select>`
          : nothing}
        <nh-form-field label="Nhãn key" placeholder="vd: Key Chính #1" .value=${opts.keyLabel} @nh-input=${(e: CustomEvent) => opts.onKeyField("label", e.detail.value)}></nh-form-field>
        ${!keyEditId && !opts.keyCopyFromId
          ? html`<div class="nh-form-field">
              <div class="nh-form-field__label-row">
                <label class="nh-form-field__label">Giá trị API Key *</label>
              </div>
              <nh-masked-secret kind="input" label="Giá trị API Key" placeholder="sk-..." .value=${opts.keySecret} .copyable=${false} @nh-input=${(e: CustomEvent) => opts.onKeyField("secret", e.detail.value)}></nh-masked-secret>
            </div>`
          : (!keyEditId ? html`<p class="nh-kpi-sub" style="margin:0;">Key sẽ được sao chép mã hóa trực tiếp trên server mà không cần nhập lại chuỗi bí mật.</p>` : nothing)}
        ${keyEditId || !opts.keyCopyFromId
          ? html`<div class="nh-turn-limit-box">
              <div class="nh-grid-2">
                <nh-form-field label="Giới hạn lượt/prompt tối đa (max)" type="number" placeholder="Để trống = không giới hạn" error=${keyTurnErr.maxErr} .value=${keyMax} @nh-input=${(e: CustomEvent) => opts.onKeyField("max_requests_per_turn", e.detail.value)}></nh-form-field>
                <nh-form-field label="Ngưỡng xoay sớm (allow, mặc định max-2)" type="number" placeholder="Tự động max - 2" error=${keyTurnErr.allowErr} .value=${keyAllow} @nh-input=${(e: CustomEvent) => opts.onKeyField("allow_requests_per_turn", e.detail.value)}></nh-form-field>
              </div>
              <div class="nh-turn-limit-box__scope">
                <nh-segmented
                  size="sm"
                  label="Phạm vi giới hạn lượt"
                  .options=${TURN_SCOPE_OPTIONS}
                  .value=${keyScope}
                  @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onKeyField("turn_limit_scope", e.detail.value)}
                ></nh-segmented>
              </div>
            </div>`
          : nothing}
        ${keyEditId
          ? html`<nh-form-field
              kind="switch"
              label="Key đang hoạt động (bật = Kích hoạt lại / Active, tắt = Đã tắt)"
              hint=${(opts.keyStatus || "active") === "active"
                ? "Tắt công tắc nếu muốn tạm ngưng key này."
                : `Trạng thái hiện tại: ${opts.keyStatus} — bật công tắc và Lưu để mở khóa`}
              .checked=${(opts.keyStatus || "active") === "active"}
              @nh-change=${(e: CustomEvent<{ checked: boolean }>) => opts.onKeyStatusToggle?.(Boolean(e.detail.checked))}
            ></nh-form-field>`
          : nothing}
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onKeyClose}></nh-button>
        <nh-button variant="primary" label=${keyEditId ? "Lưu thay đổi" : (opts.keyCopyFromId ? "Chép Key sang Leg này" : "Lưu Key (mã hóa)")} ?loading=${opts.busy} ?disabled=${keyInvalid} @nh-click=${opts.onKeySave}></nh-button>
      `}
      @nh-dialog-close=${opts.onKeyClose}
    ></nh-dialog>

    <nh-dialog
      id="key-del-dlg"
      closedby="closerequest"
      heading="Xóa API Key?"
      .body=${html`<p style="margin:0;font-size:0.8125rem;">Xóa <strong>${opts.deleteConfirmTitle}</strong>? Thao tác không thể hoàn tác.</p>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onDeleteKeyCancel}></nh-button>
        <nh-button variant="danger" label="Xóa Key" ?loading=${opts.busy} @nh-click=${opts.onDeleteKeyConfirm}></nh-button>
      `}
    ></nh-dialog>
  `;
}
