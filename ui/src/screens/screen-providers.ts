import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPatch, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/loading";
import "../components/common/quick-filter";
import "../components/providers/external-link";
import "../components/providers/masked-secret";
import "../components/providers/oauth-row";
import "../components/providers/quota-bar";
import { formatVnd } from "../lib/format-vi";
import { icons } from "../lib/icons";
import { pushToast } from "../lib/toast-bus";
import { renderProviderDialogs, type LegFormState, type ProviderFormState } from "./screen-providers-dialogs";

interface ProviderItem {
  id: string;
  name: string;
  prefix: string;
  base_url: string;
  protocol: string;
  auth_mode: string;
  billing_mode: string;
  status: string;
  topup_url?: string;
  manage_url?: string;
  plan_name?: string;
  quota_unit?: string;
  quota_limit?: number;
  quota_used_api?: number | null;
  reset_day?: number;
  last_balance_vnd?: number | null;
}

interface CredItem {
  id: string;
  cred_type: "api_key" | "oauth";
  label: string;
  masked_value: string;
  oauth_email?: string;
  status: string;
}

interface LegItem {
  id: string;
  provider_id: string;
  name: string;
  model_id: string;
  enabled: boolean;
  max_context: number;
  credentials?: CredItem[];
}

const EMPTY_PROV: ProviderFormState = { id: "", name: "", prefix: "", base_url: "", protocol: "anthropic", auth_mode: "api_key", billing_mode: "topup", topup_url: "", manage_url: "", plan_name: "", quota_limit: "0" };
const EMPTY_LEG: LegFormState = { id: "", provider_id: "", name: "", model_id: "", max_context: "200000" };

@customElement("nh-screen-providers")
export class NhScreenProviders extends LitElement {
  @property({ type: Number }) refreshTick = 0;

  @state() private providers: ProviderItem[] = [];
  @state() private legs: LegItem[] = [];
  @state() private loading = true;
  @state() private error = "";
  @state() private busy = false;
  @state() private query = "";
  @state() private billingFilter = "all";
  @state() private revealed: Record<string, string> = {};
  @state() private provForm: ProviderFormState = { ...EMPTY_PROV };
  @state() private provIsEdit = false;
  @state() private legForm: LegFormState = { ...EMPTY_LEG };
  @state() private legIsEdit = false;
  @state() private probedModels: string[] = [];
  @state() private keyTargetLegId = "";
  @state() private keyLabel = "";
  @state() private keySecret = "";
  @state() private pendingDeleteCred: CredItem | null = null;

  protected createRenderRoot() { return this; }

  connectedCallback() { super.connectedCallback(); void this._load(true); }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) void this._load(false);
  }

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      const cat = await apiGet<{ providers: ProviderItem[]; legs: LegItem[] }>("/api/routing/catalog");
      this.providers = cat.providers ?? [];
      this.legs = cat.legs ?? [];
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      this.loading = false;
    }
  }

  private _showDlg(id: string): void {
    const dlg = this.querySelector<NhDialog>(`#${id}`);
    if (dlg) { if (dlg.hasUpdated) dlg.show(); else void dlg.updateComplete.then(() => dlg.show()); }
  }

  private async _revealKey(credId: string): Promise<void> {
    try {
      const res = await apiPost<{ secret: string }>(`/api/keys/${encodeURIComponent(credId)}/reveal`, { confirmed: true });
      this.revealed = { ...this.revealed, [credId]: res.secret };
    } catch (err) {
      pushToast({ variant: "error", title: "Không mở khóa được key", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _testKey(credId: string): Promise<void> {
    try {
      const res = await apiPost<{ ok?: boolean; error?: string; latency_ms?: number }>(`/api/keys/${encodeURIComponent(credId)}/test`, {});
      pushToast({ variant: res.ok ? "success" : "warning", title: res.ok ? "Key hoạt động bình thường" : `Kết quả probe: ${res.error || "cần kiểm tra"}` });
    } catch (err) {
      pushToast({ variant: "error", title: "Test key thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _probeProvider(pid: string): Promise<void> {
    try {
      const res = await apiPost<{ ok?: boolean; models?: string[]; error?: string }>(`/api/providers/${encodeURIComponent(pid)}/probe`, {});
      if (Array.isArray(res.models)) this.probedModels = res.models;
      pushToast({ variant: res.ok ? "success" : "warning", title: res.ok ? `Đã đồng bộ (${res.models?.length ?? 0} model)` : `Probe: ${res.error || "thất bại"}` });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Probe thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _saveProvider(): Promise<void> {
    this.busy = true;
    try {
      const pf = this.provForm;
      const body = { name: pf.name, prefix: pf.prefix, base_url: pf.base_url, protocol: pf.protocol, auth_mode: pf.auth_mode, billing_mode: pf.billing_mode, topup_url: pf.topup_url, manage_url: pf.manage_url, plan_name: pf.plan_name, quota_limit: Number(pf.quota_limit || 0) };
      if (this.provIsEdit) await apiPatch(`/api/providers/${encodeURIComponent(pf.id)}`, body);
      else await apiPost("/api/providers", body);
      this.querySelector<NhDialog>("#prov-dlg")?.close();
      pushToast({ variant: "success", title: this.provIsEdit ? "Đã lưu Provider" : "Đã tạo Provider" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Lưu Provider thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private async _saveLeg(): Promise<void> {
    this.busy = true;
    try {
      const lf = this.legForm;
      const body = { provider_id: lf.provider_id, name: lf.name || lf.model_id, model_id: lf.model_id, max_context: Number(lf.max_context || 200000) };
      if (this.legIsEdit) await apiPatch(`/api/legs/${encodeURIComponent(lf.id)}`, body);
      else await apiPost("/api/legs", body);
      this.querySelector<NhDialog>("#leg-dlg")?.close();
      pushToast({ variant: "success", title: this.legIsEdit ? "Đã lưu Leg" : "Đã tạo Leg mới" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Lưu Leg thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  render() {
    const q = this.query.trim().toLowerCase();
    const filtered = this.providers.filter((p) => {
      if (this.billingFilter !== "all" && p.billing_mode !== this.billingFilter) return false;
      if (!q) return true;
      return p.name.toLowerCase().includes(q) || this.legs.some((l) => l.provider_id === p.id && l.model_id.toLowerCase().includes(q));
    });

    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Nhà cung cấp &amp; Keys</h1>
          <p class="nh-page-subtitle">${this.providers.length} provider · ${this.legs.length} leg đã khai báo</p>
        </div>
        <nh-button variant="primary" size="sm" label="Thêm Provider" .icon=${icons.plus(14)} @nh-click=${() => {
          this.provForm = { ...EMPTY_PROV };
          this.provIsEdit = false;
          this._showDlg("prov-dlg");
        }}></nh-button>
      </div>

      <nh-quick-filter
        placeholder="Tìm theo tên provider hoặc model..."
        .query=${this.query}
        .activeChip=${this.billingFilter}
        .chips=${[{ value: "all", label: "Tất cả", count: this.providers.length }, { value: "topup", label: "Top-up" }, { value: "subscription", label: "Subscription" }]}
        shown-count=${filtered.length}
        total-count=${this.providers.length}
        unit="provider"
        @nh-filter-change=${(e: CustomEvent) => { this.query = e.detail.query; this.billingFilter = e.detail.chip; }}
        @nh-filter-reset=${() => { this.query = ""; this.billingFilter = "all"; }}
      ></nh-quick-filter>

      ${this.loading && this.providers.length === 0 ? html`<nh-loading variant="skeleton" preset="table-row" rows="3" delay-ms="0"></nh-loading>` : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${!this.loading && filtered.length === 0
        ? html`<nh-empty-state heading="Không có Provider phù hợp" description="Thử xóa bộ lọc hoặc tạo Provider mới." action-label="Thêm Provider" @nh-empty-state-action=${() => { this.provForm = { ...EMPTY_PROV }; this.provIsEdit = false; this._showDlg("prov-dlg"); }}></nh-empty-state>`
        : filtered.map((p) => {
            const pLegs = this.legs.filter((l) => l.provider_id === p.id);
            return html`<section class="nh-card">
              <div class="nh-card__header">
                <div class="nh-row-wrap">
                  <nh-badge size="sm" variant="info" label=${p.prefix}></nh-badge>
                  <strong>${p.name}</strong>
                  <nh-badge size="sm" variant="neutral" label=${p.billing_mode === "topup" ? "Top-up" : "Subscription"}></nh-badge>
                  <nh-badge size="sm" variant=${p.status === "active" ? "success" : "warning"} dot label=${p.status === "active" ? "Đang chạy" : "Tạm dừng"}></nh-badge>
                </div>
                <div class="nh-toolbar">
                  <nh-external-link href=${p.billing_mode === "topup" ? (p.topup_url || "") : (p.manage_url || "")} label=${p.billing_mode === "topup" ? "Nạp tiền" : "Trang gói"}></nh-external-link>
                  <nh-button size="sm" variant="ghost" label="Probe API" .icon=${icons.refresh(13)} @nh-click=${() => void this._probeProvider(p.id)}></nh-button>
                  <nh-button size="sm" variant="secondary" label="+ Leg" @nh-click=${() => { this.legForm = { ...EMPTY_LEG, provider_id: p.id }; this.legIsEdit = false; this.probedModels = []; this._showDlg("leg-dlg"); }}></nh-button>
                  <nh-button size="sm" variant="ghost" label="Sửa" @nh-click=${() => {
                    this.provForm = { id: p.id, name: p.name, prefix: p.prefix, base_url: p.base_url, protocol: p.protocol, auth_mode: p.auth_mode, billing_mode: p.billing_mode, topup_url: p.topup_url || "", manage_url: p.manage_url || "", plan_name: p.plan_name || "", quota_limit: String(p.quota_limit ?? 0) };
                    this.provIsEdit = true;
                    this._showDlg("prov-dlg");
                  }}></nh-button>
                </div>
              </div>
              <div class="nh-kpi-sub">${p.base_url} · ${p.protocol}${p.billing_mode === "topup" && typeof p.last_balance_vnd === "number" ? ` · Số dư ${formatVnd(p.last_balance_vnd)}` : ""}</div>
              ${p.billing_mode === "subscription" ? html`<nh-quota-bar label=${p.plan_name || "Hạn mức gói"} used=${p.quota_used_api ?? 0} limit=${p.quota_limit ?? 0} unit=${p.quota_unit || ""} ?unknown=${!p.quota_limit} reset-text=${p.reset_day ? `Làm mới ngày ${p.reset_day} hàng tháng` : ""}></nh-quota-bar>` : nothing}
              <div class="nh-stack">
                ${pLegs.map((l) => html`<nh-collapsible
                  variant="lane"
                  heading=${`${l.id} · ${l.model_id}`}
                  badge-text=${l.enabled ? "Bật" : "Tắt"}
                  badge-variant=${l.enabled ? "success" : "neutral"}
                  summary-meta=${`${l.credentials?.length ?? 0} key`}
                  .actions=${html`
                    <nh-button size="sm" variant="ghost" label="+ Key" @nh-click=${() => { this.keyTargetLegId = l.id; this.keyLabel = ""; this.keySecret = ""; this._showDlg("key-dlg"); }}></nh-button>
                    <nh-button size="sm" variant="ghost" label="Sửa Leg" @nh-click=${() => { this.legForm = { id: l.id, provider_id: l.provider_id, name: l.name, model_id: l.model_id, max_context: String(l.max_context) }; this.legIsEdit = true; this._showDlg("leg-dlg"); }}></nh-button>
                  `}
                  .body=${html`<div class="nh-stack">
                    ${(l.credentials ?? []).length === 0
                      ? html`<span class="nh-kpi-sub">Chưa gắn API key hoặc OAuth nào.</span>`
                      : (l.credentials ?? []).map((c) => c.cred_type === "oauth"
                          ? html`<nh-oauth-row provider-name=${p.name} account-email=${c.oauth_email || c.label} status=${c.status === "active" ? "connected" : "expired"} @nh-oauth-action=${() => void this._probeProvider(p.id)}></nh-oauth-row>`
                          : html`<div class="nh-between">
                              <div class="nh-row-wrap">
                                <span style="font-size:0.75rem;font-weight:600;">${c.label}</span>
                                <nh-masked-secret kind="secret" server-reveal label=${c.label} .masked=${c.masked_value} .value=${this.revealed[c.id] || ""} @nh-secret-reveal-request=${() => void this._revealKey(c.id)}></nh-masked-secret>
                              </div>
                              <div class="nh-row-wrap">
                                <nh-button size="sm" variant="ghost" label="Test" @nh-click=${() => void this._testKey(c.id)}></nh-button>
                                <nh-button size="sm" variant="ghost" .icon=${icons.trash(13)} icon-only aria-label=${`Xóa key ${c.label}`} @nh-click=${() => { this.pendingDeleteCred = c; this._showDlg("key-del-dlg"); }}></nh-button>
                              </div>
                            </div>`)}
                  </div>`}
                ></nh-collapsible>`)}
              </div>
            </section>`;
          })}

      ${renderProviderDialogs({
        provForm: this.provForm,
        provIsEdit: this.provIsEdit,
        provHasLegs: this.legs.some((l) => l.provider_id === this.provForm.id),
        legForm: this.legForm,
        legIsEdit: this.legIsEdit,
        probedModels: this.probedModels,
        keyTargetLegId: this.keyTargetLegId,
        keyLabel: this.keyLabel,
        keySecret: this.keySecret,
        deleteConfirmTitle: this.pendingDeleteCred?.label ?? "",
        busy: this.busy,
        onProvField: (k, v) => { this.provForm = { ...this.provForm, [k]: v }; },
        onProvSave: () => void this._saveProvider(),
        onProvDelete: () => void apiDelete(`/api/providers/${encodeURIComponent(this.provForm.id)}`)
          .then(() => { this.querySelector<NhDialog>("#prov-dlg")?.close(); pushToast({ variant: "success", title: "Đã xóa Provider" }); void this._load(false); })
          .catch((e) => pushToast({ variant: "error", title: "Xóa Provider thất bại", description: e instanceof Error ? e.message : String(e) })),
        onProvClose: () => this.querySelector<NhDialog>("#prov-dlg")?.close(),
        onLegField: (k, v) => { this.legForm = { ...this.legForm, [k]: v }; },
        onLegSave: () => void this._saveLeg(),
        onLegDelete: () => void apiDelete(`/api/legs/${encodeURIComponent(this.legForm.id)}`)
          .then(() => { this.querySelector<NhDialog>("#leg-dlg")?.close(); pushToast({ variant: "success", title: "Đã xóa Leg" }); void this._load(false); })
          .catch((e) => pushToast({ variant: "error", title: "Xóa Leg thất bại", description: e instanceof Error ? e.message : String(e) })),
        onLegClose: () => this.querySelector<NhDialog>("#leg-dlg")?.close(),
        onProbeModels: () => { if (this.legForm.provider_id) void this._probeProvider(this.legForm.provider_id); },
        onKeyField: (k, v) => { if (k === "label") this.keyLabel = v; else this.keySecret = v; },
        onKeySave: () => void apiPost(`/api/legs/${encodeURIComponent(this.keyTargetLegId)}/keys`, { cred_type: "api_key", label: this.keyLabel || "Key mới", secret: this.keySecret })
          .then(() => { this.querySelector<NhDialog>("#key-dlg")?.close(); pushToast({ variant: "success", title: "Đã lưu API Key" }); void this._load(false); })
          .catch((e) => pushToast({ variant: "error", title: "Lưu Key thất bại", description: e instanceof Error ? e.message : String(e) })),
        onKeyClose: () => this.querySelector<NhDialog>("#key-dlg")?.close(),
        onDeleteKeyConfirm: () => {
          if (!this.pendingDeleteCred) return;
          void apiDelete(`/api/keys/${encodeURIComponent(this.pendingDeleteCred.id)}`)
            .then(() => {
              this.pendingDeleteCred = null;
              this.querySelector<NhDialog>("#key-del-dlg")?.close();
              pushToast({ variant: "success", title: "Đã xóa Key" });
              void this._load(false);
            })
            .catch((e) => pushToast({ variant: "error", title: "Xóa Key thất bại", description: e instanceof Error ? e.message : String(e) }));
        },
        onDeleteKeyCancel: () => { this.pendingDeleteCred = null; this.querySelector<NhDialog>("#key-del-dlg")?.close(); },
      })}
    </div>`;
  }
}
