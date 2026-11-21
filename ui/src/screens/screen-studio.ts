import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPost } from "../api/client";
import "../components/studio/error-script-dialog/nh-error-script-dialog";

interface Leg {
  id: string;
  provider_id: string;
  model_id: string;
  enabled: boolean;
  error_script?: Record<string, Array<{ action: string; times?: number }>>;
}

interface Template {
  id: string;
  name: string;
  leg_ids: string[];
}

interface RouteState {
  current_version: number;
  templates: Template[];
  active_draft?: { draft_id: string; base_version: number } | null;
}

@customElement("nh-screen-studio")
export class NhScreenStudio extends LitElement {
  @state() private stateData: RouteState | null = null;
  @state() private catalogLegs: Leg[] = [];
  @state() private draftId: string | null = null;
  @state() private baseVersion = 1;
  @state() private selectedLegId = "";
  @state() private collapsed: Record<string, boolean> = {};
  @state() private scriptDialogOpen = false;
  @state() private statusMsg = "";

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    void this.load();
  }

  async load() {
    const [st, cat] = await Promise.all([
      apiGet<RouteState>("/api/routing/state"),
      apiGet<{ legs: Leg[] }>("/api/routing/catalog"),
    ]);
    this.stateData = st;
    this.catalogLegs = cat.legs || [];
    this.baseVersion = st.current_version;
    if (st.active_draft?.draft_id) {
      this.draftId = st.active_draft.draft_id;
    }
  }

  private async ensureDraft(): Promise<string> {
    if (this.draftId) return this.draftId;
    const d = await apiPost<{ draft_id: string; base_version: number }>("/api/routing/drafts", {});
    this.draftId = d.draft_id;
    this.baseVersion = d.base_version;
    return this.draftId;
  }

  private async addLeg(templateId: string, legId: string) {
    if (!legId) return;
    const did = await this.ensureDraft();
    await apiPost(`/api/routing/drafts/${did}/ops`, { tool: "add_leg", args: { template_id: templateId, leg_id: legId } });
    this.statusMsg = `Đã thêm ${legId} vào nháp`;
    await this.load();
  }

  private async moveLeg(templateId: string, legId: string, toIndex: number) {
    const did = await this.ensureDraft();
    await apiPost(`/api/routing/drafts/${did}/ops`, { tool: "move_leg", args: { template_id: templateId, leg_id: legId, to_index: Math.max(0, toIndex) } });
    await this.load();
  }

  private async removeLeg(templateId: string, legId: string) {
    const did = await this.ensureDraft();
    await apiPost(`/api/routing/drafts/${did}/ops`, { tool: "remove_leg", args: { template_id: templateId, leg_id: legId } });
    await this.load();
  }

  private async commitDraft() {
    if (!this.draftId) return;
    await apiPost(`/api/routing/drafts/${this.draftId}/validate`, {});
    await apiPost(`/api/routing/drafts/${this.draftId}/commit`, { base_version: this.baseVersion, summary: "UI Studio commit" });
    this.draftId = null;
    this.statusMsg = "Đã áp dụng phiên bản mới!";
    await this.load();
  }

  private async discardDraft() {
    if (!this.draftId) return;
    await apiDelete(`/api/routing/drafts/${this.draftId}`);
    this.draftId = null;
    this.statusMsg = "Đã huỷ bản nháp";
    await this.load();
  }

  private async undoVersion() {
    await apiPost("/api/routing/undo", {});
    this.draftId = null;
    this.statusMsg = "Đã hoàn tác về phiên bản trước";
    await this.load();
  }

  private async saveErrorScript(e: CustomEvent<{ legId: string; script: unknown }>) {
    const did = await this.ensureDraft();
    await apiPost(`/api/routing/drafts/${did}/ops`, {
      tool: "set_error_script",
      args: { leg_id: e.detail.legId, rules: e.detail.script },
    });
    this.scriptDialogOpen = false;
    this.statusMsg = `Đã lưu kịch bản lỗi cho ${e.detail.legId}`;
  }

  render() {
    const tpls = this.stateData?.templates || [];
    const selectedLeg = this.catalogLegs.find((l) => l.id === this.selectedLegId);
    return html`
      <div>
        <div class="nh-between" style="margin-bottom:12px">
          <div class="nh-row">
            <h2 style="margin:0">Routing Studio</h2>
            <span class="nh-badge">v${this.stateData?.current_version ?? 1}</span>
            ${this.draftId ? html`<span class="nh-badge nh-badge-warn">Đang sửa nháp</span>` : ""}
          </div>
          <div class="nh-row">
            <button class="nh-btn" @click=${() => this.undoVersion()}>Hoàn tác</button>
            ${this.draftId
              ? html`
                  <button class="nh-btn nh-btn-danger" @click=${() => this.discardDraft()}>Huỷ nháp</button>
                  <button class="nh-btn nh-btn-primary" @click=${() => this.commitDraft()}>Áp dụng (Commit)</button>
                `
              : ""}
          </div>
        </div>
        ${this.statusMsg ? html`<p style="color:var(--accent-primary,#2563eb)">${this.statusMsg}</p>` : ""}
        <div class="nh-studio-layout">
          <div>
            ${tpls.map(
              (tpl) => html`
                <div class="nh-lane">
                  <div class="nh-between">
                    <button class="nh-btn" @click=${() => (this.collapsed = { ...this.collapsed, [tpl.id]: !this.collapsed[tpl.id] })}>
                      ${this.collapsed[tpl.id] ? "▶" : "▼"} <strong>${tpl.name}</strong> (${tpl.leg_ids.length} leg)
                    </button>
                    <select class="nh-select" @change=${(e: Event) => { const v = (e.target as HTMLSelectElement).value; void this.addLeg(tpl.id, v); (e.target as HTMLSelectElement).value = ""; }}>
                      <option value="">+ Thêm leg...</option>
                      ${this.catalogLegs.map((l) => html`<option value=${l.id}>${l.id} (${l.model_id})</option>`)}
                    </select>
                  </div>
                  ${this.collapsed[tpl.id]
                    ? ""
                    : html`
                        <div class="nh-leg-strip">
                          ${tpl.leg_ids.map(
                            (lid, idx) => html`
                              <div class="nh-leg-chip ${this.selectedLegId === lid ? "selected" : ""}" @click=${() => (this.selectedLegId = lid)}>
                                <div class="nh-between">
                                  <strong class="nh-mono">${lid}</strong>
                                  <span class="nh-badge">#${idx + 1}</span>
                                </div>
                                <div class="nh-row" style="margin-top:6px">
                                  <button class="nh-btn" ?disabled=${idx === 0} @click=${(e: Event) => { e.stopPropagation(); void this.moveLeg(tpl.id, lid, idx - 1); }}>←</button>
                                  <button class="nh-btn" ?disabled=${idx === tpl.leg_ids.length - 1} @click=${(e: Event) => { e.stopPropagation(); void this.moveLeg(tpl.id, lid, idx + 1); }}>→</button>
                                  <button class="nh-btn nh-btn-danger" @click=${(e: Event) => { e.stopPropagation(); void this.removeLeg(tpl.id, lid); }}>×</button>
                                </div>
                              </div>
                            `
                          )}
                        </div>
                      `}
                </div>
              `
            )}
          </div>
          <aside class="nh-card">
            <strong>Chi tiết Leg (312px)</strong>
            ${selectedLeg
              ? html`
                  <div style="margin-top:8px">
                    <div class="nh-mono">ID: ${selectedLeg.id}</div>
                    <div>Model: ${selectedLeg.model_id}</div>
                    <div>Provider: ${selectedLeg.provider_id}</div>
                    <div class="nh-row" style="margin-top:10px">
                      <button class="nh-btn nh-btn-primary" @click=${() => (this.scriptDialogOpen = true)}>Sửa Kịch bản lỗi 6 lớp</button>
                    </div>
                  </div>
                `
              : html`<p style="color:#64748b">Chọn 1 leg chip bên trái để xem/sửa thuộc tính.</p>`}
          </aside>
        </div>
        <nh-error-script-dialog
          .open=${this.scriptDialogOpen}
          .legId=${this.selectedLegId}
          .script=${selectedLeg?.error_script || {}}
          @close=${() => (this.scriptDialogOpen = false)}
          @save-script=${(e: CustomEvent) => this.saveErrorScript(e)}
        ></nh-error-script-dialog>
      </div>
    `;
  }
}
