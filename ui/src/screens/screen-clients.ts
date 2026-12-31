import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPatch, apiPost } from "../api/client";
import "../components/clients/antigravity-sync-card";
import type { AntigravitySyncStatus } from "../components/clients/antigravity-sync-card";
import "../components/clients/assign-cell";
import type { NhAssignCell } from "../components/clients/assign-cell";
import "../components/common/badge";
import "../components/common/button";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/loading";
import "../components/common/note-box";
import "../components/common/process-bar";
import type { NhSelect } from "../components/common/select";
import "../components/common/table";
import { writeClipboardText } from "../components/providers/masked-secret/nh-masked-secret.helpers";
import {
  applyDraftOpWithState,
  clearEmptyActiveDraft,
  commitActiveDraft,
  discardActiveDraft,
  expandTemplateLegIds,
  getActiveDraft,
  type ActiveDraftSession,
  type ChainItem,
  type ClientRoutePolicies,
} from "../lib/draft-store";
import { icons } from "../lib/icons";
import { truncateMiddle } from "../lib/format-vi";
import { createReadyLatch, readScreenCache, writeScreenCache } from "../lib/screen-cache";
import { navigateTo, pushToast } from "../lib/toast-bus";
import {
  ALL_USERS_ID,
  getActiveUserId,
  getWorkspaceConfig,
  isWorkspaceLoaded,
  loadWorkspaceConfig,
  setActiveUserId,
  setClientOwner,
  type UiUser,
} from "../lib/ui-state";
import { renderClientDialogs, type ClientRow } from "./screen-clients-dialogs";
import { ContinuityEditor } from "./client-continuity-editor";
import { summaryLabel } from "./client-continuity-form";
import { RoutePolicyEditor } from "./client-route-policy-editor";

const REQ_TYPES = ["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"] as const;
type ReqType = (typeof REQ_TYPES)[number];
const UNUSED_OPTION = "__unused__";

export interface ClientGateLeg {
  id: string;
  provider_id: string;
  enabled?: boolean;
  capabilities?: Record<string, { supported?: boolean; mode?: string }>;
  catalog_capabilities?: Record<string, { supported?: boolean; mode?: string }>;
  credentials?: Array<{ status?: string }>;
}

export interface ClientGateTemplate {
  id: string;
  name: string;
  leg_ids?: string[];
  items?: ChainItem[];
}

export interface ClientSlotGateStatus {
  kind: "ok" | "waived" | "blocked_all_legs" | "blocked_at_leg" | "tool_blocked_at_leg" | "unassigned_but_leg_allows";
  tone: "ok" | "warn" | "error";
  message: string;
  suggestedTemplateId?: string;
  suggestedTemplateName?: string;
}

const SLOT_TO_MAIN_CAP: Record<ReqType, string> = {
  TEXT_TOOL: "TEXT",
  VISION: "VISION",
  IMAGE: "IMAGE",
  VIDEO: "VIDEO",
};

function _legCapOk(lg: ClientGateLeg, cap: string): boolean {
  if (lg.catalog_capabilities?.[cap]?.supported === false) return false;
  const cfg = lg.capabilities?.[cap];
  if (!cfg || cfg.supported === false) return false;
  return (cfg.mode ?? "allow").toLowerCase() !== "block";
}

function _legRunnable(lg: ClientGateLeg, providersStatus: Record<string, string>): boolean {
  if (lg.enabled === false) return false;
  if ((providersStatus[lg.provider_id] ?? "active") !== "active") return false;
  if (Array.isArray(lg.credentials)) {
    return lg.credentials.some((c) => c.status === "active" || c.status === "cooldown");
  }
  return true;
}

export function analyzeClientSlotGate(
  clientEnabled: boolean,
  reqType: ReqType,
  effectiveTplId: string,
  effectiveTextToolTplId: string,
  templates: ClientGateTemplate[],
  legs: ClientGateLeg[],
  providersStatus: Record<string, string>,
  waived = false,
): ClientSlotGateStatus {
  if (!clientEnabled || legs.length === 0) return { kind: "ok", tone: "ok", message: "" };
  if (waived && reqType !== "TEXT_TOOL") {
    return { kind: "waived", tone: "ok", message: `Không dùng ${reqType} cho client` };
  }
  const legsById = Object.fromEntries(legs.map((l) => [l.id, l]));
  const tplById = Object.fromEntries(templates.map((t) => [t.id, t]));
  const mainCap = SLOT_TO_MAIN_CAP[reqType];

  if (effectiveTplId) {
    const tpl = tplById[effectiveTplId];
    const tplLegs = expandTemplateLegIds(effectiveTplId, templates)
      .map((id) => legsById[id])
      .filter((x): x is ClientGateLeg => Boolean(x));
    if (!tpl || tplLegs.length === 0) {
      return { kind: "blocked_all_legs", tone: "error", message: "Template rỗng hoặc chưa có leg" };
    }
    const activeChainLegs = expandTemplateLegIds(effectiveTplId, templates, new Set(), { onlyEnabled: true })
      .map((id) => legsById[id])
      .filter((x): x is ClientGateLeg => Boolean(x));
    const runnable = activeChainLegs.filter((lg) => _legRunnable(lg, providersStatus));
    if (runnable.length === 0) {
      return { kind: "blocked_all_legs", tone: "error", message: "Mọi leg đang tắt / provider dừng / thiếu key" };
    }
    const allowingMain = runnable.filter((lg) => _legCapOk(lg, mainCap));
    if (allowingMain.length === 0) {
      return { kind: "blocked_at_leg", tone: "error", message: `Chặn 100% ${mainCap} ở leg (${tpl.name})` };
    }
    if (reqType === "TEXT_TOOL" && allowingMain.every((lg) => !_legCapOk(lg, "TOOL"))) {
      return { kind: "tool_blocked_at_leg", tone: "warn", message: `Dây "${tpl.name}" đang chặn TOOL` };
    }
    return { kind: "ok", tone: "ok", message: "" };
  }

  if (reqType !== "TEXT_TOOL") {
    const candidates = [
      ...(effectiveTextToolTplId && tplById[effectiveTextToolTplId] ? [tplById[effectiveTextToolTplId]] : []),
      ...templates.filter((t) => t.id !== effectiveTextToolTplId),
    ];
    const match = candidates.find((t) =>
      expandTemplateLegIds(t.id, templates, new Set(), { onlyEnabled: true }).some((id) => {
        const lg = legsById[id];
        return Boolean(lg && _legRunnable(lg, providersStatus) && _legCapOk(lg, mainCap));
      }),
    );
    if (match) {
      return {
        kind: "unassigned_but_leg_allows",
        tone: "warn",
        message: `Leg đã mở ${reqType} — client chưa nối (422)`,
        suggestedTemplateId: match.id,
        suggestedTemplateName: match.name,
      };
    }
  }
  return { kind: "ok", tone: "ok", message: "" };
}

@customElement("nh-screen-clients")
export class NhScreenClients extends LitElement {
  @property({ type: Number }) refreshTick = 0;

  @state() private clients: ClientRow[] = [];
  @state() private templates: ClientGateTemplate[] = [];
  @state() private legs: ClientGateLeg[] = [];
  @state() private providersStatus: Record<string, string> = {};
  @state() private routingVersion = 1;
  @state() private routePolicies: ClientRoutePolicies = {};
  @state() private draft: ActiveDraftSession | null = getActiveDraft();
  @state() private loading = true;
  @state() private error = "";
  @state() private busy = false;
  @state() private addOpen = false;
  @state() private newName = "";
  @state() private newTpl = "";
  @state() private newOwnerUserId = "";
  @state() private editingClient: ClientRow | null = null;
  @state() private editName = "";
  @state() private activeUserId = getActiveUserId();
  @state() private uiUsers: UiUser[] = getWorkspaceConfig().users;
  @state() private clientOwners: Record<string, string> = getWorkspaceConfig().client_owners;
  @state() private agyStatus: AntigravitySyncStatus | null = null;
  @state() private agyBusy = false;
  @state() private agyClientId = "";
  @state() private agyModelPrefix = "";
  @state() private agyUnlock = false;

  private _ready = createReadyLatch();
  private loadSequence = 0;
  private waiverPending = new Map<string, Set<string>>();
  private waiverWorkers = new Map<string, Promise<boolean>>();
  private routePolicy = new RoutePolicyEditor(this);
  private continuity = new ContinuityEditor(this, (id, summary) => {
    // Ignore older list responses, including an SSE refresh racing the save.
    this.loadSequence++;
    this.clients = this.clients.map(c => c.id === id ? { ...c, session_continuity: summary } : c);
    this.cacheClients();
  });

  get whenReady(): Promise<void> {
    return this._ready.promise;
  }

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    window.addEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.addEventListener("nh-sse-event", this._onSse);
    window.addEventListener("nh-user-changed", this._onUserSync);
    window.addEventListener("nh-workspace-updated", this._onWorkspaceSync);
    if (!isWorkspaceLoaded()) void loadWorkspaceConfig();
    const cached = readScreenCache<{
      clients: ClientRow[];
      templates: ClientGateTemplate[];
      legs: ClientGateLeg[];
      providersStatus: Record<string, string>;
      routingVersion: number;
      routePolicies?: ClientRoutePolicies;
    }>(this, "clients:data");
    if (cached) {
      this.clients = cached.clients;
      this.templates = cached.templates;
      this.legs = cached.legs;
      this.providersStatus = cached.providersStatus;
      this.routingVersion = cached.routingVersion;
      this.routePolicies = cached.routePolicies ?? {};
      if (!this.newTpl && this.templates.length > 0) this.newTpl = this.templates[0].id;
      this.loading = false;
      this._ready.resolve();
      void this._load(false);
    } else {
      void this._load(true);
    }
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this.continuity.dispose();
    this.routePolicy.dispose();
    this._ready.resolve();
    window.removeEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.removeEventListener("nh-sse-event", this._onSse);
    window.removeEventListener("nh-user-changed", this._onUserSync);
    window.removeEventListener("nh-workspace-updated", this._onWorkspaceSync);
  }

  private _onUserSync = () => {
    this.activeUserId = getActiveUserId();
  };

  private _onWorkspaceSync = () => {
    const cfg = getWorkspaceConfig();
    this.uiUsers = cfg.users;
    this.clientOwners = cfg.client_owners;
  };

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) {
      void this._load(false);
    }
  }

  private _onDraftSync = (e: CustomEvent<ActiveDraftSession | null>) => {
    this.draft = e.detail;
  };

  private _onSse = (e: Event) => {
    const det = (e as CustomEvent<{ ev: string }>).detail;
    if (det?.ev === "snapshot_reloaded" || det?.ev === "routing_committed") {
      clearEmptyActiveDraft();
      void this._load(false);
    }
  };

  private async _load(showSkeleton: boolean): Promise<void> {
    const sequence = ++this.loadSequence;
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      const [cRes, sRes, catRes, agyRes] = await Promise.all([
        apiGet<{ clients: ClientRow[] }>("/api/clients"),
        apiGet<{ version: number; templates: ClientGateTemplate[]; legs?: ClientGateLeg[]; client_route_policies?: ClientRoutePolicies }>("/api/routing/state"),
        apiGet<{ providers?: Array<{ id: string; status?: string }>; legs?: ClientGateLeg[] }>("/api/routing/catalog")
          .catch(() => ({ providers: [], legs: [] })),
        apiGet<AntigravitySyncStatus>("/api/antigravity/status").catch(() => null),
      ]);
      if (sequence !== this.loadSequence) return;
      this.agyStatus = agyRes;
      if (agyRes) {
        if (!this.agyClientId) this.agyClientId = agyRes.client_id || "cli-antigravity-byom";
        this.agyModelPrefix = agyRes.model_prefix ?? "";
        this.agyUnlock = Boolean(agyRes.unlock_orchestrator);
      }
      this.clients = (cRes.clients ?? []).map((client) => {
        const pending = this.waiverPending.get(client.id);
        return pending ? { ...client, unused_capabilities: Array.from(pending) } : client;
      });
      this.templates = sRes.templates ?? [];
      this.legs = (catRes.legs && catRes.legs.length > 0 ? catRes.legs : sRes.legs) ?? [];
      this.providersStatus = Object.fromEntries((catRes.providers ?? []).map((p) => [p.id, p.status ?? "active"]));
      this.routingVersion = sRes.version ?? 1;
      this.routePolicies = sRes.client_route_policies ?? {};
      if (!this.newTpl && this.templates.length > 0) this.newTpl = this.templates[0].id;
      this.cacheClients();
    } catch (err) {
      if (sequence === this.loadSequence) this.error = err instanceof Error ? err.message : String(err);
    } finally {
      if (sequence === this.loadSequence) {
        this.loading = false;
        this._ready.resolve();
      }
    }
  }

  private cacheClients() {
    writeScreenCache(this, "clients:data", {
      clients: this.clients, templates: this.templates, legs: this.legs,
      providersStatus: this.providersStatus, routingVersion: this.routingVersion,
      routePolicies: this.routePolicies,
    });
  }

  private _effectiveTemplates(): ClientGateTemplate[] {
    return this.draft?.state.templates ?? this.templates;
  }

  private _effectiveLegs(): ClientGateLeg[] {
    const overrides = this.draft?.state.leg_overrides;
    if (!overrides) return this.legs;
    return this.legs.map((lg) => {
      const ov = overrides[lg.id]?.fields as Partial<ClientGateLeg> | undefined;
      if (!ov) return lg;
      const mergedCaps: Record<string, { supported?: boolean; mode?: string }> = { ...(lg.capabilities ?? {}) };
      for (const [ck, cv] of Object.entries(ov.capabilities || {})) {
        mergedCaps[ck] = { ...(lg.capabilities?.[ck] || {}), ...(cv || {}) };
      }
      return { ...lg, ...ov, capabilities: mergedCaps };
    });
  }

  private _effectiveSlotTpl(c: ClientRow, rt: ReqType): string {
    const liveVal = c.assignments?.[rt] ?? "";
    const draftVal = this.draft?.state.client_assignments?.[c.id]?.[rt];
    return draftVal !== undefined ? (draftVal ?? "") : liveVal;
  }

  private _slotSelectValue(c: ClientRow, rt: ReqType): string {
    const tpl = this._effectiveSlotTpl(c, rt);
    if (rt !== "TEXT_TOOL" && !tpl && c.unused_capabilities?.includes(rt)) return UNUSED_OPTION;
    return tpl;
  }

  private _effectiveRoutePolicies(): ClientRoutePolicies {
    return this.draft?.state.client_route_policies ?? this.routePolicies;
  }

  private _openRoutePolicy(c: ClientRow): void {
    void this.routePolicy.open({ id: c.id, name: c.name, version: this.routingVersion,
      templates: this._effectiveTemplates(), policies: this._effectiveRoutePolicies(),
      assignments: Object.fromEntries(REQ_TYPES.map(type => [type, this._effectiveSlotTpl(c, type) || null])),
    });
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

  private async _stageTemplateAssign(c: ClientRow, rt: ReqType, tplId: string): Promise<boolean> {
    if (!c.enabled) return false;
    try {
      await applyDraftOpWithState(
        "assign_template",
        { client_id: c.id, type: rt, template: tplId || null },
        (prev) => {
          prev.client_assignments[c.id] = { ...(prev.client_assignments[c.id] || {}), [rt]: tplId || null };
          return prev;
        },
        this.routingVersion,
      );
      pushToast({ variant: "info", title: `Đã ghi nhận thay đổi ${rt} cho ${c.name}` });
      return true;
    } catch (err) {
      this._restoreAssignCell(c.id, rt, this._slotSelectValue(c, rt));
      pushToast({ variant: "error", title: "Lỗi gán template", description: err instanceof Error ? err.message : String(err) });
      return false;
    }
  }

  private _restoreAssignCell(clientId: string, rt: ReqType, value: string): void {
    const cell = Array.from(this.querySelectorAll<NhAssignCell>("nh-assign-cell")).find(
      (el) => el.clientId === clientId && el.requestType === rt,
    );
    if (!cell) return;
    cell.value = value;
    const nhSel = cell.querySelector<NhSelect>("nh-select");
    if (nhSel) nhSel.value = value;
    const nativeSel = cell.querySelector<HTMLSelectElement>("select");
    if (nativeSel) nativeSel.value = value;
  }

  private async _stageAssign(c: ClientRow, rtype: string, tplId: string): Promise<void> {
    const rt = rtype as ReqType;
    const before = this._effectiveSlotTpl(c, rt);
    const wasWaived = c.unused_capabilities?.includes(rt) === true;
    if (tplId === UNUSED_OPTION) {
      if (rt === "TEXT_TOOL") return;
      await this._setUnused(c, rt, true);
      return;
    }
    // Chọn template (hoặc bỏ gán) là bật lại kiểm tra. Gỡ waiver trước khi sửa
    // draft để lỗi PATCH không thể làm mất gán mà vẫn giữ miễn cảnh báo.
    if (rt !== "TEXT_TOOL" && wasWaived && !(await this._setUnused(c, rt, false))) return;
    if (!tplId && rt !== "TEXT_TOOL" && before === "") return;
    await this._stageTemplateAssign(c, rt, tplId);
  }

  private _setUnused(c: ClientRow, rt: ReqType, unused: boolean): Promise<boolean> {
    if (rt === "TEXT_TOOL") return Promise.resolve(false);
    const current = this.clients.find((client) => client.id === c.id) ?? c;
    // Mỗi lần đổi tạo Set mới; worker so sánh với mốc đang gửi để không xoá
    // thay đổi mới hơn trong lúc PATCH hoặc GET đang chạy.
    const next = new Set(this.waiverPending.get(c.id) ?? current.unused_capabilities ?? []);
    if (unused) next.add(rt);
    else next.delete(rt);
    this.waiverPending.set(c.id, next);
    this.clients = this.clients.map((client) => client.id === c.id
      ? { ...client, unused_capabilities: Array.from(next) } : client);
    pushToast({
      variant: "success",
      title: unused ? `Đã đánh dấu không dùng ${rt} cho ${c.name}` : `Đã bật lại kiểm tra ${rt} cho ${c.name}`,
    });
    const active = this.waiverWorkers.get(c.id);
    if (active) return active;
    let job: Promise<boolean>;
    job = this._drainWaivers(c.id).finally(() => {
      if (this.waiverWorkers.get(c.id) === job) this.waiverWorkers.delete(c.id);
    });
    this.waiverWorkers.set(c.id, job);
    return job;
  }

  private async _drainWaivers(clientId: string): Promise<boolean> {
    while (true) {
      while (this.waiverPending.has(clientId)) {
        const sent = Array.from(this.waiverPending.get(clientId)!);
        const name = this.clients.find((client) => client.id === clientId)?.name ?? clientId;
        try {
          await apiPatch(`/api/clients/${encodeURIComponent(clientId)}`, { unused_capabilities: sent });
        } catch (err) {
          this.waiverPending.delete(clientId);
          pushToast({
            variant: "error",
            title: `Không cập nhật được loại không dùng của ${name}`,
            description: err instanceof Error ? err.message : String(err),
          });
          await this._load(false);
          return false;
        }
        const latest = this.waiverPending.get(clientId);
        if (latest && latest.size === sent.length && sent.every((rt) => latest.has(rt))) {
          this.waiverPending.delete(clientId);
        }
      }
      await this._load(false);
      if (!this.waiverPending.has(clientId)) return true;
    }
  }

  private _openDlg(id: string): void {
    const dlg = this.querySelector<NhDialog>(`#${id}`);
    if (dlg) {
      if (dlg.hasUpdated) dlg.show();
      else void dlg.updateComplete.then(() => dlg.show());
    }
  }

  private async _assignClientOwner(c: ClientRow, userId: string): Promise<void> {
    try {
      await setClientOwner(c.id, userId || null);
      const uName = this.uiUsers.find((u) => u.id === userId)?.name;
      pushToast({ variant: "success", title: userId ? `Đã gán ${c.name} → ${uName || userId}` : `Đã gỡ user khỏi ${c.name}` });
    } catch (err) {
      pushToast({ variant: "error", title: "Không gán được user", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _createClient(): Promise<void> {
    this.busy = true;
    try {
      const res = await apiPost<{ id?: string; client?: { id?: string } }>("/api/clients", {
        name: this.newName.trim(),
        text_tool_template: this.newTpl,
      });
      const createdId = res?.client?.id || res?.id || "";
      if (createdId && this.newOwnerUserId) {
        await setClientOwner(createdId, this.newOwnerUserId).catch(() => {});
      }
      this.newName = "";
      this.newOwnerUserId = "";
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
    const rawOrigin = typeof window !== "undefined" ? window.location?.origin : "";
    const origin = rawOrigin && rawOrigin !== "null" ? rawOrigin : "http://127.0.0.1:8000";
    const effTpls = this._effectiveTemplates();
    const effLegs = this._effectiveLegs();
    const tplOptions = effTpls.map((t) => ({ value: t.id, label: t.name }));
    const userOptions = this.uiUsers.map((u) => ({ value: u.id, label: u.name }));
    const isUserScoped = this.activeUserId !== ALL_USERS_ID;
    const activeUserName = this.uiUsers.find((u) => u.id === this.activeUserId)?.name || this.activeUserId;
    const visibleClients = isUserScoped
      ? this.clients.filter((c) => (this.clientOwners[c.id] || "") === this.activeUserId)
      : this.clients;
    const slotDiagnostics = new Map<string, ClientSlotGateStatus>();
    const gateIssues: Array<{ clientName: string; reqType: ReqType; status: ClientSlotGateStatus }> = [];
    for (const c of visibleClients) {
      const ttTpl = this._effectiveSlotTpl(c, "TEXT_TOOL");
      for (const rt of REQ_TYPES) {
        const slotTpl = this._effectiveSlotTpl(c, rt);
        const waived = rt !== "TEXT_TOOL" && !slotTpl && c.unused_capabilities?.includes(rt) === true;
        const st = analyzeClientSlotGate(c.enabled, rt, slotTpl, ttTpl, effTpls, effLegs, this.providersStatus, waived);
        slotDiagnostics.set(`${c.id}::${rt}`, st);
        if (st.kind !== "ok" && st.kind !== "waived") gateIssues.push({ clientName: c.name, reqType: rt, status: st });
      }
    }

    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Clients &amp; Gán dây</h1>
          <p class="nh-page-subtitle">
            ${isUserScoped
              ? `Đang lọc theo user "${activeUserName}" (${visibleClients.length}/${this.clients.length} client)`
              : "Quản lý token truy cập và gán template mặc định theo từng loại request"}
          </p>
        </div>
        <nh-button variant="primary" size="sm" label="Thêm Client" .icon=${icons.plus(14)} @nh-click=${() => {
          this.addOpen = true;
          this.newOwnerUserId = isUserScoped ? this.activeUserId : "";
          this._openDlg("cli-add-dlg");
        }}></nh-button>
      </div>

      <div class="nh-card" style="padding:0.75rem 1rem;">
        <div class="nh-between">
          <div class="nh-row-wrap">
            <span class="nh-kpi-sub" style="font-weight:600;">OpenAI / Cursor / Cline / Codex:</span>
            <code style="font-size:0.75rem;">${origin}/v1</code>
            <nh-button size="sm" variant="secondary" label="Sao chép /v1" .icon=${icons.copy(13)} @nh-click=${() => {
              void writeClipboardText(`${origin}/v1`).then(() => pushToast({ variant: "success", title: "Đã sao chép URL Proxy", description: `${origin}/v1` }));
            }}></nh-button>
          </div>
          <div class="nh-row-wrap">
            <span class="nh-kpi-sub" style="font-weight:600;">Claude Code / Gemini:</span>
            <code style="font-size:0.75rem;">${origin}</code>
            <nh-button size="sm" variant="ghost" label="Sao chép Base URL" .icon=${icons.copy(13)} @nh-click=${() => {
              void writeClipboardText(origin).then(() => pushToast({ variant: "success", title: "Đã sao chép URL Proxy", description: origin }));
            }}></nh-button>
          </div>
        </div>
      </div>

      ${this.agyStatus
        ? html`<nh-antigravity-sync-card
            .status=${this.agyStatus}
            .clients=${this.clients}
            ?busy=${this.agyBusy}
            .clientId=${this.agyClientId}
            .modelPrefix=${this.agyModelPrefix}
            ?unlockOrchestrator=${this.agyUnlock}
            @nh-agy-client-change=${(e: CustomEvent<{ clientId: string }>) => { this.agyClientId = e.detail.clientId; }}
            @nh-agy-prefix-change=${(e: CustomEvent<{ modelPrefix: string }>) => { this.agyModelPrefix = e.detail.modelPrefix; }}
            @nh-agy-toggle-unlock=${(e: CustomEvent<{ unlock: boolean }>) => { this.agyUnlock = e.detail.unlock; }}
            @nh-agy-sync=${() => void this._syncAntigravity()}
            @nh-agy-unsync=${() => void this._unsyncAntigravity()}
          ></nh-antigravity-sync-card>`
        : nothing}

      ${this.draft && this.draft.changes_count > 0
        ? html`<nh-process-bar
            variant="draft"
            label=${`Có ${this.draft.changes_count} thay đổi gán dây / điều phối chưa áp dụng`}
            summary=${this.draft.summary_lines.slice(0, 2).join(" · ")}
            .actions=${html`
              <nh-button size="sm" variant="secondary-danger" label="Hủy thay đổi" @nh-click=${() => void discardActiveDraft()}></nh-button>
              <nh-button size="sm" variant="primary" label="Áp dụng" @nh-click=${() => void this._commit()}></nh-button>
            `}
          ></nh-process-bar>`
        : nothing}

      ${!this.loading && gateIssues.length > 0
        ? html`<nh-note-box
            variant="warning"
            heading=${`Phát hiện ${gateIssues.length} lệch cổng giữa Leg/Template và Client`}
            message=${gateIssues.slice(0, 4).map((i) => `${i.clientName} [${i.reqType}]: ${i.status.message}`).join(" · ")}
          ></nh-note-box>`
        : nothing}

      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${this.loading && this.clients.length === 0
        ? html`<nh-loading variant="skeleton" preset="table-row" rows="4"></nh-loading>`
        : !this.loading && visibleClients.length === 0
          ? (this.clients.length > 0 && isUserScoped
              ? html`<nh-empty-state
                  heading=${`User "${activeUserName}" chưa có Client nào`}
                  description="Chuyển về Tất cả để gán Client sẵn có cho user này, hoặc tạo Client mới."
                  action-label="Xem tất cả Clients"
                  @nh-empty-state-action=${() => setActiveUserId(ALL_USERS_ID)}
                ></nh-empty-state>`
              : html`<nh-empty-state heading="Chưa có Client nào" description="Tạo client để cấp Bearer Token và định tuyến request." action-label="Thêm Client" @nh-empty-state-action=${() => { this.addOpen = true; this.newOwnerUserId = isUserScoped ? this.activeUserId : ""; this._openDlg("cli-add-dlg"); }}></nh-empty-state>`)
          : html`<div class="nh-card nh-clients-table-shell">
            <nh-table
              caption="Danh sách Client và phân dây template"
              .compact=${true}
              .stickyFirstCol=${true}
              .columns=${[
                {
                  key: "name",
                  label: "Client",
                  rowHeader: true,
                  emphasis: true,
                  render: (c: ClientRow) => html`<span class=${c.enabled ? "" : "nh-client-locked"}>
                    <span title=${c.name} style="white-space:nowrap;">${truncateMiddle(c.name, 16, 7, 5)}</span>
                    ${c.is_internal ? html` <nh-badge size="xs" variant="info" label="Nội bộ"></nh-badge>` : nothing}
                    ${!c.enabled ? html` <nh-badge size="xs" variant="neutral" label="Đã tắt"></nh-badge>` : nothing}
                  </span>`,
                },
                {
                  key: "owner",
                  label: "User",
                  render: (c: ClientRow) => {
                    const curOwner = this.clientOwners[c.id] || "";
                    return html`<select
                      class="nh-client-owner-select"
                      aria-label=${`User sở hữu ${c.name}`}
                      .value=${curOwner}
                      @change=${(e: Event) => void this._assignClientOwner(c, (e.currentTarget as HTMLSelectElement).value)}
                    >
                      <option value="" ?selected=${curOwner === ""}>— Chung</option>
                      ${this.uiUsers.map((u) => html`<option value=${u.id} ?selected=${curOwner === u.id}>${u.name}</option>`)}
                    </select>`;
                  },
                },
                {
                  key: "enabled",
                  label: "Bật",
                  render: (c: ClientRow) => html`<nh-form-field kind="switch" label=${c.enabled ? "Bật" : "Tắt"} .checked=${c.enabled} ?disabled=${c.is_internal} @nh-change=${(e: CustomEvent) => void this._toggleEnabled(c, Boolean(e.detail.checked))}></nh-form-field>`,
                },
                {
                  key: "route_policy",
                  label: "Điều phối",
                  render: (c: ClientRow) => {
                    const count = Object.values(this._effectiveRoutePolicies()[c.id] ?? {}).reduce((sum, rules) => sum + rules.length, 0);
                    return html`<nh-button size="sm" variant="secondary" data-route-policy=${c.id}
                      .ariaLabel=${`Điều phối cho ${c.name} — ${count} quy tắc`} .label=${`${count} quy tắc`}
                      @nh-click=${() => this._openRoutePolicy(c)}></nh-button>`;
                  },
                },
                {
                  key: "session_continuity",
                  label: "Bảo vệ phiên",
                  render: (c: ClientRow) => {
                    const label = summaryLabel(c.session_continuity);
                    return html`<nh-button size="sm" variant="secondary" data-continuity=${c.id}
                      .ariaLabel=${`Bảo vệ phiên cho ${c.name} — ${label}`} .label=${label}
                      @nh-click=${() => this.continuity.open(c.id, c.name)}></nh-button>`;
                  },
                },
                ...REQ_TYPES.map((rt) => ({
                  key: rt,
                  label: rt,
                  render: (c: ClientRow) => {
                    const liveVal = c.assignments?.[rt] ?? "";
                    const draftVal = this.draft?.state.client_assignments?.[c.id]?.[rt];
                    const effectiveVal = draftVal !== undefined ? (draftVal ?? "") : liveVal;
                    const changed = draftVal !== undefined && effectiveVal !== liveVal;
                    const st = slotDiagnostics.get(`${c.id}::${rt}`);
                    const waived = rt !== "TEXT_TOOL" && !effectiveVal && c.unused_capabilities?.includes(rt) === true;
                    const options = rt === "TEXT_TOOL"
                      ? tplOptions
                      : effectiveVal
                        ? tplOptions
                        : [...tplOptions, { value: UNUSED_OPTION, label: "Không dùng" }];
                    return html`<div class=${c.enabled ? "" : "nh-client-locked"}>
                      <nh-assign-cell
                        client-id=${c.id}
                        client-name=${c.name}
                        request-type=${rt}
                        title=${waived ? "Loại này được chủ động để trống nên không bị cảnh báo. Request loại này vẫn bị từ chối 422 nếu gửi tới." : nothing}
                        .value=${this._slotSelectValue(c, rt)}
                        .options=${options}
                        ?required=${rt === "TEXT_TOOL"}
                        ?changed=${changed && !waived}
                        ?disabled=${!c.enabled}
                        @nh-assign-change=${(e: CustomEvent<{ templateId: string }>) => void this._stageAssign(c, rt, e.detail.templateId)}
                      ></nh-assign-cell>
                      ${st && st.kind !== "ok" && st.kind !== "waived"
                        ? html`<div class=${`nh-assign-hint nh-assign-hint--${st.tone}`}>
                            <span>${st.message}</span>
                            ${st.kind === "unassigned_but_leg_allows" && st.suggestedTemplateId
                              ? html`<button
                                  type="button"
                                  class="nh-link-btn"
                                  @click=${() => void this._stageAssign(c, rt, st.suggestedTemplateId!)}
                                >Nối → ${st.suggestedTemplateName}</button>`
                              : nothing}
                          </div>`
                        : nothing}
                    </div>`;
                  },
                })),
                {
                  key: "actions",
                  label: "Chi tiết",
                  align: "right",
                  render: (c: ClientRow) => html`<span class="nh-row-wrap" style="justify-content:flex-end;gap:0.25rem;">
                    <nh-button size="sm" variant="ghost" label="Xem Logs" @nh-click=${() => navigateTo({ tab: "logs", clientId: c.id, logFilter: { client_id: c.id } })}></nh-button>
                    <nh-button size="sm" variant="ghost" label="Sửa" @nh-click=${() => {
                      this.editingClient = c;
                      this.editName = c.name;
                      this._openDlg("cli-edit-dlg");
                    }}></nh-button>
                  </span>`,
                },
              ]}
            .rows=${visibleClients}
            ></nh-table>
            <p class="nh-clients-gate-note">Request thuộc loại chưa nối trả lỗi ngay vì không có dây để chạy.</p>
          </div>`}

      <nh-dialog class="nh-continuity" size="wide" heading="Bảo vệ phiên — Session Continuity"
        @nh-dialog-close=${this.continuity.onClose}></nh-dialog>
      <nh-dialog id="cli-route-policy-dlg" size="wide" heading="Điều phối"></nh-dialog>
      ${renderClientDialogs({
        addOpen: this.addOpen,
        newName: this.newName,
        newTpl: this.newTpl,
        newOwnerUserId: this.newOwnerUserId,
        templateOptions: tplOptions,
        userOptions,
        editingClient: this.editingClient,
        editName: this.editName,
        editOwnerUserId: this.editingClient ? (this.clientOwners[this.editingClient.id] || "") : "",
        busy: this.busy,
        onAddInput: (v) => { this.newName = v; },
        onAddTpl: (v) => { this.newTpl = v; },
        onAddOwner: (v) => { this.newOwnerUserId = v; },
        onAddSubmit: () => void this._createClient(),
        onAddClose: () => {
          this.addOpen = false;
          this.querySelector<NhDialog>("#cli-add-dlg")?.close();
        },
        onEditInput: (v) => { this.editName = v; },
        onEditOwner: (v) => { if (this.editingClient) void this._assignClientOwner(this.editingClient, v); },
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
      const res = await commitActiveDraft("Clients: cập nhật gán template và điều phối");
      pushToast({ variant: "success", title: "Đã áp dụng thay đổi gán dây / điều phối" });
      const warns = Array.isArray(res?.warnings) ? (res.warnings as string[]) : [];
      if (warns.length > 0) {
        pushToast({ variant: "warning", title: `Cảnh báo (${warns.length})`, description: warns.join(" · ") });
      }
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Áp dụng thay đổi thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _syncAntigravity(): Promise<void> {
    this.agyBusy = true;
    try {
      const res = await apiPost<{
        settings_changed?: boolean;
        restart_required?: boolean;
        warnings?: string[];
        exported_models?: Array<{ alias: string }>;
      }>("/api/antigravity/sync", {
        client_id: this.agyClientId || undefined,
        model_prefix: this.agyModelPrefix,
        unlock_orchestrator: this.agyUnlock,
      });
      pushToast({
        variant: "success",
        title: `Đã đồng bộ ${(res.exported_models ?? []).length} model vào Antigravity`,
        description: res.restart_required ? "Khởi động lại Antigravity IDE/Desktop để áp dụng danh sách model mới." : "Cấu hình không thay đổi.",
      });
      if ((res.warnings ?? []).length > 0) {
        pushToast({ variant: "warning", title: "Lưu ý bảo toàn khóa", description: res.warnings!.join(" · ") });
      }
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Đồng bộ Antigravity thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.agyBusy = false;
    }
  }

  private async _unsyncAntigravity(): Promise<void> {
    this.agyBusy = true;
    try {
      await apiPost("/api/antigravity/unsync", {});
      pushToast({ variant: "info", title: "Đã gỡ cấu hình Antigravity BYOM" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Gỡ đồng bộ thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.agyBusy = false;
    }
  }
}
