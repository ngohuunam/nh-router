import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiGet, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/loading";
import "../components/common/popover";
import "../components/common/process-bar";
import "../components/common/segmented";
import "../components/providers/danger-zone";
import "../components/studio/error-script-dialog";
import type { ErrorPresetKey, NhErrorScriptMap } from "../components/studio/error-script-dialog";
import "../components/studio/leg-card";
import type { NhLegCapChip } from "../components/studio/leg-card";
import {
  applyDraftOpWithState,
  commitActiveDraft,
  discardActiveDraft,
  ensureActiveDraft,
  getActiveDraft,
  type ActiveDraftSession,
  type DraftTemplate,
} from "../lib/draft-store";
import { icons } from "../lib/icons";
import { pushToast } from "../lib/toast-bus";
import { renderStudioDialogs } from "./screen-studio-dialogs";
import { handleChainPointerDown } from "./screen-studio-drag";

interface StudioLeg {
  id: string;
  name: string;
  provider_id: string;
  model_id: string;
  enabled: boolean;
  capabilities: Record<string, { supported?: boolean; mode?: string }>;
  max_context: number;
  allow_context_up_to: number;
  error_script_preset: ErrorPresetKey;
  error_script: NhErrorScriptMap;
  credentials?: Array<unknown>;
}

const CAP_KEYS: Array<NhLegCapChip["key"]> = ["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"];

@customElement("nh-screen-studio")
export class NhScreenStudio extends LitElement {
  @property({ type: String }) focusLegId = "";
  @property({ type: Number }) refreshTick = 0;

  @state() private version = 1;
  @state() private liveTemplates: DraftTemplate[] = [];
  @state() private legs: StudioLeg[] = [];
  @state() private providersMap: Record<string, string> = {};
  @state() private clients: Array<{ id: string; name: string }> = [];
  @state() private draft: ActiveDraftSession | null = getActiveDraft();
  @state() private selectedLegId = "";
  @state() private selectedTplId = "";
  @state() private loading = true;
  @state() private error = "";
  @state() private busy = false;
  @state() private scriptDlgOpen = false;
  @state() private createName = "";
  @state() private cloneSourceId = "";
  @state() private renameTplId = "";
  @state() private renameName = "";
  @state() private simClient = "";
  @state() private simType = "TEXT_TOOL";
  @state() private simResult: Record<string, unknown> | null = null;

  protected createRenderRoot() { return this; }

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
    if (changed.has("focusLegId") && this.focusLegId) this.selectedLegId = this.focusLegId;
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) void this._load(false);
  }

  private _onDraftSync = (e: CustomEvent<ActiveDraftSession | null>) => { this.draft = e.detail; };

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      const [sRes, cRes] = await Promise.all([
        apiGet<{ version: number; templates: DraftTemplate[]; clients: Array<{ id: string; name: string }> }>("/api/routing/state"),
        apiGet<{ providers: Array<{ id: string; name: string }>; legs: StudioLeg[] }>("/api/routing/catalog"),
      ]);
      this.version = sRes.version ?? 1;
      this.liveTemplates = sRes.templates ?? [];
      this.clients = sRes.clients ?? [];
      this.legs = cRes.legs ?? [];
      this.providersMap = Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, p.name]));
      if (!this.selectedLegId && (this.focusLegId || this.legs[0])) this.selectedLegId = this.focusLegId || this.legs[0].id;
      if (!this.selectedTplId && this._templates()[0]) this.selectedTplId = this._templates()[0].id;
      if (!this.simClient && this.clients[0]) this.simClient = this.clients[0].name;
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      this.loading = false;
    }
  }

  private _templates(): DraftTemplate[] { return this.draft?.state.templates ?? this.liveTemplates; }

  private _effectiveLeg(legId: string): StudioLeg | undefined {
    const base = this.legs.find((l) => l.id === legId);
    if (!base) return undefined;
    const ov = this.draft?.state.leg_overrides?.[legId]?.fields as Partial<StudioLeg> | undefined;
    return ov ? { ...base, ...ov, capabilities: { ...base.capabilities, ...(ov.capabilities || {}) } } : base;
  }

  private _showDlg(id: string): void {
    const dlg = this.querySelector<NhDialog>(`#${id}`);
    if (dlg) { if (dlg.hasUpdated) dlg.show(); else void dlg.updateComplete.then(() => dlg.show()); }
  }

  private async _moveLeg(tplId: string, legId: string, toIndex: number): Promise<void> {
    try {
      await applyDraftOpWithState(
        "move_leg",
        { template_id: tplId, leg_id: legId, to_index: toIndex },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) {
            const items = t.leg_ids.filter((x) => x !== legId);
            items.splice(Math.max(0, Math.min(toIndex, items.length)), 0, legId);
            t.leg_ids = items;
          }
          return prev;
        },
        this.version,
      );
    } catch (err) {
      pushToast({ variant: "error", title: "Không di chuyển được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _addLeg(tplId: string, legId: string): Promise<void> {
    try {
      await applyDraftOpWithState(
        "add_leg",
        { template_id: tplId, leg_id: legId },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t && !t.leg_ids.includes(legId)) { t.leg_ids.push(legId); t.new_leg_ids = [...(t.new_leg_ids || []), legId]; }
          return prev;
        },
        this.version,
      );
      this.selectedLegId = legId;
    } catch (err) {
      pushToast({ variant: "error", title: "Không thêm được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _removeLeg(tplId: string, legId: string): Promise<void> {
    try {
      await applyDraftOpWithState(
        "remove_leg",
        { template_id: tplId, leg_id: legId },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) t.leg_ids = t.leg_ids.filter((x) => x !== legId);
          return prev;
        },
        this.version,
      );
    } catch (err) {
      pushToast({ variant: "error", title: "Không gỡ được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _setLegAttr(legId: string, attr: string, value: unknown): Promise<void> {
    try {
      await applyDraftOpWithState(
        "set_attribute",
        { leg_id: legId, attr, value },
        (prev) => {
          const cur = (prev.leg_overrides[legId] ??= { base_entity_revision: 1, fields: {} });
          if (CAP_KEYS.includes(attr as NhLegCapChip["key"])) {
            const caps = { ...((cur.fields.capabilities as Record<string, unknown>) || {}) };
            const prevCap = this.legs.find((l) => l.id === legId)?.capabilities?.[attr] ?? { supported: true, mode: "block" };
            caps[attr] = { ...prevCap, mode: value };
            cur.fields.capabilities = caps;
          } else { cur.fields[attr] = value; }
          return prev;
        },
        this.version,
      );
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật leg thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _commit(): Promise<void> {
    this.busy = true;
    try {
      await commitActiveDraft("Studio: lưu thay đổi cấu hình");
      this.querySelector<NhDialog>("#studio-diff-dlg")?.close();
      pushToast({ variant: "success", title: "Đã Commit cấu hình mới" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Commit thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private async _undo(): Promise<void> {
    try {
      await apiPost("/api/routing/undo", {});
      pushToast({ variant: "success", title: "Đã hoàn tác 1 phiên bản" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Hoàn tác thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private _renderInspector() {
    const leg = this._effectiveLeg(this.selectedLegId);
    const tpl = this._templates().find((t) => t.id === this.selectedTplId);
    if (!leg) return html`<nh-empty-state heading="Chọn 1 Leg" description="Bấm vào thẻ leg trên canvas để chỉnh cổng và kịch bản lỗi."></nh-empty-state>`;
    return html`<div class="nh-stack">
      <div class="nh-between">
        <div><strong>${leg.id}</strong> · <span class="nh-kpi-sub">${leg.model_id}</span></div>
        <nh-badge size="sm" variant=${leg.enabled ? "success" : "neutral"} dot label=${leg.enabled ? "Đang bật" : "Tạm dừng"}></nh-badge>
      </div>
      <nh-form-field kind="switch" label="Cho phép tham gia định tuyến" .checked=${leg.enabled} @nh-change=${(e: CustomEvent) => void this._setLegAttr(leg.id, "enabled", e.detail.checked)}></nh-form-field>
      <div class="nh-stack">
        <span class="nh-kpi-sub" style="font-weight:600;">Cổng năng lực (AND Gate)</span>
        ${(["TEXT", "TOOL", "VISION", "IMAGE"] as const).map((k) => {
          const allowed = leg.capabilities?.[k]?.mode !== "block" && leg.capabilities?.[k]?.supported !== false;
          return html`<nh-segmented size="sm" variant="allow-block" label=${`Cổng ${k}`} .value=${allowed ? "allow" : "block"} ?disabled=${leg.capabilities?.[k]?.supported === false} @nh-change=${(e: CustomEvent) => void this._setLegAttr(leg.id, k, e.detail.value)}></nh-segmented>`;
        })}
      </div>
      <nh-button size="sm" variant="secondary" label="Cấu hình kịch bản lỗi 6 lớp…" .icon=${icons.sliders(13)} @nh-click=${() => { this.scriptDlgOpen = true; }}></nh-button>
      ${tpl ? html`<nh-danger-zone heading=${`Xóa Template "${tpl.name}"`} description="Gỡ template khỏi bản nháp Studio." action-label="Xóa khỏi nháp" confirm-heading=${`Xóa template "${tpl.name}" khỏi nháp?`} ?locked=${this._templates().length <= 1} lock-reason="Phải giữ lại ít nhất 1 template." @nh-danger-confirm=${() => void applyDraftOpWithState("delete_template", { template_id: tpl.id }, (p) => { p.templates = p.templates.filter((x) => x.id !== tpl.id); return p; }, this.version).catch((e) => pushToast({ variant: "error", title: "Xóa template thất bại", description: e instanceof Error ? e.message : String(e) }))}></nh-danger-zone>` : nothing}
    </div>`;
  }

  render() {
    const tpls = this._templates();
    const selLeg = this._effectiveLeg(this.selectedLegId);

    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Routing Studio</h1>
          <p class="nh-page-subtitle">Phiên bản v${this.version} · Kéo thẻ để sắp xếp thứ tự fallback hoặc sửa cổng trực tiếp</p>
        </div>
        <div class="nh-toolbar">
          <nh-button size="sm" variant="secondary" label="Mô phỏng" .icon=${icons.play(13)} @nh-click=${() => { this.simResult = null; this._showDlg("studio-sim-dlg"); }}></nh-button>
          <nh-button size="sm" variant="secondary-danger" label="Hoàn tác" .icon=${icons.undo(13)} @nh-click=${() => void this._undo()}></nh-button>
        </div>
      </div>

      ${this.draft && this.draft.changes_count > 0
        ? html`<nh-process-bar
            variant="draft"
            label=${`Bản nháp có ${this.draft.changes_count} thay đổi chưa Commit`}
            summary=${this.draft.summary_lines.slice(0, 2).join(" · ")}
            .actions=${html`
              <nh-button size="sm" variant="secondary" label="Xem Diff" @nh-click=${() => this._showDlg("studio-diff-dlg")}></nh-button>
              <nh-button size="sm" variant="secondary-danger" label="Hủy nháp" @nh-click=${() => void discardActiveDraft()}></nh-button>
              <nh-button size="sm" variant="primary" label="Commit" ?loading=${this.busy} @nh-click=${() => void this._commit()}></nh-button>
            `}
          ></nh-process-bar>`
        : nothing}

      ${this.loading && tpls.length === 0 ? html`<nh-loading variant="skeleton" preset="table-row" rows="3" delay-ms="0"></nh-loading>` : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      <div class="nh-grid-main-side">
        <div class="nh-stack">
          ${tpls.map((tpl) => {
            const availLegs = this.legs.filter((l) => !tpl.leg_ids.includes(l.id));
            return html`<nh-collapsible
              variant="lane"
              open
              heading=${`Template: ${tpl.name}`}
              summary-meta=${`${tpl.leg_ids.length} leg`}
              .actions=${html`
                <nh-popover mode="dropdown" trigger-label="+ Thêm leg" trigger-size="sm" searchable .items=${availLegs.map((l) => ({ id: l.id, label: l.id, description: `${this.providersMap[l.provider_id] || ""} · ${l.model_id}` }))} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addLeg(tpl.id, e.detail.id)}></nh-popover>
                <nh-button size="sm" variant="ghost" label="Nhân bản" @nh-click=${() => { this.cloneSourceId = tpl.id; this.createName = `${tpl.name} (bản sao)`; this._showDlg("studio-create-tpl-dlg"); }}></nh-button>
                <nh-button size="sm" variant="ghost" label="Đổi tên" @nh-click=${() => { this.renameTplId = tpl.id; this.renameName = tpl.name; this._showDlg("studio-rename-tpl-dlg"); }}></nh-button>
              `}
              .body=${html`<div
                class="nh-studio-chain"
                @pointerdown=${(e: PointerEvent) => handleChainPointerDown(e, e.currentTarget as HTMLElement, (lid, idx) => void this._moveLeg(tpl.id, lid, idx))}
              >
                ${tpl.leg_ids.length === 0
                  ? html`<nh-empty-state heading="Dây rỗng" description="Thêm ít nhất 1 leg để phục vụ route."></nh-empty-state>`
                  : tpl.leg_ids.map((lid, idx) => {
                      const leg = this._effectiveLeg(lid);
                      if (!leg) return nothing;
                      const caps: NhLegCapChip[] = CAP_KEYS.map((k) => ({ key: k, allowed: leg.capabilities?.[k]?.mode !== "block" && leg.capabilities?.[k]?.supported !== false }));
                      return html`<div class="nh-studio-chain-item">
                        ${idx > 0 ? html`<span class="nh-studio-arrow" aria-hidden="true">${icons.arrowRight(15)}</span>` : nothing}
                        <nh-leg-card
                          leg-id=${leg.id}
                          name=${leg.name}
                          provider-name=${this.providersMap[leg.provider_id] || leg.provider_id}
                          model-id=${leg.model_id}
                          key-count=${leg.credentials?.length ?? 1}
                          .capabilities=${caps}
                          status=${leg.enabled ? "active" : "paused"}
                          ?selected=${this.selectedLegId === leg.id}
                          ?draft-new=${(tpl.new_leg_ids || []).includes(leg.id)}
                          draggable
                          ?can-move-prev=${idx > 0}
                          ?can-move-next=${idx < tpl.leg_ids.length - 1}
                          @nh-leg-select=${() => { this.selectedLegId = leg.id; this.selectedTplId = tpl.id; }}
                          @nh-leg-move=${(e: CustomEvent<{ direction: "prev" | "next" }>) => void this._moveLeg(tpl.id, leg.id, idx + (e.detail.direction === "prev" ? -1 : 1))}
                          @nh-leg-toggle=${() => void this._setLegAttr(leg.id, "enabled", !leg.enabled)}
                          @nh-leg-remove=${() => void this._removeLeg(tpl.id, leg.id)}
                        ></nh-leg-card>
                      </div>`;
                    })}
              </div>`}
            ></nh-collapsible>`;
          })}
          <div class="nh-studio-add-lane">
            <nh-button variant="primary" size="sm" label="Template mới" .icon=${icons.plus(14)} @nh-click=${() => {
              this.cloneSourceId = "";
              this.createName = "";
              this._showDlg("studio-create-tpl-dlg");
            }}></nh-button>
          </div>
        </div>

        <aside class="nh-card nh-studio-inspector" aria-label="Inspector thuộc tính Leg">
          <h2 class="nh-card__title">Inspector</h2>
          ${this._renderInspector()}
        </aside>
      </div>

      <nh-error-script-dialog
        ?open=${this.scriptDlgOpen}
        leg-id=${selLeg?.id || ""}
        provider-label=${selLeg ? (this.providersMap[selLeg.provider_id] || "") : ""}
        model-id=${selLeg?.model_id || ""}
        .preset=${selLeg?.error_script_preset || "standard"}
        .script=${selLeg?.error_script || {}}
        @nh-close=${() => { this.scriptDlgOpen = false; }}
        @nh-save-script=${(e: CustomEvent<{ legId: string; preset: ErrorPresetKey; script: NhErrorScriptMap }>) => {
          this.scriptDlgOpen = false;
          void applyDraftOpWithState(
            "set_error_script",
            { leg_id: e.detail.legId, preset: e.detail.preset, rules: e.detail.script },
            (prev) => {
              const cur = (prev.leg_overrides[e.detail.legId] ??= { base_entity_revision: 1, fields: {} });
              cur.fields.error_script_preset = e.detail.preset;
              cur.fields.error_script = e.detail.script;
              return prev;
            },
            this.version,
          ).catch((err) => {
            pushToast({ variant: "error", title: "Lưu kịch bản lỗi thất bại", description: err instanceof Error ? err.message : String(err) });
          });
        }}
      ></nh-error-script-dialog>

      ${renderStudioDialogs({
        createName: this.createName,
        cloneSourceId: this.cloneSourceId,
        renameName: this.renameName,
        draft: this.draft,
        clients: this.clients,
        simClient: this.simClient,
        simType: this.simType,
        simResult: this.simResult,
        busy: this.busy,
        onCreateName: (v) => { this.createName = v; },
        onCreateSubmit: () => void this._submitCreateOrClone(),
        onCreateClose: () => this.querySelector<NhDialog>("#studio-create-tpl-dlg")?.close(),
        onRenameInput: (v) => { this.renameName = v; },
        onRenameSubmit: () => void this._submitRename(),
        onRenameClose: () => this.querySelector<NhDialog>("#studio-rename-tpl-dlg")?.close(),
        onDiffClose: () => this.querySelector<NhDialog>("#studio-diff-dlg")?.close(),
        onCommitFromDiff: () => void this._commit(),
        onSimClient: (v) => { this.simClient = v; },
        onSimType: (v) => { this.simType = v; },
        onSimRun: () => void this._runSim(),
        onSimClose: () => this.querySelector<NhDialog>("#studio-sim-dlg")?.close(),
      })}
    </div>`;
  }

  private async _submitCreateOrClone(): Promise<void> {
    this.busy = true;
    try {
      const tool = this.cloneSourceId ? "clone_template" : "create_template";
      const args = this.cloneSourceId ? { from_template: this.cloneSourceId, name: this.createName.trim() } : { name: this.createName.trim() };
      await applyDraftOpWithState(tool, args, (prev, res) => {
        const tplObj = res.template as { id?: string } | undefined;
        const id = String(tplObj?.id ?? res.template_id ?? `tpl-${Date.now()}`);
        const legIds = this.cloneSourceId ? [...(prev.templates.find((t) => t.id === this.cloneSourceId)?.leg_ids ?? [])] : [];
        prev.templates = [{ id, name: this.createName.trim(), sort_order: 0, leg_ids: legIds }, ...prev.templates].map((x, i) => ({ ...x, sort_order: i }));
        return prev;
      }, this.version);
      this.querySelector<NhDialog>("#studio-create-tpl-dlg")?.close();
    } catch (err) {
      pushToast({ variant: "error", title: "Thao tác template thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _submitRename(): Promise<void> {
    this.busy = true;
    try {
      await applyDraftOpWithState("rename_template", { template_id: this.renameTplId, name: this.renameName.trim() }, (prev) => {
        const t = prev.templates.find((x) => x.id === this.renameTplId);
        if (t) t.name = this.renameName.trim();
        return prev;
      }, this.version);
      this.querySelector<NhDialog>("#studio-rename-tpl-dlg")?.close();
    } catch (err) {
      pushToast({ variant: "error", title: "Đổi tên template thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _runSim(): Promise<void> {
    this.busy = true;
    try {
      const d = await ensureActiveDraft(this.version);
      const simTarget = this.simClient || this.clients[0]?.name || "";
      this.simResult = await apiPost<Record<string, unknown>>(`/api/routing/drafts/${encodeURIComponent(d.draft_id)}/simulate`, {
        ...(simTarget ? { client: simTarget } : { template_id: this._templates()[0]?.id }),
        request_type: this.simType,
      });
    } catch (err) {
      pushToast({ variant: "error", title: "Mô phỏng thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }
}
