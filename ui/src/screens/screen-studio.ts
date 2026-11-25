import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ApiError, apiGet, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/loading";
import "../components/common/note-box";
import "../components/common/popover";
import "../components/common/process-bar";
import "../components/common/segmented";
import "../components/studio/error-script-dialog";
import type { ErrorPresetKey, NhErrorScriptMap } from "../components/studio/error-script-dialog";
import "../components/studio/leg-card";
import type { NhLegCapChip } from "../components/studio/leg-card";
import {
  applyDraftOpWithState,
  clearEmptyActiveDraft,
  commitActiveDraft,
  discardActiveDraft,
  ensureActiveDraft,
  getActiveDraft,
  setActiveDraft,
  type ActiveDraftSession,
  type DraftTemplate,
} from "../lib/draft-store";
import { formatTokens } from "../lib/format-vi";
import { icons } from "../lib/icons";
import { navigateTo, pushToast } from "../lib/toast-bus";
import { LEG_CAP_META } from "./screen-providers-dialogs";
import { renderStudioDialogs } from "./screen-studio-dialogs";
import { handleChainPointerDown } from "./screen-studio-drag";

interface StudioLeg {
  id: string;
  name: string;
  provider_id: string;
  model_id: string;
  enabled: boolean;
  capabilities: Record<string, { supported?: boolean; mode?: string }>;
  catalog_capabilities?: Record<string, { supported?: boolean; mode?: string }>;
  max_context: number;
  allow_context_up_to: number;
  max_output?: number;
  allow_output_up_to?: number;
  max_requests_per_turn?: number | null;
  allow_requests_per_turn?: number | null;
  error_script_preset: ErrorPresetKey;
  error_script: NhErrorScriptMap;
  credentials?: Array<{ id?: string; status?: string }>;
}

interface StudioClientInfo {
  id: string;
  name: string;
  enabled?: boolean;
  is_internal?: boolean;
  assignments?: Record<string, string | null>;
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
  @state() private providersStatusMap: Record<string, string> = {};
  @state() private providersTurnMap: Record<string, { max?: number | null; allow?: number | null }> = {};
  @state() private clients: StudioClientInfo[] = [];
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
  @state() private deleteTplId = "";
  @state() private deleteTplName = "";
  @state() private simClient = "";
  @state() private simType = "TEXT_TOOL";
  @state() private simHasTool = true;
  @state() private simMaxContext = "";
  @state() private simMaxOutput = "";
  @state() private simTurnRequests = "";
  @state() private simResult: Record<string, unknown> | null = null;

  private _dragCleanup: (() => void) | null = null;

  protected createRenderRoot() { return this; }

  connectedCallback() {
    super.connectedCallback();
    window.addEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.addEventListener("nh-sse-event", this._onSse);
    void this._load(true);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._dragCleanup?.();
    this._dragCleanup = null;
    window.removeEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.removeEventListener("nh-sse-event", this._onSse);
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("focusLegId") && this.focusLegId) this.selectedLegId = this.focusLegId;
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) void this._load(false);
  }

  private _onDraftSync = (e: CustomEvent<ActiveDraftSession | null>) => { this.draft = e.detail; };

  private _onSse = (e: Event) => {
    const det = (e as CustomEvent<{ ev?: string }>).detail;
    if (det?.ev === "routing_committed" || det?.ev === "snapshot_reloaded") {
      clearEmptyActiveDraft();
      void this._load(false);
    }
  };

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      const [sRes, cRes] = await Promise.all([
        apiGet<{ version: number; templates: DraftTemplate[]; clients: StudioClientInfo[] }>("/api/routing/state"),
        apiGet<{ providers: Array<{ id: string; name: string; status?: string; max_requests_per_turn?: number | null; allow_requests_per_turn?: number | null }>; legs: StudioLeg[] }>("/api/routing/catalog"),
      ]);
      this.version = sRes.version ?? 1;
      const active = getActiveDraft();
      if (active && active.changes_count === 0 && active.base_version !== this.version) {
        clearEmptyActiveDraft();
      }
      this.liveTemplates = sRes.templates ?? [];
      this.clients = sRes.clients ?? [];
      this.legs = cRes.legs ?? [];
      this.providersMap = Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, p.name]));
      this.providersStatusMap = Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, p.status ?? "active"]));
      this.providersTurnMap = Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, { max: p.max_requests_per_turn, allow: p.allow_requests_per_turn }]));
      if (!this.legs.some((l) => l.id === this.selectedLegId)) {
        const nextLeg = this.focusLegId && this.legs.some((l) => l.id === this.focusLegId) ? this.focusLegId : this.legs[0]?.id;
        this.selectedLegId = nextLeg || "";
      }
      const curTpls = this._templates();
      if (!curTpls.some((t) => t.id === this.selectedTplId)) this.selectedTplId = curTpls[0]?.id || "";
      if (!this.clients.some((c) => c.name === this.simClient || c.id === this.simClient)) {
        this.simClient = this.clients[0]?.name || "";
      }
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
    if (!ov) return base;
    const mergedCaps: Record<string, { supported?: boolean; mode?: string }> = { ...(base.capabilities ?? {}) };
    for (const [ck, cv] of Object.entries(ov.capabilities || {})) {
      mergedCaps[ck] = { ...(base.capabilities?.[ck] || {}), ...(cv || {}) };
    }
    return { ...base, ...ov, capabilities: mergedCaps };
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
      this.selectedTplId = tplId;
    } catch (err) {
      pushToast({ variant: "error", title: "Không thêm được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _setTplAttr(tplId: string, attr: "stop_on_turn_limit", value: boolean): Promise<void> {
    try {
      await applyDraftOpWithState(
        "set_attribute",
        { template_id: tplId, attr, value },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) t[attr] = value;
          return prev;
        },
        this.version,
      );
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật chính sách dây thất bại", description: err instanceof Error ? err.message : String(err) });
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
            const prevBase = this.legs.find((l) => l.id === legId);
            const prevCap = prevBase?.capabilities?.[attr] ?? { supported: true, mode: "block" };
            const catSup = prevBase?.catalog_capabilities?.[attr]?.supported !== false;
            caps[attr] = { ...prevCap, supported: catSup && prevCap.supported !== false, mode: value };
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
      const res = await commitActiveDraft("Studio: lưu thay đổi cấu hình");
      this.querySelector<NhDialog>("#studio-diff-dlg")?.close();
      pushToast({ variant: "success", title: "Đã áp dụng cấu hình mới" });
      const warns = Array.isArray(res?.warnings) ? (res.warnings as string[]) : [];
      if (warns.length > 0) {
        pushToast({ variant: "warning", title: `Cảnh báo cấu hình (${warns.length})`, description: warns.join(" · ") });
      }
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Áp dụng cấu hình thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private async _undo(): Promise<void> {
    try {
      await apiPost("/api/routing/undo", {});
      clearEmptyActiveDraft();
      pushToast({ variant: "success", title: "Đã hoàn tác 1 phiên bản" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Hoàn tác thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private _legCardStatus(leg: StudioLeg): { status: "active" | "paused" | "gate-blocked"; gateReason: string } {
    if (!leg.enabled) return { status: "paused", gateReason: "" };
    if ((this.providersStatusMap[leg.provider_id] ?? "active") !== "active") {
      return { status: "gate-blocked", gateReason: "Provider tạm dừng" };
    }
    if (Array.isArray(leg.credentials) && !leg.credentials.some((c) => c.status === "active" || c.status === "cooldown")) {
      return { status: "gate-blocked", gateReason: "Chưa có key khả dụng" };
    }
    return { status: "active", gateReason: "" };
  }

  private _renderInspector() {
    const tpls = this._templates();
    const leg = this._effectiveLeg(this.selectedLegId);
    const tpl = tpls.find((t) => t.id === this.selectedTplId)
      ?? tpls.find((t) => t.leg_ids.includes(this.selectedLegId))
      ?? tpls[0];
    const tplStop = Boolean(tpl?.stop_on_turn_limit);
    const tplPolicyBlock = tpl
      ? html`<div class="nh-inspector-bounds nh-stack" data-tpl-policy=${tpl.id}>
          <div class="nh-between" style="gap:0.5rem;flex-wrap:wrap;">
            <div class="nh-row-wrap" style="gap:0.375rem;">
              <span class="nh-kpi-sub" style="font-weight:600;">Dây:</span>
              ${tpls.length > 1
                ? html`<select
                    class="nh-select"
                    style="width:auto;min-width:8rem;"
                    aria-label="Chọn dây định tuyến"
                    .value=${tpl.id}
                    @change=${(e: Event) => { this.selectedTplId = (e.target as HTMLSelectElement).value; }}
                  >
                    ${tpls.map((t) => html`<option value=${t.id} ?selected=${t.id === tpl.id}>${t.name}</option>`)}
                  </select>`
                : html`<strong>${tpl.name}</strong>`}
            </div>
            <nh-badge size="xs" variant=${tplStop ? "warning" : "neutral"} label=${tplStop ? "Hết lượt → 400" : "Hết lượt → Failover"}></nh-badge>
          </div>
          <nh-form-field
            kind="switch"
            label="Trả HTTP 400 khi hết lượt (dừng dây)"
            hint=${tplStop
              ? "Bật: gặp giới hạn lượt sẽ dừng ngay và trả HTTP 400 về client (không nhảy leg)."
              : "Tắt: tự nhảy sang leg tiếp theo và đánh dấu bỏ qua tới khi bộ đếm reset."}
            .checked=${tplStop}
            @nh-change=${(e: CustomEvent) => void this._setTplAttr(tpl.id, "stop_on_turn_limit", Boolean(e.detail.checked))}
          ></nh-form-field>
        </div>`
      : nothing;
    if (!leg) {
      return html`<div class="nh-stack">
        ${tplPolicyBlock}
        <nh-empty-state heading="Chọn 1 Leg" description="Bấm vào thẻ leg trên canvas để chỉnh cổng và kịch bản lỗi."></nh-empty-state>
      </div>`;
    }
    const cardSt = this._legCardStatus(leg);
    const maxCtx = Number(leg.max_context || 200000);
    const allowCtx = Number(leg.allow_context_up_to ?? maxCtx);
    const maxOut = Number(leg.max_output || 8192);
    const allowOut = Number(leg.allow_output_up_to ?? maxOut);
    const pTurn = this.providersTurnMap[leg.provider_id];
    const legTurnTxt = leg.allow_requests_per_turn != null
      ? `≤ ${leg.allow_requests_per_turn}/${leg.max_requests_per_turn ?? leg.allow_requests_per_turn} lượt`
      : (pTurn?.allow != null ? `theo Provider (≤ ${pTurn.allow}/${pTurn.max ?? pTurn.allow})` : "Không giới hạn");
    const clientGaps: string[] = [];
    if (tpl) {
      for (const rt of ["VISION", "IMAGE", "VIDEO"] as const) {
        const capOk = leg.catalog_capabilities?.[rt]?.supported !== false
          && leg.capabilities?.[rt]?.supported !== false
          && leg.capabilities?.[rt]?.mode === "allow";
        if (!capOk) continue;
        const missing = this.clients.filter((c) => !c.is_internal && c.enabled !== false && c.assignments?.TEXT_TOOL === tpl.id && !c.assignments?.[rt]);
        if (missing.length > 0) clientGaps.push(`${rt} chưa nối cho ${missing.map((m) => m.name).join(", ")}`);
      }
    }
    return html`<div class="nh-stack">
      ${tplPolicyBlock}
      <div class="nh-between" style="align-items:flex-start;">
        <div>
          <div class="nh-row-wrap" style="gap:0.375rem;">
            <strong>${leg.name || leg.id}</strong>
            <nh-badge size="xs" variant="neutral" label=${leg.id}></nh-badge>
          </div>
          <div class="nh-kpi-sub">${this.providersMap[leg.provider_id] || leg.provider_id} · ${leg.model_id}</div>
        </div>
        <nh-badge size="sm" variant=${leg.enabled ? "success" : "neutral"} dot label=${leg.enabled ? "Đang bật" : "Tạm dừng"}></nh-badge>
      </div>
      ${cardSt.status === "gate-blocked"
        ? html`<nh-note-box variant="warning" heading="Leg đang bị cổng chặn" message=${`${cardSt.gateReason}. Kiểm tra lại ở tab Providers.`}></nh-note-box>`
        : nothing}
      ${clientGaps.length > 0
        ? html`<nh-note-box variant="info" heading="Mở ở Leg nhưng chưa nối ở Clients" message=${`${clientGaps.join(" · ")} — request loại này sẽ bị trả 422 tới khi nối ở tab Clients.`}></nh-note-box>`
        : nothing}
      <nh-form-field kind="switch" label="Cho phép tham gia định tuyến" .checked=${leg.enabled} @nh-change=${(e: CustomEvent) => void this._setLegAttr(leg.id, "enabled", e.detail.checked)}></nh-form-field>
      <div class="nh-stack">
        <span class="nh-kpi-sub" style="font-weight:600;">Cổng năng lực (AND Gate)</span>
        ${CAP_KEYS.map((k) => {
          const meta = LEG_CAP_META[k];
          const catSup = leg.catalog_capabilities?.[k]?.supported !== false;
          const legSup = leg.capabilities?.[k]?.supported !== false;
          const unsupported = !catSup || !legSup;
          const allowed = !unsupported && leg.capabilities?.[k]?.mode !== "block";
          return html`<div class="nh-cap-gate-row nh-cap-gate-row--compact">
            <div class="nh-cap-gate-row__info nh-cap-gate-row__info--inline">
              <span class="nh-cap-gate-row__name">${meta.name}</span>
              <span class="nh-cap-gate-row__desc">${meta.desc}</span>
            </div>
            <nh-segmented
              size="sm"
              variant="allow-block"
              label=${`Cổng ${meta.name} (${meta.desc})`}
              hint=${unsupported ? "catalog không hỗ trợ" : ""}
              .value=${allowed ? "allow" : "block"}
              ?disabled=${unsupported}
              @nh-change=${(e: CustomEvent) => void this._setLegAttr(leg.id, k, e.detail.value)}
            ></nh-segmented>
          </div>`;
        })}
      </div>
      <div class="nh-inspector-bounds">
        <div class="nh-between">
          <span class="nh-kpi-sub">Context ≤ <strong>${formatTokens(allowCtx)}</strong>/${formatTokens(maxCtx)} · Output ≤ <strong>${formatTokens(allowOut)}</strong>/${formatTokens(maxOut)} · Lượt/prompt: <strong>${legTurnTxt}</strong></span>
          <button type="button" class="nh-link-btn" @click=${() => navigateTo({ tab: "providers" })}>Sửa ở Providers →</button>
        </div>
      </div>
      <nh-button size="sm" variant="secondary" label="Cấu hình kịch bản lỗi 6 lớp…" .icon=${icons.sliders(13)} @nh-click=${() => { this.scriptDlgOpen = true; }}></nh-button>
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
            label=${`Có ${this.draft.changes_count} thay đổi chưa áp dụng`}
            summary=${this.draft.summary_lines.slice(0, 2).join(" · ")}
            .actions=${html`
              <nh-button size="sm" variant="secondary" label="Xem thay đổi" @nh-click=${() => this._showDlg("studio-diff-dlg")}></nh-button>
              <nh-button size="sm" variant="secondary-danger" label="Hủy thay đổi" @nh-click=${() => void discardActiveDraft()}></nh-button>
              <nh-button size="sm" variant="primary" label="Áp dụng" ?loading=${this.busy} @nh-click=${() => void this._commit()}></nh-button>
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
              summary-meta=${tpl.stop_on_turn_limit ? `${tpl.leg_ids.length} leg · Hết lượt → 400` : `${tpl.leg_ids.length} leg`}
              .actions=${html`
                <nh-popover mode="dropdown" trigger-label="+ Thêm leg" trigger-size="sm" searchable .items=${availLegs.map((l) => ({ id: l.id, label: l.name ? `${l.name} (${l.id})` : l.id, description: `${this.providersMap[l.provider_id] || ""} · ${l.model_id}` }))} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addLeg(tpl.id, e.detail.id)}></nh-popover>
                <nh-button size="sm" variant="ghost" label="Nhân bản" @nh-click=${() => { this.cloneSourceId = tpl.id; this.createName = `${tpl.name} (bản sao)`; this._showDlg("studio-create-tpl-dlg"); }}></nh-button>
                <nh-button size="sm" variant="ghost" label="Đổi tên" @nh-click=${() => { this.renameTplId = tpl.id; this.renameName = tpl.name; this._showDlg("studio-rename-tpl-dlg"); }}></nh-button>
                <nh-button size="sm" variant="ghost" label="Xóa" ?disabled=${tpls.length <= 1} @nh-click=${() => { this.deleteTplId = tpl.id; this.deleteTplName = tpl.name; this._showDlg("studio-del-tpl-dlg"); }}></nh-button>
              `}
              .body=${html`<div
                class="nh-studio-chain"
                @click=${() => { this.selectedTplId = tpl.id; }}
                @pointerdown=${(e: PointerEvent) => {
                  this._dragCleanup?.();
                  this._dragCleanup = handleChainPointerDown(e, e.currentTarget as HTMLElement, (lid, idx) => void this._moveLeg(tpl.id, lid, idx));
                }}
              >
                ${tpl.leg_ids.length === 0
                  ? html`<nh-empty-state heading="Dây rỗng" description="Thêm ít nhất 1 leg để phục vụ route."></nh-empty-state>`
                  : tpl.leg_ids.map((lid, idx) => {
                      const leg = this._effectiveLeg(lid);
                      if (!leg) return nothing;
                      const caps: NhLegCapChip[] = CAP_KEYS.map((k) => ({
                        key: k,
                        allowed: leg.catalog_capabilities?.[k]?.supported !== false
                          && leg.capabilities?.[k]?.supported !== false
                          && leg.capabilities?.[k]?.mode !== "block",
                      }));
                      const cardSt = this._legCardStatus(leg);
                      return html`<div class="nh-studio-chain-item">
                        ${idx > 0 ? html`<span class="nh-studio-arrow" aria-hidden="true">${icons.arrowRight(15)}</span>` : nothing}
                        <nh-leg-card
                          leg-id=${leg.id}
                          name=${leg.name}
                          provider-name=${this.providersMap[leg.provider_id] || leg.provider_id}
                          model-id=${leg.model_id}
                          key-count=${leg.credentials?.length ?? 0}
                          .capabilities=${caps}
                          status=${cardSt.status}
                          gate-reason=${cardSt.gateReason}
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
        deleteTplName: this.deleteTplName,
        draft: this.draft,
        clients: this.clients,
        simClient: this.simClient,
        simType: this.simType,
        simHasTool: this.simHasTool,
        simMaxContext: this.simMaxContext,
        simMaxOutput: this.simMaxOutput,
        simTurnRequests: this.simTurnRequests,
        simResult: this.simResult,
        busy: this.busy,
        onCreateName: (v) => { this.createName = v; },
        onCreateSubmit: () => void this._submitCreateOrClone(),
        onCreateClose: () => this.querySelector<NhDialog>("#studio-create-tpl-dlg")?.close(),
        onRenameInput: (v) => { this.renameName = v; },
        onRenameSubmit: () => void this._submitRename(),
        onRenameClose: () => this.querySelector<NhDialog>("#studio-rename-tpl-dlg")?.close(),
        onDeleteTplConfirm: () => void this._submitDeleteTpl(),
        onDeleteTplCancel: () => this.querySelector<NhDialog>("#studio-del-tpl-dlg")?.close(),
        onDiffClose: () => this.querySelector<NhDialog>("#studio-diff-dlg")?.close(),
        onCommitFromDiff: () => void this._commit(),
        onSimClient: (v) => { this.simClient = v; },
        onSimType: (v) => { this.simType = v; },
        onSimHasTool: (v) => { this.simHasTool = v; },
        onSimMaxContext: (v) => { this.simMaxContext = v; },
        onSimMaxOutput: (v) => { this.simMaxOutput = v; },
        onSimTurnRequests: (v) => { this.simTurnRequests = v; },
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
        const tplObj = res.template as { id?: string; stop_on_turn_limit?: boolean } | undefined;
        const id = String(tplObj?.id ?? res.template_id ?? `tpl-${Date.now()}`);
        const src = this.cloneSourceId ? prev.templates.find((t) => t.id === this.cloneSourceId) : undefined;
        const legIds = src ? [...src.leg_ids] : [];
        const stopOnTurnLimit = Boolean(tplObj?.stop_on_turn_limit ?? src?.stop_on_turn_limit ?? false);
        prev.templates = [{ id, name: this.createName.trim(), sort_order: 0, leg_ids: legIds, stop_on_turn_limit: stopOnTurnLimit }, ...prev.templates].map((x, i) => ({ ...x, sort_order: i }));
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

  private async _submitDeleteTpl(): Promise<void> {
    if (!this.deleteTplId) return;
    this.busy = true;
    try {
      await applyDraftOpWithState("delete_template", { template_id: this.deleteTplId }, (p) => {
        p.templates = p.templates.filter((x) => x.id !== this.deleteTplId);
        return p;
      }, this.version);
      this.querySelector<NhDialog>("#studio-del-tpl-dlg")?.close();
      pushToast({ variant: "success", title: `Đã xóa Template "${this.deleteTplName}"` });
    } catch (err) {
      pushToast({ variant: "error", title: "Xóa template thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _runSim(): Promise<void> {
    const parseNonNegInt = (raw: string, label: string): number | undefined => {
      const t = raw.trim();
      if (!t) return undefined;
      const n = Number(t);
      if (!Number.isInteger(n) || n < 0) throw new Error(`${label} phải là số nguyên >= 0`);
      return n;
    };
    this.busy = true;
    try {
      const simTarget = this.simClient || this.clients[0]?.name || "";
      const body: Record<string, unknown> = {
        ...(simTarget ? { client: simTarget } : { template_id: this._templates()[0]?.id }),
        request_type: this.simType,
        has_tool: this.simType === "TEXT_TOOL" ? this.simHasTool : false,
      };
      const ctxTok = parseNonNegInt(this.simMaxContext, "Context ước lượng");
      if (ctxTok !== undefined) body.estimated_context_tokens = ctxTok;
      const maxOut = parseNonNegInt(this.simMaxOutput, "Max output");
      if (maxOut !== undefined) body.requested_max_output = maxOut;
      const turnReq = parseNonNegInt(this.simTurnRequests, "Số lượt đã gọi");
      if (turnReq !== undefined) body.turn_request_count = turnReq;

      const d = await ensureActiveDraft(this.version);
      try {
        this.simResult = await apiPost<Record<string, unknown>>(
          `/api/routing/drafts/${encodeURIComponent(d.draft_id)}/simulate`,
          body,
        );
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setActiveDraft(null);
          const fresh = await ensureActiveDraft(this.version);
          this.simResult = await apiPost<Record<string, unknown>>(
            `/api/routing/drafts/${encodeURIComponent(fresh.draft_id)}/simulate`,
            body,
          );
        } else {
          throw err;
        }
      }
    } catch (err) {
      pushToast({ variant: "error", title: "Mô phỏng thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }
}
