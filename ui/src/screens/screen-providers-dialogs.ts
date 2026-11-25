import { html, nothing } from "lit";
import "../components/common/button";
import "../components/common/dialog";
import "../components/common/form-field";
import "../components/common/popover";
import "../components/common/segmented";
import "../components/common/select";
import "../components/providers/danger-zone";
import "../components/providers/masked-secret";

export type LegCapKey = "TEXT" | "TOOL" | "VISION" | "IMAGE" | "VIDEO";
export type LegCapsMap = Record<LegCapKey, { supported: boolean; mode: "allow" | "block" }>;
export const LEG_CAP_KEYS: readonly LegCapKey[] = ["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"];
const BASE_PROTOCOL_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "anthropic", label: "Anthropic" },
  { value: "openai", label: "OpenAI" },
  { value: "openai_responses", label: "OpenAI Responses (/v1/responses)" },
  { value: "gemini", label: "Google Gemini" },
  { value: "gemini_v1beta", label: "Google Gemini (v1beta)" },
  { value: "other", label: "Khác (Other)" },
];
export const LEG_CAP_META: Record<LegCapKey, { name: string; desc: string }> = {
  TEXT: { name: "TEXT", desc: "Văn bản" },
  TOOL: { name: "TOOL", desc: "Gọi công cụ" },
  VISION: { name: "VISION", desc: "Đọc ảnh" },
  IMAGE: { name: "IMAGE", desc: "Sinh ảnh" },
  VIDEO: { name: "VIDEO", desc: "Sinh video" },
};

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
}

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
  capabilities: LegCapsMap;
  copy_keys_from_leg_id: string;
  copy_provider_keys: boolean;
}

export type LegFieldKey =
  | "name"
  | "model_id"
  | "max_context"
  | "allow_context_up_to"
  | "max_output"
  | "allow_output_up_to";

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
  keyLabel: string;
  keySecret: string;
  keyCopyFromId: string;
  deleteConfirmTitle: string;
  busy: boolean;
  onProvField: (k: keyof ProviderFormState, v: string) => void;
  onProvSave: () => void;
  onProvDelete: () => void;
  onProvClose: () => void;
  onLegField: (k: LegFieldKey, v: string) => void;
  onLegEnabledToggle: (checked: boolean) => void;
  onLegCapChange: (k: LegCapKey, mode: "allow" | "block") => void;
  onLegCopyKeysToggle: (checked: boolean) => void;
  onLegSave: () => void;
  onLegDelete: () => void;
  onLegClose: () => void;
  onProbeModels: () => void;
  onKeyField: (k: "label" | "secret", v: string) => void;
  onKeyCopyFromChange: (credId: string) => void;
  onKeySave: () => void;
  onKeyClose: () => void;
  onDeleteKeyConfirm: () => void;
  onDeleteKeyCancel: () => void;
}) {
  const pf = opts.provForm;
  const lf = opts.legForm;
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
  const legInvalid = !lf.model_id.trim() || Boolean(mcErr || acErr || moErr || aoErr);
  const copySwitchLabel = lf.copy_keys_from_leg_id
    ? `Sao chép ${opts.cloneKeyCount} key từ leg gốc (${lf.copy_keys_from_leg_id}) sang leg mới`
    : `Gắn sẵn ${opts.cloneKeyCount} key hiện có của Provider này`;
  const protocolOptions =
    pf.protocol && !BASE_PROTOCOL_OPTIONS.some((o) => o.value === pf.protocol)
      ? [...BASE_PROTOCOL_OPTIONS, { value: pf.protocol, label: pf.protocol }]
      : BASE_PROTOCOL_OPTIONS;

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
          <nh-form-field label="Base URL" type="url" monospace required placeholder="https://api.anthropic.com" .value=${pf.base_url} @nh-input=${(e: CustomEvent) => opts.onProvField("base_url", e.detail.value)}></nh-form-field>
          <nh-select label="Giao thức" .options=${protocolOptions} .value=${pf.protocol} @nh-change=${(e: CustomEvent) => opts.onProvField("protocol", e.detail.value)}></nh-select>
          <nh-select label="Thanh toán" .options=${[{ value: "topup", label: "Top-up (Nạp tiền)" }, { value: "subscription", label: "Subscription (Gói tháng)" }]} .value=${pf.billing_mode} @nh-change=${(e: CustomEvent) => opts.onProvField("billing_mode", e.detail.value)}></nh-select>
          <nh-select label="Xác thực" .options=${[{ value: "api_key", label: "API Key" }, { value: "oauth", label: "OAuth" }, { value: "both", label: "Cả hai (Both)" }]} .value=${pf.auth_mode} @nh-change=${(e: CustomEvent) => opts.onProvField("auth_mode", e.detail.value)}></nh-select>
          <nh-form-field label="Link nạp tiền / quản trị" type="url" monospace .value=${pf.billing_mode === "topup" ? pf.topup_url : pf.manage_url} @nh-input=${(e: CustomEvent) => opts.onProvField(pf.billing_mode === "topup" ? "topup_url" : "manage_url", e.detail.value)}></nh-form-field>
          ${pf.billing_mode === "subscription"
            ? html`<nh-form-field label="Hạn mức gói (số)" type="number" .value=${pf.quota_limit} @nh-input=${(e: CustomEvent) => opts.onProvField("quota_limit", e.detail.value)}></nh-form-field>`
            : nothing}
        </div>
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
        <nh-button variant="primary" label=${opts.provIsEdit ? "Lưu Provider" : "Tạo Provider"} ?loading=${opts.busy} ?disabled=${!pf.name.trim() || !pf.base_url.trim()} @nh-click=${opts.onProvSave}></nh-button>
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
            @nh-popover-toggle=${(e: CustomEvent<{ open: boolean }>) => { if (e.detail.open && opts.probedModels.length === 0) opts.onProbeModels(); }}
            @nh-popover-select=${(e: CustomEvent<{ id: string }>) => opts.onLegField("model_id", e.detail.id)}
          ></nh-popover>
        </div>
        <div class="nh-grid-2">
          <nh-form-field label="Max context tối đa (token)" type="number" error=${mcErr} .value=${lf.max_context} @nh-input=${(e: CustomEvent) => opts.onLegField("max_context", e.detail.value)}></nh-form-field>
          <nh-form-field label="Cổng cho phép context tới" type="number" hint="Request vượt ngưỡng sẽ bị chặn ở AND-Gate" error=${acErr} .value=${lf.allow_context_up_to} @nh-input=${(e: CustomEvent) => opts.onLegField("allow_context_up_to", e.detail.value)}></nh-form-field>
          <nh-form-field label="Max output tối đa (token)" type="number" error=${moErr} .value=${lf.max_output} @nh-input=${(e: CustomEvent) => opts.onLegField("max_output", e.detail.value)}></nh-form-field>
          <nh-form-field label="Cổng cho phép output tới" type="number" hint="Request đòi max_tokens vượt ngưỡng sẽ bị chặn" error=${aoErr} .value=${lf.allow_output_up_to} @nh-input=${(e: CustomEvent) => opts.onLegField("allow_output_up_to", e.detail.value)}></nh-form-field>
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

    <nh-dialog
      id="key-dlg"
      closedby="closerequest"
      heading=${`Thêm API Key cho ${opts.keyTargetLegLabel || opts.keyTargetLegId}`}
      .body=${html`<div class="nh-stack">
        ${opts.providerKeyOptions.length > 0
          ? html`<nh-select
              label="Chép nhanh Key đã có trong Provider"
              .options=${[{ value: "", label: "Nhập key mới..." }, ...opts.providerKeyOptions]}
              .value=${opts.keyCopyFromId}
              @nh-change=${(e: CustomEvent<{ value: string }>) => opts.onKeyCopyFromChange(e.detail.value)}
            ></nh-select>`
          : nothing}
        <nh-form-field label="Nhãn key" placeholder="vd: Key Chính #1" .value=${opts.keyLabel} @nh-input=${(e: CustomEvent) => opts.onKeyField("label", e.detail.value)}></nh-form-field>
        ${!opts.keyCopyFromId
          ? html`<div class="nh-form-field">
              <div class="nh-form-field__label-row">
                <label class="nh-form-field__label">Giá trị API Key *</label>
              </div>
              <nh-masked-secret kind="input" label="Giá trị API Key" placeholder="sk-..." .value=${opts.keySecret} .copyable=${false} @nh-input=${(e: CustomEvent) => opts.onKeyField("secret", e.detail.value)}></nh-masked-secret>
            </div>`
          : html`<p class="nh-kpi-sub" style="margin:0;">Key sẽ được sao chép mã hóa trực tiếp trên server mà không cần nhập lại chuỗi bí mật.</p>`}
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onKeyClose}></nh-button>
        <nh-button variant="primary" label=${opts.keyCopyFromId ? "Chép Key sang Leg này" : "Lưu Key (mã hóa)"} ?loading=${opts.busy} ?disabled=${!opts.keyCopyFromId && !opts.keySecret.trim()} @nh-click=${opts.onKeySave}></nh-button>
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
