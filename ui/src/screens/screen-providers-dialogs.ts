import { html, nothing } from "lit";
import "../components/common/button";
import "../components/common/dialog";
import "../components/common/form-field";
import "../components/common/popover";
import "../components/common/select";
import "../components/providers/danger-zone";
import "../components/providers/masked-secret";

export interface ProviderFormState {
  id: string;
  name: string;
  prefix: string;
  base_url: string;
  protocol: string;
  auth_mode: string;
  billing_mode: string;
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
  max_context: string;
}

export function renderProviderDialogs(opts: {
  provForm: ProviderFormState;
  provIsEdit: boolean;
  provHasLegs: boolean;
  legForm: LegFormState;
  legIsEdit: boolean;
  probedModels: string[];
  keyTargetLegId: string;
  keyLabel: string;
  keySecret: string;
  deleteConfirmTitle: string;
  busy: boolean;
  onProvField: (k: keyof ProviderFormState, v: string) => void;
  onProvSave: () => void;
  onProvDelete: () => void;
  onProvClose: () => void;
  onLegField: (k: keyof LegFormState, v: string) => void;
  onLegSave: () => void;
  onLegDelete: () => void;
  onLegClose: () => void;
  onProbeModels: () => void;
  onKeyField: (k: "label" | "secret", v: string) => void;
  onKeySave: () => void;
  onKeyClose: () => void;
  onDeleteKeyConfirm: () => void;
  onDeleteKeyCancel: () => void;
}) {
  const pf = opts.provForm;
  const lf = opts.legForm;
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
          <nh-select label="Giao thức" .options=${[{ value: "anthropic", label: "Anthropic" }, { value: "openai", label: "OpenAI" }, { value: "gemini", label: "Google Gemini" }, { value: "other", label: "Khác (Other)" }]} .value=${pf.protocol} @nh-change=${(e: CustomEvent) => opts.onProvField("protocol", e.detail.value)}></nh-select>
          <nh-select label="Thanh toán" .options=${[{ value: "topup", label: "Top-up (Nạp tiền)" }, { value: "subscription", label: "Subscription (Gói tháng)" }]} .value=${pf.billing_mode} @nh-change=${(e: CustomEvent) => opts.onProvField("billing_mode", e.detail.value)}></nh-select>
          <nh-select label="Xác thực" .options=${[{ value: "api_key", label: "API Key" }, { value: "oauth", label: "OAuth" }, { value: "both", label: "Cả hai (Both)" }]} .value=${pf.auth_mode} @nh-change=${(e: CustomEvent) => opts.onProvField("auth_mode", e.detail.value)}></nh-select>
          <nh-form-field label="Link nạp tiền / quản trị" type="url" monospace .value=${pf.billing_mode === "topup" ? pf.topup_url : pf.manage_url} @nh-input=${(e: CustomEvent) => opts.onProvField(pf.billing_mode === "topup" ? "topup_url" : "manage_url", e.detail.value)}></nh-form-field>
          ${pf.billing_mode === "subscription"
            ? html`<nh-form-field label="Hạn mức gói (số)" type="number" .value=${pf.quota_limit} @nh-input=${(e: CustomEvent) => opts.onProvField("quota_limit", e.detail.value)}></nh-form-field>`
            : nothing}
        </div>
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
      closedby="closerequest"
      heading=${opts.legIsEdit ? `Sửa Leg: ${lf.id}` : "Thêm Leg mới"}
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
        <nh-form-field label="Max context (token)" type="number" .value=${lf.max_context} @nh-input=${(e: CustomEvent) => opts.onLegField("max_context", e.detail.value)}></nh-form-field>
        ${opts.legIsEdit
          ? html`<nh-danger-zone heading="Xóa Leg" description="Gỡ vĩnh viễn leg khỏi catalog." action-label="Xóa Leg" @nh-danger-confirm=${opts.onLegDelete}></nh-danger-zone>`
          : nothing}
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onLegClose}></nh-button>
        <nh-button variant="primary" label=${opts.legIsEdit ? "Lưu Leg" : "Tạo Leg"} ?loading=${opts.busy} ?disabled=${!lf.model_id.trim()} @nh-click=${opts.onLegSave}></nh-button>
      `}
      @nh-dialog-close=${opts.onLegClose}
    ></nh-dialog>

    <nh-dialog
      id="key-dlg"
      closedby="closerequest"
      heading=${`Thêm API Key cho ${opts.keyTargetLegId}`}
      .body=${html`<div class="nh-stack">
        <nh-form-field label="Nhãn key" placeholder="vd: Key Chính #1" .value=${opts.keyLabel} @nh-input=${(e: CustomEvent) => opts.onKeyField("label", e.detail.value)}></nh-form-field>
        <div>
          <div class="nh-kpi-sub" style="margin-bottom:0.25rem;">Giá trị API Key *</div>
          <nh-masked-secret kind="input" label="Giá trị API Key" placeholder="sk-..." .value=${opts.keySecret} ?copyable=${false} @nh-input=${(e: CustomEvent) => opts.onKeyField("secret", e.detail.value)}></nh-masked-secret>
        </div>
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onKeyClose}></nh-button>
        <nh-button variant="primary" label="Lưu Key (mã hóa)" ?loading=${opts.busy} ?disabled=${!opts.keySecret.trim()} @nh-click=${opts.onKeySave}></nh-button>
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
