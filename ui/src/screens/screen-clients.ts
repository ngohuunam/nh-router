import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPatch, apiPost } from "../api/client";
import "../components/clients/assign-cell";
import "../components/common/badge";
import "../components/common/button";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/loading";
import "../components/common/note-box";
import "../components/common/process-bar";
import "../components/common/table";
import "../components/providers/masked-secret";
import {
  applyDraftOpWithState,
  commitActiveDraft,
  discardActiveDraft,
  getActiveDraft,
  type ActiveDraftSession,
} from "../lib/draft-store";
import { icons } from "../lib/icons";
import { pushToast } from "../lib/toast-bus";
import { renderClientDialogs, type ClientRow } from "./screen-clients-dialogs";

const REQ_TYPES = ["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"] as const;

@customElement("nh-screen-clients")
export class NhScreenClients extends LitElement {
  @property({ type: Number }) refreshTick = 0;

  @state() private clients: ClientRow[] = [];
  @state() private templates: Array<{ id: string; name: string }> = [];
  @state() private routingVersion = 1;
  @state() private draft: ActiveDraftSession | null = getActiveDraft();
  @state() private loading = true;
  @state() private error = "";
  @state() private busy = false;
  @state() private addOpen = false;
  @state() private newName = "";
  @state() private newTpl = "";
  @state() private editingClient: ClientRow | null = null;
  @state() private editName = "";

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    window.addEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    void this._load(true);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener("nh-draft-updated", this._onDraftSync as EventListener);
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) {
      void this._load(false);
    }
  }

  private _onDraftSync = (e: CustomEvent<ActiveDraftSession | null>) => {
    this.draft = e.detail;
  };

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      const [cRes, sRes] = await Promise.all([
        apiGet<{ clients: ClientRow[] }>("/api/clients"),
        apiGet<{ version: number; templates: Array<{ id: string; name: string }> }>("/api/routing/state"),
      ]);
      this.clients = cRes.clients ?? [];
      this.templates = sRes.templates ?? [];
      this.routingVersion = sRes.version ?? 1;
      if (!this.newTpl && this.templates.length > 0) this.newTpl = this.templates[0].id;
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      this.loading = false;
    }
  }

  private async _toggleEnabled(c: ClientRow, nextEnabled: boolean): Promise<void> {
    try {
      await apiPatch(`/api/clients/${encodeURIComponent(c.id)}`, { enabled: nextEnabled });
      pushToast({ variant: "success", title: `${nextEnabled ? "Đã bật" : "Đã tắt"} ${c.name}` });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Không cập nhật được trạng thái", description: err instanceof Error ? err.message : String(err) });
      await this._load(false);
    }
  }

  private async _stageAssign(c: ClientRow, rtype: string, tplId: string): Promise<void> {
    if (!c.enabled) return;
    try {
      await applyDraftOpWithState(
        "assign_template",
        { client_id: c.id, type: rtype, template: tplId || null },
        (prev) => {
          prev.client_assignments[c.id] = { ...(prev.client_assignments[c.id] || {}), [rtype]: tplId || null };
          return prev;
        },
        this.routingVersion,
      );
      pushToast({ variant: "info", title: `Đã sửa nháp ${rtype} cho ${c.name}` });
    } catch (err) {
      pushToast({ variant: "error", title: "Lỗi gán template", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private _openDlg(id: string): void {
    const dlg = this.querySelector<NhDialog>(`#${id}`);
    if (dlg) {
      if (dlg.hasUpdated) dlg.show();
      else void dlg.updateComplete.then(() => dlg.show());
    }
  }

  private async _createClient(): Promise<void> {
    this.busy = true;
    try {
      await apiPost("/api/clients", { name: this.newName.trim(), text_tool_template: this.newTpl });
      this.newName = "";
      this.addOpen = false;
      this.querySelector<NhDialog>("#cli-add-dlg")?.close();
      pushToast({ variant: "success", title: "Đã tạo Client mới" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Tạo Client thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _saveEditName(): Promise<void> {
    if (!this.editingClient) return;
    this.busy = true;
    try {
      await apiPatch(`/api/clients/${encodeURIComponent(this.editingClient.id)}`, { name: this.editName.trim() });
      pushToast({ variant: "success", title: "Đã đổi tên Client" });
      await this._load(false);
      this.editingClient = this.clients.find((x) => x.id === this.editingClient?.id) ?? null;
    } catch (err) {
      pushToast({ variant: "error", title: "Đổi tên thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _rotateToken(): Promise<void> {
    if (!this.editingClient) return;
    this.busy = true;
    try {
      await apiPost(`/api/clients/${encodeURIComponent(this.editingClient.id)}/rotate-token`, {});
      pushToast({ variant: "success", title: `Đã xoay vòng token cho ${this.editingClient.name}` });
      await this._load(false);
      this.editingClient = this.clients.find((x) => x.id === this.editingClient?.id) ?? null;
    } catch (err) {
      pushToast({ variant: "error", title: "Không xoay vòng được token", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _deleteClient(): Promise<void> {
    if (!this.editingClient) return;
    this.busy = true;
    try {
      await apiDelete(`/api/clients/${encodeURIComponent(this.editingClient.id)}`);
      this.editingClient = null;
      this.querySelector<NhDialog>("#cli-edit-dlg")?.close();
      pushToast({ variant: "success", title: "Đã xóa Client" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Xóa thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  render() {
    const tplOptions = this.templates.map((t) => ({ value: t.id, label: t.name }));

    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Clients &amp; Gán dây</h1>
          <p class="nh-page-subtitle">Quản lý token truy cập và gán template mặc định theo từng loại request</p>
        </div>
        <nh-button variant="primary" size="sm" label="Thêm Client" .icon=${icons.plus(14)} @nh-click=${() => {
          this.addOpen = true;
          this._openDlg("cli-add-dlg");
        }}></nh-button>
      </div>

      ${this.draft && this.draft.changes_count > 0
        ? html`<nh-process-bar
            variant="draft"
            label=${`Bản nháp có ${this.draft.changes_count} thay đổi chưa Commit`}
            summary=${this.draft.summary_lines.slice(0, 2).join(" · ")}
            .actions=${html`
              <nh-button size="sm" variant="secondary-danger" label="Hủy nháp" @nh-click=${() => void discardActiveDraft()}></nh-button>
              <nh-button size="sm" variant="primary" label="Commit" @nh-click=${() => void this._commit()}></nh-button>
            `}
          ></nh-process-bar>`
        : nothing}

      ${this.loading && this.clients.length === 0 ? html`<nh-loading variant="skeleton" preset="table-row" rows="4" delay-ms="0"></nh-loading>` : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${!this.loading && this.clients.length === 0
        ? html`<nh-empty-state heading="Chưa có Client nào" description="Tạo client để cấp Bearer Token và định tuyến request." action-label="Thêm Client" @nh-empty-state-action=${() => { this.addOpen = true; this._openDlg("cli-add-dlg"); }}></nh-empty-state>`
        : html`<div class="nh-card">
            <nh-table
              caption="Danh sách Client và phân dây template"
              .columns=${[
                {
                  key: "name",
                  label: "Client",
                  rowHeader: true,
                  emphasis: true,
                  render: (c: ClientRow) => html`<span class=${c.enabled ? "" : "nh-client-locked"}>
                    ${c.name}
                    ${c.is_internal ? html` <nh-badge size="xs" variant="info" label="Nội bộ"></nh-badge>` : nothing}
                    ${!c.enabled ? html` <nh-badge size="xs" variant="neutral" label="Đã tắt"></nh-badge>` : nothing}
                  </span>`,
                },
                {
                  key: "enabled",
                  label: "Bật",
                  render: (c: ClientRow) => html`<nh-form-field kind="switch" label="" .checked=${c.enabled} ?disabled=${c.is_internal} @nh-change=${(e: CustomEvent) => void this._toggleEnabled(c, Boolean(e.detail.checked))}></nh-form-field>`,
                },
                ...REQ_TYPES.map((rt) => ({
                  key: rt,
                  label: rt,
                  render: (c: ClientRow) => {
                    const liveVal = c.assignments?.[rt] ?? "";
                    const draftVal = this.draft?.state.client_assignments?.[c.id]?.[rt];
                    const effectiveVal = draftVal !== undefined ? (draftVal ?? "") : liveVal;
                    const changed = draftVal !== undefined && effectiveVal !== liveVal;
                    return html`<div class=${c.enabled ? "" : "nh-client-locked"}>
                      <nh-assign-cell
                        client-id=${c.id}
                        client-name=${c.name}
                        request-type=${rt}
                        .value=${effectiveVal}
                        .options=${tplOptions}
                        ?required=${rt === "TEXT_TOOL"}
                        ?changed=${changed}
                        ?disabled=${!c.enabled}
                        @nh-assign-change=${(e: CustomEvent<{ templateId: string }>) => void this._stageAssign(c, rt, e.detail.templateId)}
                      ></nh-assign-cell>
                    </div>`;
                  },
                })),
                {
                  key: "token",
                  label: "Token",
                  render: (c: ClientRow) => html`<nh-masked-secret kind="token" label=${`Token ${c.name}`} .value=${c.token} .masked=${c.token_masked}></nh-masked-secret>`,
                },
                {
                  key: "actions",
                  label: "Chi tiết",
                  align: "right",
                  render: (c: ClientRow) => html`<nh-button size="sm" variant="ghost" label="Sửa" @nh-click=${() => {
                    this.editingClient = c;
                    this.editName = c.name;
                    this._openDlg("cli-edit-dlg");
                  }}></nh-button>`,
                },
              ]}
              .rows=${this.clients}
            ></nh-table>
          </div>`}

      ${renderClientDialogs({
        addOpen: this.addOpen,
        newName: this.newName,
        newTpl: this.newTpl,
        templateOptions: tplOptions,
        editingClient: this.editingClient,
        editName: this.editName,
        busy: this.busy,
        onAddInput: (v) => { this.newName = v; },
        onAddTpl: (v) => { this.newTpl = v; },
        onAddSubmit: () => void this._createClient(),
        onAddClose: () => {
          this.addOpen = false;
          this.querySelector<NhDialog>("#cli-add-dlg")?.close();
        },
        onEditInput: (v) => { this.editName = v; },
        onEditSave: () => void this._saveEditName(),
        onEditClose: () => {
          this.editingClient = null;
          this.querySelector<NhDialog>("#cli-edit-dlg")?.close();
        },
        onRotateConfirm: () => void this._rotateToken(),
        onDeleteConfirm: () => void this._deleteClient(),
      })}
    </div>`;
  }

  private async _commit(): Promise<void> {
    try {
      await commitActiveDraft("Clients: cập nhật gán template");
      pushToast({ variant: "success", title: "Đã Commit thay đổi gán dây" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Commit thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }
}
