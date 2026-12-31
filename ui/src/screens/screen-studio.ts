import { errorScriptLibrary } from "../lib/error-script-library";
import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { repeat } from "lit/directives/repeat.js";
import "./screen-studio.css";
import { ApiError, apiGet, apiPatch, apiPost } from "../api/client";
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
  expandTemplateLegIds,
  extractLegIds,
  getActiveDraft,
  getChainItems,
  setActiveDraft,
  setTemplateItems,
  wouldSubchainCreateCycle,
  type ActiveDraftSession,
  type ChainHookItem,
  type ChainItem,
  type DraftTemplate,
} from "../lib/draft-store";
import { formatTokens } from "../lib/format-vi";
import { getActiveUserId, patchUserUiState, readUserUiState } from "../lib/ui-state";
import { icons } from "../lib/icons";
import { createReadyLatch, readScreenCache, writeScreenCache } from "../lib/screen-cache";
import { navigateTo, pushToast } from "../lib/toast-bus";
import { LEG_CAP_META, parseExtraHeadersText, type TurnLimitScope } from "./screen-providers-dialogs";
import {
  HOOK_ADD_ITEMS,
  hookToFormDraft,
  renderHookChainNode,
  renderHookInspector,
  renderSubchainInspector,
  renderSubchainNode,
  type HookFormDraft,
} from "./screen-studio-chain";
import { renderStudioDialogs } from "./screen-studio-dialogs";
import { defaultTimeWindows, timeWindowsToWire, validateTimeWindows } from "./screen-studio-time-lock";
import { handleChainItemPointerDown, handleLanePointerDown } from "./screen-studio-drag";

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
  turn_limit_scope?: TurnLimitScope;
  error_script_preset: ErrorPresetKey;
  error_script: NhErrorScriptMap;
  credentials?: Array<{
    id?: string;
    label?: string;
    masked_value?: string;
    status?: string;
    cooldown_until?: number | null;
    last_error?: string;
    max_requests_per_turn?: number | null;
    turn_limit_scope?: TurnLimitScope;
  }>;
}

interface StudioClientInfo {
  id: string;
  name: string;
  enabled?: boolean;
  is_internal?: boolean;
  assignments?: Record<string, string | null>;
  unused_capabilities?: string[];
}

interface StudioCacheData {
  version: number;
  liveTemplates: DraftTemplate[];
  clients: StudioClientInfo[];
  legs: StudioLeg[];
  providersMap: Record<string, string>;
  providersStatusMap: Record<string, string>;
  providersTurnMap: Record<string, { max?: number | null; allow?: number | null; scope?: TurnLimitScope }>;
}

interface ModelCheckView {
  legId: string;
  phase: "running" | "ok" | "error";
  reply?: string;
  error?: string;
  latencyMs?: number;
  credLabel?: string;
  protocol?: string;
}

interface BatchCheckItem {
  item_id?: string;
  order?: number;
  occurrence_path?: string[];
  leg_id?: string;
  cred_id?: string;
  cred_label?: string;
  model_id?: string;
  status?: string;
  latency_ms?: number;
  safe_message?: string;
  safe_reply?: string;
  error_code?: string;
  skip_reason?: string;
  protocol?: string;
  http_status?: number;
  started_at?: string;
  finished_at?: string;
}

interface BatchCheckView {
  scope: "leg_models" | "chain";
  targetId: string;
  source: "live" | "draft";
  revision: number | string;
  previewId?: string;
  jobId?: string;
  jobRevision?: number;
  status: string;
  items: BatchCheckItem[];
  requestCount: number;
  error?: string;
  completed_count?: number;
  total?: number;
  passed?: number;
  failed?: number;
  skipped?: number;
  unsupported?: number;
  listingComplete?: string;
  warnings?: string[];
}

type InspectorTab = "gates" | "limits" | "diagnostics";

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
  @state() private providersTurnMap: Record<string, { max?: number | null; allow?: number | null; scope?: TurnLimitScope }> = {};
  @state() private clients: StudioClientInfo[] = [];
  @state() private draft: ActiveDraftSession | null = getActiveDraft();
  @state() private selectedLegId = "";
  @state() private selectedTplId = "";
  @state() private selectedChainNode: { tplId: string; index: number } | null = null;
  @state() private hookDraft: HookFormDraft | null = null;
  @state() private loading = true;
  @state() private error = "";
  @state() private busy = false;
  @state() private modelCheck: ModelCheckView | null = null;
  @state() private batchCheck: BatchCheckView | null = null;
  @state() private batchChecksByScope: Record<string, BatchCheckView> = {};
  @state() private expandedBatchItems: Record<string, boolean> = {};
  @state() private checkSourceChoice: "displayed" | "live" = "displayed";
  @state() private checkCredentialId = "";
  @state() private batchSetupLegId = "";
  @state() private checkIncludeDisabled = false;
  @state() private modelListOpen = false;
  @state() private modelSearch = "";
  @state() private providerModelsById: Record<string, string[]> = {};
  @state() private providerModelLoading: Record<string, boolean> = {};
  @state() private providerModelErrors: Record<string, string> = {};
  @state() private inspectorTab: InspectorTab = "gates";
  @state() private inspectorOpen = false;
  @state() private narrow = false;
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
  @state() private simTurnLimitScope: TurnLimitScope = "turn";
  @state() private simResult: Record<string, unknown> | null = null;
  @state() private searchQuery = "";
  @state() private favoriteTplIds: string[] = [];
  @state() private openTplId = "";
  @state() private orderMessage = "";
  @state() private reordering = false;
  private _openRestored = false;

  private _dragCleanup: (() => void) | null = null;
  private _mediaNarrow: MediaQueryList | null = null;
  private _savedRootOverflow: string | null = null;
  private _ready = createReadyLatch();
  private _hasData = false;
  private _selectionUserId = getActiveUserId();
  private _providerModelProbeSeq: Record<string, number> = {};

  get whenReady(): Promise<void> {
    return this._ready.promise;
  }

  protected createRenderRoot() { return this; }

  connectedCallback() {
    super.connectedCallback();
    this._restoreSelection();
    if (typeof window.matchMedia === "function") {
      this._mediaNarrow = window.matchMedia("(max-width: 639px)");
      this.narrow = this._mediaNarrow.matches;
      this._mediaNarrow.addEventListener?.("change", this._onNarrowChange);
    }
    window.addEventListener("nh-user-changed", this._onUserChanged);
    window.addEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.addEventListener("nh-sse-event", this._onSse);
    void this._resumeBatchChecks();
    const cached = readScreenCache<StudioCacheData>(this, "studio:data");
    if (cached) {
      this._applyLoadedData(cached);
      this.loading = false;
      this._ready.resolve();
      void this._load(false);
    } else {
      void this._load(true);
    }
  }

  disconnectedCallback() {
    this._saveSelection();
    this._mediaNarrow?.removeEventListener?.("change", this._onNarrowChange);
    this._mediaNarrow = null;
    this.inspectorOpen = false;
    this._setBackgroundScrollLock(false);
    super.disconnectedCallback();
    window.removeEventListener("nh-user-changed", this._onUserChanged);
    this._ready.resolve();
    this._dragCleanup?.();
    this._dragCleanup = null;
    window.removeEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.removeEventListener("nh-sse-event", this._onSse);
  }

  protected willUpdate(changed: PropertyValues) {
    if (changed.has("selectedLegId")) {
      this.modelListOpen = false;
      this.modelSearch = "";
    }
    if (this.focusLegId && (changed.has("focusLegId") || !this._hasData)) {
      this.selectedLegId = this.focusLegId;
      this.selectedTplId = "";
      this.selectedChainNode = null;
      this.hookDraft = null;
      if (this._hasData) this._validateSelection();
      const owner = this._templates().find((t) => getChainItems(t).some((it) => it.type === "leg" && it.leg_id === this.focusLegId));
      if (owner) this.openTplId = owner.id;
    }
    if ((changed.has("selectedLegId") || changed.has("focusLegId"))
      && this.modelCheck && this.modelCheck.legId !== this.selectedLegId) {
      this.modelCheck = null;
    }
  }

  protected updated(changed: PropertyValues) {
    if (this.isConnected && (changed.has("selectedLegId") || changed.has("selectedTplId")
      || changed.has("selectedChainNode") || changed.has("loading") || changed.has("focusLegId"))) {
      this._saveSelection();
    }
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) void this._load(false);
  }

  private _restoreSelection(): void {
    this._selectionUserId = getActiveUserId();
    const saved = readUserUiState(this._selectionUserId).studio;
    this.selectedLegId = typeof saved?.legId === "string" ? saved.legId : "";
    this.selectedTplId = typeof saved?.tplId === "string" ? saved.tplId : "";
    const node = saved?.chainNode;
    this.selectedChainNode = node && typeof node.tplId === "string"
      && typeof node.index === "number" && Number.isInteger(node.index) && node.index >= 0
      ? { tplId: node.tplId, index: node.index } : null;
    this.modelListOpen = false;
    this.modelSearch = "";
    this.hookDraft = null;
    this.favoriteTplIds = Array.isArray(saved?.favoriteTplIds)
      ? saved.favoriteTplIds.filter((id): id is string => typeof id === "string") : [];
    this.openTplId = typeof saved?.openTplId === "string" ? saved.openTplId : "";
    this._openRestored = typeof saved?.openTplId === "string";
    this.searchQuery = "";
  }

  private _saveSelection(): void {
    if (!this._hasData || this._selectionUserId !== getActiveUserId()) return;
    patchUserUiState({ studio: {
      legId: this.selectedLegId,
      tplId: this.selectedTplId,
      chainNode: this.selectedChainNode,
      ...(this.favoriteTplIds.length ? { favoriteTplIds: this.favoriteTplIds } : {}),
      ...(this._openRestored ? { openTplId: this.openTplId } : {}),
      ...(readUserUiState(this._selectionUserId).studio?.recentModelsByProvider
        ? { recentModelsByProvider: readUserUiState(this._selectionUserId).studio?.recentModelsByProvider }
        : {}),
    } }, this._selectionUserId);
  }

  private _modelsForProvider(leg: StudioLeg): string[] {
    return this.providerModelsById[leg.provider_id] ?? [];
  }

  private _recentModels(providerId: string): string[] {
    const leg = this.legs.find((item) => item.provider_id === providerId);
    if (!leg) return [];
    const saved = readUserUiState(this._selectionUserId).studio?.recentModelsByProvider?.[providerId] ?? [];
    const available = new Set(this._modelsForProvider(leg));
    return saved.filter((modelId) => available.has(modelId)).slice(0, 3);
  }

  private async _loadProviderModels(providerId: string): Promise<void> {
    const seq = (this._providerModelProbeSeq[providerId] ?? 0) + 1;
    this._providerModelProbeSeq[providerId] = seq;
    this.providerModelsById = { ...this.providerModelsById, [providerId]: [] };
    this.providerModelLoading = { ...this.providerModelLoading, [providerId]: true };
    this.providerModelErrors = { ...this.providerModelErrors, [providerId]: "" };
    try {
      const res = await apiPost<{ ok?: boolean; models?: string[]; error?: string }>(
        `/api/providers/${encodeURIComponent(providerId)}/probe`, {},
      );
      if (seq !== this._providerModelProbeSeq[providerId]) return;
      const models = res.ok && Array.isArray(res.models) ? [...new Set(res.models.filter(Boolean))].sort((a, b) => a.localeCompare(b)) : [];
      this.providerModelsById = { ...this.providerModelsById, [providerId]: models };
      this.providerModelErrors = {
        ...this.providerModelErrors,
        [providerId]: res.ok ? "" : (res.error || "Provider không trả về danh sách model."),
      };
    } catch (err) {
      if (seq !== this._providerModelProbeSeq[providerId]) return;
      this.providerModelsById = { ...this.providerModelsById, [providerId]: [] };
      this.providerModelErrors = {
        ...this.providerModelErrors,
        [providerId]: err instanceof Error ? err.message : String(err),
      };
    } finally {
      if (seq === this._providerModelProbeSeq[providerId]) {
        this.providerModelLoading = { ...this.providerModelLoading, [providerId]: false };
      }
    }
  }

  private _toggleProviderModelList(leg: StudioLeg): void {
    if (this.modelListOpen) {
      this.modelListOpen = false;
      this.modelSearch = "";
      return;
    }
    this.modelListOpen = true;
    this.modelSearch = "";
    void this._loadProviderModels(leg.provider_id);
  }

  private async _chooseLegModel(leg: StudioLeg, modelId: string): Promise<void> {
    this.modelListOpen = false;
    this.modelSearch = "";
    if (modelId === (this._effectiveLeg(leg.id)?.model_id || leg.model_id)) return;
    const appliedToDraft = await this._setLegAttr(leg.id, "model_id", modelId);
    if (!appliedToDraft) return;
    const previous = this._recentModels(leg.provider_id).filter((id) => id !== modelId);
    const recentModelsByProvider = { ...(readUserUiState(this._selectionUserId).studio?.recentModelsByProvider ?? {}), [leg.provider_id]: [modelId, ...previous].slice(0, 3) };
    patchUserUiState({ studio: { ...readUserUiState(this._selectionUserId).studio, recentModelsByProvider } }, this._selectionUserId);
  }

  private _onUserChanged = (): void => {
    this.batchCheck = null;
    this.batchChecksByScope = {};
    this.expandedBatchItems = {};
    this.checkCredentialId = "";
    this.checkSourceChoice = "displayed";
    this._restoreSelection();
    this.inspectorOpen = false;
    this._setBackgroundScrollLock(false);
    this.scriptDlgOpen = false;
    if (this._hasData) this._validateSelection();
  };

  private _onNarrowChange = (e: MediaQueryListEvent): void => {
    this.narrow = e.matches;
    if (!e.matches) this.inspectorOpen = false;
    this._setBackgroundScrollLock(this.inspectorOpen && this.narrow);
  };

  private _setBackgroundScrollLock(locked: boolean): void {
    if (locked) {
      if (this._savedRootOverflow === null) {
        this._savedRootOverflow = document.documentElement.style.overflow;
        document.documentElement.style.overflow = "hidden";
      }
    } else if (this._savedRootOverflow !== null) {
      document.documentElement.style.overflow = this._savedRootOverflow;
      this._savedRootOverflow = null;
    }
  }

  private _openInspector(): void {
    this.inspectorOpen = true;
    this._setBackgroundScrollLock(this.narrow);
    void this.updateComplete.then(() => {
      if (this.inspectorOpen) this.querySelector<HTMLElement>(".nh-studio-sheet-close")?.focus({ preventScroll: true });
    });
  }

  private _closeInspector(restoreFocus = true): void {
    if (!this.inspectorOpen) return;
    this.inspectorOpen = false;
    this._setBackgroundScrollLock(false);
    if (restoreFocus) {
      void this.updateComplete.then(() => {
        if (this.isConnected && !this.inspectorOpen) {
          this.querySelector<HTMLButtonElement>(".nh-studio-inspector-dock")?.focus({ preventScroll: true });
        }
      });
    }
  }

  private _onInspectorKeydown = (e: KeyboardEvent): void => {
    if (!this.inspectorOpen || !this.narrow) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      this._closeInspector();
      return;
    }
    if (e.key !== "Tab") return;
    const root = e.currentTarget as HTMLElement;
    const focusables = Array.from(root.querySelectorAll<HTMLElement>(
      'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
    )).filter((el) => !el.closest("[hidden]") && el.tabIndex >= 0 && el.getClientRects().length > 0);
    if (focusables.length === 0) {
      e.preventDefault();
      return;
    }
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    const active = document.activeElement;
    if (e.shiftKey && (active === first || !root.contains(active))) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && (active === last || !root.contains(active))) {
      e.preventDefault();
      first.focus();
    }
  };

  private _modelSearchId(legId: string): string {
    return `nh-studio-model-search-${encodeURIComponent(legId)}`;
  }

  private _selectInspectorTab(tab: InspectorTab): void {
    this.inspectorTab = tab;
  }

  private _onDraftSync = (e: CustomEvent<ActiveDraftSession | null>) => {
    const prev = this.draft;
    const next = e.detail;
    this.draft = next;
    if (prev !== null && next === null) {
      this.selectedChainNode = null;
      this.hookDraft = null;
    }
  };

  private _onSse = (e: Event) => {
    const det = (e as CustomEvent<{ ev?: string }>).detail;
    if (det?.ev === "routing_committed" || det?.ev === "snapshot_reloaded") {
      clearEmptyActiveDraft();
      void this._load(false);
    }
  };

  private _applyLoadedData(payload: StudioCacheData, prevNodeItem?: ChainItem): void {
    this.version = payload.version;
    const active = getActiveDraft();
    if (active && active.changes_count === 0 && active.base_version !== this.version) {
      clearEmptyActiveDraft();
    }
    this.liveTemplates = payload.liveTemplates;
    this.clients = payload.clients;
    this.legs = payload.legs;
    this.providersMap = payload.providersMap;
    this.providersStatusMap = payload.providersStatusMap;
    this.providersTurnMap = payload.providersTurnMap;
    this._hasData = true;
    this._validateSelection(prevNodeItem);
    if (!this.clients.some((c) => c.name === this.simClient || c.id === this.simClient)) {
      this.simClient = this.clients[0]?.name || "";
    }
  }

  private _validateSelection(prevNodeItem?: ChainItem): void {
    if (!this.legs.some((l) => l.id === this.selectedLegId)) this.selectedLegId = "";
    const curTpls = this._templates();
    if (!curTpls.some((t) => t.id === this.selectedTplId)) this.selectedTplId = "";
    if (!this._openRestored || (this.openTplId && !curTpls.some((t) => t.id === this.openTplId))) {
      this.openTplId = this.selectedChainNode?.tplId || this.selectedTplId
        || curTpls.find((t) => getChainItems(t).some((it) => it.type === "leg" && it.leg_id === this.selectedLegId))?.id
        || curTpls[0]?.id || "";
    }
    if (this.selectedChainNode) {
      const nodeTpl = curTpls.find((t) => t.id === this.selectedChainNode!.tplId);
      const nodeItem = nodeTpl ? getChainItems(nodeTpl)[this.selectedChainNode.index] : undefined;
      if (!nodeItem || (nodeItem.type !== "hook" && nodeItem.type !== "template")) {
        this.selectedChainNode = null;
        this.hookDraft = null;
      } else if (nodeItem.type === "template") {
        this.hookDraft = null;
      } else if (prevNodeItem !== undefined && JSON.stringify(prevNodeItem) !== JSON.stringify(nodeItem)) {
        this.hookDraft = hookToFormDraft(nodeItem);
      }
    }
  }

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    const prevTpls = this._templates();
    const prevNodeItem = this.selectedChainNode
      ? (() => {
          const pt = prevTpls.find((t) => t.id === this.selectedChainNode!.tplId);
          return pt ? getChainItems(pt)[this.selectedChainNode!.index] : undefined;
        })()
      : undefined;
    try {
      const [sRes, cRes] = await Promise.all([
        apiGet<{ version: number; templates: DraftTemplate[]; clients: StudioClientInfo[] }>("/api/routing/state"),
        apiGet<{ providers: Array<{ id: string; name: string; status?: string; max_requests_per_turn?: number | null; allow_requests_per_turn?: number | null; turn_limit_scope?: TurnLimitScope }>; legs: StudioLeg[] }>("/api/routing/catalog"),
      ]);
      const payload: StudioCacheData = {
        version: sRes.version ?? 1,
        liveTemplates: sRes.templates ?? [],
        clients: sRes.clients ?? [],
        legs: cRes.legs ?? [],
        providersMap: Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, p.name])),
        providersStatusMap: Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, p.status ?? "active"])),
        providersTurnMap: Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, { max: p.max_requests_per_turn, allow: p.allow_requests_per_turn, scope: p.turn_limit_scope }])),
      };
      this._applyLoadedData(payload, prevNodeItem);
      writeScreenCache(this, "studio:data", payload);
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      this.loading = false;
      this._ready.resolve();
    }
  }

  private _templates(): DraftTemplate[] { return this.draft?.state.templates ?? this.liveTemplates; }

  private _displayTemplates(): DraftTemplate[] {
    const tpls = this._templates();
    return [...tpls.filter((t) => this.favoriteTplIds.includes(t.id)), ...tpls.filter((t) => !this.favoriteTplIds.includes(t.id))];
  }

  private _openLane(tplId: string): void {
    this.openTplId = tplId;
    this._openRestored = true;
    this._saveSelection();
  }

  private async _toggleFavorite(tplId: string): Promise<void> {
    this.favoriteTplIds = this.favoriteTplIds.includes(tplId)
      ? this.favoriteTplIds.filter((id) => id !== tplId) : [...this.favoriteTplIds, tplId];
    patchUserUiState({ studio: { ...readUserUiState().studio, favoriteTplIds: this.favoriteTplIds } });
    await this.updateComplete;
    [...this.querySelectorAll<HTMLButtonElement>("[data-favorite]")]
      .find((button) => button.dataset.favorite === tplId)?.focus({ preventScroll: true });
  }

  private async _moveLane(tplId: string, toIndex: number): Promise<void> {
    if (this.reordering) return;
    const shown = this._displayTemplates();
    const from = shown.findIndex((t) => t.id === tplId);
    const target = shown[toIndex];
    if (from < 0 || !target || from === toIndex
      || this.favoriteTplIds.includes(tplId) !== this.favoriteTplIds.includes(target.id)) return;
    const slots = shown.filter((t) => this.favoriteTplIds.includes(t.id) === this.favoriteTplIds.includes(tplId));
    const fromSlot = slots.findIndex((t) => t.id === tplId);
    const targetSlot = slots.findIndex((t) => t.id === target.id);
    const moved = [...slots];
    const [moving] = moved.splice(fromSlot, 1);
    moved.splice(targetSlot, 0, moving);
    let index = 0;
    const order = this._templates().map((t) => slots.some((x) => x.id === t.id) ? moved[index++].id : t.id);
    this.reordering = true;
    try {
      await applyDraftOpWithState("reorder_templates", { template_ids: order }, (prev) => {
        const byId = new Map(prev.templates.map((t) => [t.id, t]));
        prev.templates = order.map((id, sort_order) => ({ ...byId.get(id)!, sort_order }));
        return prev;
      }, this.version);
      this.orderMessage = `Dây ${shown[from].name}: vị trí ${toIndex + 1}/${shown.length} · đã lưu vào bản nháp`;
      await this.updateComplete;
      [...this.querySelectorAll<HTMLElement>("[data-tpl-id]")]
        .find((lane) => lane.dataset.tplId === tplId)?.querySelector<HTMLButtonElement>(".nh-studio-lane__handle")?.focus({ preventScroll: true });
    } catch (err) {
      pushToast({ variant: "error", title: "Không đổi được thứ tự dây", description: err instanceof Error ? err.message : String(err) });
    } finally { this.reordering = false; }
  }

  private _searchResults() {
    const q = this.searchQuery.trim().toLocaleLowerCase("vi");
    if (!q) return [];
    return this._displayTemplates().flatMap((tpl) => {
      const ids = [...new Set(expandTemplateLegIds(tpl.id, this._templates()))];
      return ids.flatMap((id) => {
        const leg = this._effectiveLeg(id);
        if (!leg) return [];
        const haystack = [tpl.name, tpl.id, leg.id, leg.name, leg.model_id, this.providersMap[leg.provider_id], leg.provider_id].join(" ").toLocaleLowerCase("vi");
        if (!q.split(/\s+/).every((word) => haystack.includes(word))) return [];
        const owner = this._templates().find((t) => t.id === tpl.id && getChainItems(t).some((it) => it.type === "leg" && it.leg_id === id))
          ?? this._templates().find((t) => getChainItems(t).some((it) => it.type === "leg" && it.leg_id === id));
        return owner ? [{ tpl, owner, leg }] : [];
      });
    });
  }

  private async _chooseSearchResult(tplId: string, legId: string): Promise<void> {
    this.selectedTplId = tplId; this.selectedLegId = legId;
    this.selectedChainNode = null; this.hookDraft = null;
    this.searchQuery = ""; this._openLane(tplId);
    await this.updateComplete;
    const laneWrap = [...this.querySelectorAll<HTMLElement>("[data-tpl-id]")].find((node) => node.dataset.tplId === tplId);
    const lane = laneWrap?.querySelector("nh-collapsible");
    await (lane as LitElement | null)?.updateComplete;
    const card = [...(lane?.querySelectorAll<HTMLElement>("nh-leg-card") ?? [])]
      .find((node) => node.getAttribute("leg-id") === legId);
    (card?.querySelector(".nh-leg-card__select-btn") as HTMLElement | null)?.focus();
  }

  private _renderSearch() {
    const results = this._searchResults();
    return html`<search class="nh-studio-search" aria-label="Tìm trong Studio">
      <label for="studio-search">Tìm leg hoặc dây</label>
      <div class="nh-studio-search__input"><input id="studio-search" data-studio-search type="search"
        placeholder="Tên leg, ID, provider, model hoặc tên dây…" autocomplete="off" spellcheck="false"
        .value=${this.searchQuery} @input=${(e: Event) => { this.searchQuery = (e.target as HTMLInputElement).value; }}
        @keydown=${(e: KeyboardEvent) => { if (e.key === "Escape") this.searchQuery = ""; }}>
        <button type="button" data-clear-search @click=${() => { this.searchQuery = ""; this.querySelector<HTMLInputElement>("[data-studio-search]")?.focus(); }}>Xóa tìm</button>
      </div>
      <p class="nh-kpi-sub">${this.searchQuery.trim() ? `${results.length} kết quả · chọn để mở đúng dây` : `${this._templates().length} dây · ★ ghim dây thường sửa · kéo tay nắm để đổi thứ tự`}</p>
      ${this.searchQuery.trim() ? html`<div class="nh-studio-search__results">
        ${results.length ? html`<ul>${results.map(({ tpl, owner, leg }) => html`<li><button type="button" data-search-leg=${leg.id}
          @click=${() => void this._chooseSearchResult(owner.id, leg.id)}>
          <strong>${leg.name || leg.id} <small>${leg.id}</small></strong>
          <span>${this.providersMap[leg.provider_id] || leg.provider_id} · ${leg.model_id}</span>
          <small>${tpl.name}${owner.id !== tpl.id ? ` → ${owner.name}` : ""}</small>
        </button></li>`)}</ul>` : html`<p>Không tìm thấy leg hoặc dây phù hợp.</p>`}
      </div>` : nothing}
    </search>`;
  }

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

  private _remapSelectionAfterMove(tplId: string, fromIdx: number, toIdx: number): void {
    const sel = this.selectedChainNode;
    if (!sel || sel.tplId !== tplId) return;
    let nextIdx = sel.index;
    if (sel.index === fromIdx) nextIdx = toIdx;
    else if (fromIdx < sel.index && sel.index <= toIdx) nextIdx = sel.index - 1;
    else if (toIdx <= sel.index && sel.index < fromIdx) nextIdx = sel.index + 1;
    if (nextIdx !== sel.index) this.selectedChainNode = { tplId, index: nextIdx };
  }

  private _remapSelectionAfterRemove(tplId: string, removedIdx: number): void {
    const sel = this.selectedChainNode;
    if (!sel || sel.tplId !== tplId || removedIdx < 0) return;
    if (sel.index === removedIdx) {
      this.selectedChainNode = null;
      this.hookDraft = null;
    } else if (sel.index > removedIdx) {
      this.selectedChainNode = { tplId, index: sel.index - 1 };
    }
  }

  private async _commitChainItems(tplId: string, nextItems: ChainItem[], errTitle: string): Promise<boolean> {
    try {
      await applyDraftOpWithState(
        "set_attribute",
        { template_id: tplId, attr: "items", value: nextItems },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) setTemplateItems(t, nextItems);
          return prev;
        },
        this.version,
      );
      return true;
    } catch (err) {
      pushToast({ variant: "error", title: errTitle, description: err instanceof Error ? err.message : String(err) });
      return false;
    }
  }

  private async _moveLeg(tplId: string, legId: string, toIndex: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const preItems = tpl ? getChainItems(tpl) : [];
    const fromIdx = preItems.findIndex((x) => x.type === "leg" && x.leg_id === legId);
    const clampedTo = Math.max(0, Math.min(toIndex, Math.max(0, preItems.length - 1)));
    try {
      await applyDraftOpWithState(
        "move_leg",
        { template_id: tplId, leg_id: legId, to_index: toIndex },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) {
            const curItems = getChainItems(t);
            const existing = curItems.find((x) => x.type === "leg" && x.leg_id === legId) ?? { type: "leg" as const, leg_id: legId };
            const items = curItems.filter((x) => !(x.type === "leg" && x.leg_id === legId));
            items.splice(Math.max(0, Math.min(toIndex, items.length)), 0, existing);
            setTemplateItems(t, items);
          }
          return prev;
        },
        this.version,
      );
      if (fromIdx >= 0) this._remapSelectionAfterMove(tplId, fromIdx, clampedTo);
    } catch (err) {
      pushToast({ variant: "error", title: "Không di chuyển được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _moveChainItem(tplId: string, fromIdx: number, toIdx: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    if (!tpl) return;
    const items = [...getChainItems(tpl)];
    if (fromIdx < 0 || fromIdx >= items.length) return;
    const clampedTo = Math.max(0, Math.min(toIdx, items.length - 1));
    if (clampedTo === fromIdx) return;
    const item = items[fromIdx]!;
    if (item.type === "leg" && items.every((x) => x.type === "leg")) {
      await this._moveLeg(tplId, item.leg_id, clampedTo);
      return;
    }
    items.splice(fromIdx, 1);
    items.splice(clampedTo, 0, item);
    const ok = await this._commitChainItems(tplId, items, "Không di chuyển được mục trong dây");
    if (!ok) return;
    this._remapSelectionAfterMove(tplId, fromIdx, clampedTo);
    this.orderMessage = `Đã chuyển bước ${fromIdx + 1} tới vị trí ${clampedTo + 1}/${items.length} trong bản nháp`;
  }

  private async _addLeg(tplId: string, legId: string): Promise<void> {
    try {
      await applyDraftOpWithState(
        "add_leg",
        { template_id: tplId, leg_id: legId },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t && !t.leg_ids.includes(legId)) {
            const nextItems = [...getChainItems(t), { type: "leg" as const, leg_id: legId }];
            setTemplateItems(t, nextItems);
            t.new_leg_ids = [...(t.new_leg_ids || []), legId];
          }
          return prev;
        },
        this.version,
      );
      this.selectedLegId = legId;
      this.selectedTplId = tplId;
      this.selectedChainNode = null;
      this.hookDraft = null;
    } catch (err) {
      pushToast({ variant: "error", title: "Không thêm được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _removeLeg(tplId: string, legId: string): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const removedIdx = tpl ? getChainItems(tpl).findIndex((x) => x.type === "leg" && x.leg_id === legId) : -1;
    try {
      await applyDraftOpWithState(
        "remove_leg",
        { template_id: tplId, leg_id: legId },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) {
            const nextItems = getChainItems(t).filter((x) => !(x.type === "leg" && x.leg_id === legId));
            setTemplateItems(t, nextItems);
          }
          return prev;
        },
        this.version,
      );
      this._remapSelectionAfterRemove(tplId, removedIdx);
    } catch (err) {
      pushToast({ variant: "error", title: "Không gỡ được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _addHook(tplId: string, presetId: string): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    if (!tpl) return;
    const hook_type = HOOK_ADD_ITEMS.find((item) => item.id === presetId)?.id;
    if (!hook_type) return;
    const hook: ChainHookItem = { type: "hook", hook_type, id: `hook-${Date.now()}` };
    if (hook_type === "time_lock") {
      hook.mode = "allow";
      hook.time_windows = defaultTimeWindows();
    } else if (hook_type === "set_headers") {
      hook.headers = {};
    } else if (hook_type === "override_ua") {
      hook.ua_mode = "override";
      hook.user_agent = "";
    }
    const items = [...getChainItems(tpl)];
    const insertIdx = items.length;
    items.push(hook);
    const ok = await this._commitChainItems(tplId, items, "Không thêm được Hook");
    if (!ok) return;
    this.selectedTplId = tplId;
    this.selectedChainNode = { tplId, index: insertIdx };
    this.hookDraft = hookToFormDraft(hook);
  }

  private async _saveHook(tplId: string, index: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const hd = this.hookDraft;
    if (!tpl || !hd) return;
    if (hd.hook_type === "time_lock") {
      const errors = validateTimeWindows(hd.time_windows);
      const invalidIndex = errors.findIndex((e) => Object.keys(e).length > 0);
      if (!hd.time_windows.length || invalidIndex >= 0) {
        this.hookDraft = { ...hd, time_touched: errors.flatMap((e, i) => Object.keys(e).map((key) => `${i}.${key}`)) };
        await this.updateComplete;
        const invalidKey = Object.keys(errors[invalidIndex] ?? {})[0];
        this.querySelector<HTMLInputElement>(`[data-time-window="${invalidIndex}"] [data-time-field="${invalidKey}"] input`)?.focus();
        if (!hd.time_windows.length) pushToast({ variant: "error", title: "Cần ít nhất một khoảng giờ" });
        return;
      }
    }
    const items = [...getChainItems(tpl)];
    const prev = items[index];
    if (!prev || prev.type !== "hook") return;
    const nextHook: ChainHookItem = {
      type: "hook",
      hook_type: hd.hook_type,
      id: prev.id || `hook-${Date.now()}`,
      ...(prev.label ? { label: prev.label } : {}),
    };
    if (hd.hook_type === "time_lock") {
      nextHook.mode = hd.mode;
      nextHook.time_windows = timeWindowsToWire(hd.time_windows);
    } else if (hd.hook_type === "override_ua" || hd.hook_type === "set_headers") {
      const { headers, error } = parseExtraHeadersText(hd.headers_text);
      if (error) {
        pushToast({ variant: "error", title: error });
        return;
      }
      if (Object.keys(headers).length) nextHook.headers = headers;
      if (hd.hook_type === "override_ua") {
        nextHook.ua_mode = hd.ua_mode;
        if (hd.user_agent.trim()) nextHook.user_agent = hd.user_agent.trim();
      }
    }
    items[index] = nextHook;
    const ok = await this._commitChainItems(tplId, items, "Lưu Hook thất bại");
    if (!ok) return;
    pushToast({ variant: "success", title: "Đã lưu Hook vào bản nháp" });
  }

  private async _addSubchain(tplId: string, subTplId: string): Promise<void> {
    const tpls = this._templates();
    if (wouldSubchainCreateCycle(tpls, tplId, subTplId)) {
      pushToast({ variant: "error", title: "Không thể chèn dây con vì sẽ tạo vòng lặp" });
      return;
    }
    const tpl = tpls.find((t) => t.id === tplId);
    if (!tpl) return;
    const items = [...getChainItems(tpl), { type: "template" as const, template_id: subTplId }];
    const ok = await this._commitChainItems(tplId, items, "Không thêm được dây con");
    if (!ok) return;
    this.selectedTplId = tplId;
    this.selectedChainNode = { tplId, index: items.length - 1 };
    this.hookDraft = null;
  }

  private async _removeChainItem(tplId: string, index: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    if (!tpl) return;
    const items = [...getChainItems(tpl)];
    const target = items[index];
    if (!target) return;
    if (target.type === "leg") {
      await this._removeLeg(tplId, target.leg_id);
      return;
    }
    items.splice(index, 1);
    const ok = await this._commitChainItems(tplId, items, "Không xóa được bước trong dây");
    if (!ok) return;
    this._remapSelectionAfterRemove(tplId, index);
  }

  private async _setChainLegEnabled(tplId: string, legId: string, nextEnabled?: boolean): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const curItem = tpl
      ? getChainItems(tpl).find((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg" && it.leg_id === legId)
      : undefined;
    const effNext = typeof nextEnabled === "boolean" ? nextEnabled : curItem?.enabled === false;
    try {
      await applyDraftOpWithState(
        "set_attribute",
        { template_id: tplId, leg_id: legId, attr: "enabled", value: effNext },
        (prev, res) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) {
            if (Array.isArray(res.items)) {
              setTemplateItems(t, res.items as ChainItem[]);
            } else {
              const nextItems = getChainItems(t).map((it) => {
                if (it.type !== "leg" || it.leg_id !== legId) return it;
                return effNext ? { type: "leg" as const, leg_id: legId } : { type: "leg" as const, leg_id: legId, enabled: false };
              });
              setTemplateItems(t, nextItems);
            }
          }
          return prev;
        },
        this.version,
      );
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật trạng thái leg trên dây thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _setLegAttr(legId: string, attr: string, value: unknown): Promise<boolean> {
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
      return true;
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật leg thất bại", description: err instanceof Error ? err.message : String(err) });
      return false;
    }
  }

  private async _commit(): Promise<void> {
    this.busy = true;
    try {
      const res = await commitActiveDraft("Studio: lưu thay đổi cấu hình");
      this.hookDraft = null;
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

  private async _discardDraft(): Promise<void> {
    try {
      await discardActiveDraft();
    } catch (err) {
      pushToast({ variant: "error", title: "Hủy bản nháp thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.selectedChainNode = null;
      this.hookDraft = null;
    }
  }

  private async _undo(): Promise<void> {
    try {
      await apiPost("/api/routing/undo", {});
      clearEmptyActiveDraft();
      this.selectedChainNode = null;
      this.hookDraft = null;
      pushToast({ variant: "success", title: "Đã hoàn tác 1 phiên bản" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Hoàn tác thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _checkModel(leg: StudioLeg): Promise<void> {
    if (this.modelCheck?.legId === leg.id && this.modelCheck.phase === "running") return;
    this.modelCheck = { legId: leg.id, phase: "running" };
    try {
      const res = await apiPost<{
        ok: boolean;
        reply?: string;
        error?: string;
        latency_ms?: number;
        cred_label?: string;
        protocol?: string;
      }>(`/api/legs/${encodeURIComponent(leg.id)}/check-model`, {});
      if (res.ok) {
        this.modelCheck = {
          legId: leg.id,
          phase: "ok",
          reply: res.reply || "",
          latencyMs: res.latency_ms,
          credLabel: res.cred_label,
          protocol: res.protocol,
        };
      } else {
        this.modelCheck = {
          legId: leg.id,
          phase: "error",
          error: res.error || "Không rõ lỗi",
          latencyMs: res.latency_ms,
          credLabel: res.cred_label,
          protocol: res.protocol,
        };
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      this.modelCheck = { legId: leg.id, phase: "error", error: msg };
    }
  }

  private _checkSource(): "live" | "draft" {
    return this.checkSourceChoice === "live" || !this.draft ? "live" : "draft";
  }

  private _checkRevision(source: "live" | "draft"): number {
    return source === "draft" ? Number(this.draft?.draft_revision ?? 0) : Number(this.version);
  }

  private _batchKey(scope: "leg_models" | "chain", targetId: string): string { return `${scope}:${targetId}`; }

  private _setBatch(check: BatchCheckView): void {
    this.batchChecksByScope = { ...this.batchChecksByScope, [this._batchKey(check.scope, check.targetId)]: check };
    this.batchCheck = check;
  }

  private async _resumeBatchChecks(): Promise<void> {
    try {
      const jobs = await apiGet<Array<{ id: string; scope: "leg_models" | "chain"; owner_scope?: string; source: "live" | "draft"; source_revision: number | string; status: string; revision: number; items?: BatchCheckItem[]; total?: number; completed_count?: number; passed?: number; failed?: number; skipped?: number; unsupported?: number; leg_id?: string; template_id?: string }>>("/api/model-checks?active=true");
      for (const job of jobs) {
        if (this._isBatchTerminal(job.status)) continue;
        const targetId = job.scope === "chain" ? job.template_id : job.leg_id;
        if (!targetId || !this.isConnected) continue;
        const check: BatchCheckView = { scope: job.scope, targetId, source: job.source, revision: job.source_revision, jobId: job.id, jobRevision: job.revision, status: job.status, items: job.items || [], requestCount: job.total || job.items?.length || 0, total: job.total, completed_count: job.completed_count, passed: job.passed, failed: job.failed, skipped: job.skipped, unsupported: job.unsupported };
        this._setBatch(check);
        void this._pollBatch(job.id, `resume:${job.id}`, this._batchKey(job.scope, targetId));
      }
    } catch { /* active-job recovery is best effort; keep existing screen state */ }
  }

  private async _previewBatch(scope: "leg_models" | "chain", targetId: string, source = this._checkSource(), credId = this.checkCredentialId): Promise<void> {
    const key = this._batchKey(scope, targetId);
    const existing = this.batchChecksByScope[key];
    if (existing && ["running", "queued", "cancelling"].includes(existing.status)) return;
    const revision = this._checkRevision(source);
    this._setBatch({ scope, targetId, source, revision, status: "previewing", items: [], requestCount: 0 });
    try {
      const body = scope === "leg_models"
        ? { scope, leg_id: targetId, source, ...(credId ? { cred_id: credId } : {}), ...(source === "draft" ? { draft_id: this.draft?.draft_id, expected_revision: revision } : { expected_version: revision }) }
        : { scope, template_id: targetId, source, include_disabled: true, ...(source === "draft" ? { draft_id: this.draft?.draft_id, expected_revision: revision } : { expected_version: revision }) };
      const preview = await apiPost<{ preview_id: string; source: "live" | "draft"; revision: number | string; items: BatchCheckItem[]; request_count: number; listing_complete?: string; errors?: string[]; warnings?: string[] }>("/api/model-checks/preview", body);
      if (this.batchChecksByScope[key]?.status !== "previewing") return;
      this._setBatch({ scope, targetId, source: preview.source || source, revision: preview.revision ?? revision, previewId: preview.preview_id, status: "preview", items: preview.items || [], requestCount: Number(preview.request_count ?? preview.items?.length ?? 0), error: preview.errors?.join("; "), listingComplete: preview.listing_complete, warnings: preview.warnings });
    } catch (err) {
      if (this.batchChecksByScope[key]?.status === "previewing") this._setBatch({ scope, targetId, source, revision, status: "error", items: [], requestCount: 0, error: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _runChainCheck(targetId: string): Promise<void> {
    this.checkIncludeDisabled = true;
    await this._previewBatch("chain", targetId, this.draft ? "draft" : "live");
    const check = this.batchChecksByScope[this._batchKey("chain", targetId)];
    if (check?.status === "preview" && check.previewId && !check.error) {
      await this._startBatch("chain", targetId);
    }
  }

  private async _startBatch(scope?: "leg_models" | "chain", targetId?: string): Promise<void> {
    const current = scope && targetId ? this.batchChecksByScope[this._batchKey(scope, targetId)] : this.batchCheck;
    if (!current?.previewId || current.status !== "preview") return;
    this._setBatch({ ...current, status: "starting" });
    try {
      const job = await apiPost<{ id: string; status: string; revision: number; items?: BatchCheckItem[]; total?: number; completed_count?: number; passed?: number; failed?: number; skipped?: number; unsupported?: number }>("/api/model-checks", {
        preview_id: current.previewId,
        client_run_id: globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      });
      const key = this._batchKey(current.scope, current.targetId);
      if (this.batchChecksByScope[key]?.previewId !== current.previewId) return;
      const next = { ...current, jobId: job.id, jobRevision: job.revision, status: job.status, items: job.items || current.items, total: job.total, completed_count: job.completed_count, passed: job.passed, failed: job.failed, skipped: job.skipped, unsupported: job.unsupported };
      this._setBatch(next);
      if (!this._isBatchTerminal(job.status)) void this._pollBatch(job.id, current.previewId!, key);
    } catch (err) {
      const key = this._batchKey(current.scope, current.targetId);
      if (this.batchChecksByScope[key]?.previewId === current.previewId) this._setBatch({ ...current, status: "error", error: err instanceof Error ? err.message : String(err) });
    }
  }

  private _isBatchTerminal(status: string): boolean {
    return ["completed", "cancelled", "timed_out", "error"].includes(status);
  }

  private async _pollBatch(jobId: string, previewId: string, key = this.batchCheck ? this._batchKey(this.batchCheck.scope, this.batchCheck.targetId) : ""): Promise<void> {
    while (this.batchChecksByScope[key]?.jobId === jobId && (previewId.startsWith("resume:") || this.batchChecksByScope[key]?.previewId === previewId) && !this._isBatchTerminal(this.batchChecksByScope[key]?.status || "")) {
      try {
        const job = await apiGet<{ id: string; status: string; revision: number; items?: BatchCheckItem[]; total?: number; completed_count?: number; passed?: number; failed?: number; skipped?: number; unsupported?: number }>(`/api/model-checks/${encodeURIComponent(jobId)}`);
        const current = this.batchChecksByScope[key];
        if (current?.jobId !== jobId || (!previewId.startsWith("resume:") && current.previewId !== previewId)) return;
        if (job.revision < (current.jobRevision ?? -1)) continue;
        this._setBatch({ ...current, jobRevision: job.revision, status: job.status, total: job.total, completed_count: job.completed_count, passed: job.passed, failed: job.failed, skipped: job.skipped, unsupported: job.unsupported, items: job.items || current.items });
        if (this._isBatchTerminal(job.status)) return;
      } catch (err) {
        const current = this.batchChecksByScope[key];
        if (current?.jobId === jobId) this._setBatch({ ...current, error: err instanceof Error ? err.message : String(err) });
        return;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 1000));
    }
  }

  private async _cancelBatch(scope?: "leg_models" | "chain", targetId?: string): Promise<void> {
    const current = scope && targetId ? this.batchChecksByScope[this._batchKey(scope, targetId)] : this.batchCheck;
    const jobId = current?.jobId;
    if (!jobId || !current || this._isBatchTerminal(current.status)) return;
    const key = this._batchKey(current.scope, current.targetId);
    this._setBatch({ ...current, status: "cancelling" });
    try {
      const job = await apiPost<{ status: string; revision?: number; items?: BatchCheckItem[]; completed_count?: number; total?: number; passed?: number; failed?: number; skipped?: number; unsupported?: number }>(`/api/model-checks/${encodeURIComponent(jobId)}/cancel`, {});
      const latest = this.batchChecksByScope[key];
      if (latest?.jobId === jobId) this._setBatch({ ...latest, jobRevision: job.revision ?? latest.jobRevision, status: job.status, total: job.total, completed_count: job.completed_count, passed: job.passed, failed: job.failed, skipped: job.skipped, unsupported: job.unsupported, items: job.items || latest.items });
    } catch (err) {
      const latest = this.batchChecksByScope[key];
      if (latest?.jobId === jobId) this._setBatch({ ...latest, error: err instanceof Error ? err.message : String(err) });
    }
  }

  private _renderBatchCheck(scope: "leg_models" | "chain", targetId: string, leg?: StudioLeg) {
    if (scope === "leg_models" && this.batchSetupLegId !== targetId) return nothing;
    const check = this.batchChecksByScope[`${scope}:${targetId}`] ?? (this.batchCheck?.scope === scope && this.batchCheck.targetId === targetId ? this.batchCheck : null);
    if (!check && scope === "leg_models" && leg && this.batchSetupLegId === targetId) return html`<div class="nh-studio-batch-check nh-studio-batch-check__setup" role="region" aria-label="Kiểm tra tất cả model">
      <div class="nh-studio-batch-check__heading"><p>Chọn key và cấu hình sẽ dùng để kiểm tra.</p></div>
      <nh-button size="sm" variant="ghost" label="Đóng thiết lập kiểm tra" @nh-click=${() => { this.batchSetupLegId = ""; }}></nh-button>
      <label class="nh-studio-check-field"><span>Credential</span><select .value=${this.checkCredentialId} @change=${(e: Event) => { this.checkCredentialId = (e.currentTarget as HTMLSelectElement).value; }}>
        ${(leg.credentials || []).filter((cred) => cred.id && cred.status === "active").map((cred) => html`<option value=${cred.id}>${cred.label || cred.id} · ${cred.id}</option>`)}
      </select></label>
      ${this.draft ? html`<label class="nh-studio-check-field"><span>Cấu hình kiểm tra</span><select .value=${this.checkSourceChoice} @change=${(e: Event) => { this.checkSourceChoice = (e.currentTarget as HTMLSelectElement).value as "displayed" | "live"; }}>
        <option value="displayed">Bản nháp</option><option value="live">Cấu hình đang chạy</option>
      </select></label>` : html`<p class="nh-studio-check-source">Sẽ kiểm tra cấu hình đang chạy.</p>`}
      ${!(leg.credentials || []).some((cred) => cred.id && cred.status === "active") ? html`<p role="status">Không có credential active cho leg này. Hãy thêm hoặc kích hoạt credential ở Providers.</p>` : html`<nh-button size="sm" variant="secondary" label="Xem trước tất cả model" @nh-click=${() => void this._previewBatch("leg_models", targetId, this._checkSource(), this.checkCredentialId)}></nh-button>`}
    </div>`;
    if (!check) return nothing;
    const done = Number(check.completed_count ?? check.items.filter((item) => ["passed", "failed", "skipped", "unsupported", "cancelled"].includes(item.status || "")).length);
    const total = Number(check.total ?? check.requestCount);
    const busy = ["previewing", "starting", "queued", "running", "cancelling"].includes(check.status);
    return html`<div class="nh-studio-batch-check" role="region" aria-label=${scope === "chain" ? "Kết quả kiểm tra dây" : "Kết quả kiểm tra tất cả model"}>
      <div class="nh-studio-batch-check__result-heading"><p class="nh-kpi-sub" role="status" aria-live="polite">Nguồn ${check.source === "draft" ? "bản nháp" : "live"} · revision ${check.revision} · ${check.status === "previewing" ? "Đang tạo xem trước…" : check.status === "preview" ? `Sẽ gửi tối đa ${check.requestCount} lượt gọi sinh văn bản, có thể tính phí.` : `Đã xong ${done}/${total} · Đạt ${check.passed ?? 0} · Lỗi ${check.failed ?? 0} · Bỏ qua ${check.skipped ?? 0}${check.unsupported ? ` · Không hỗ trợ ${check.unsupported}` : ""}`}</p><nh-button size="sm" variant="ghost" label="Đóng phần kiểm tra model" @nh-click=${() => { this.batchSetupLegId = ""; }}></nh-button></div>
      ${check.listingComplete ? html`<p>Danh sách provider: ${check.listingComplete}.</p>` : nothing}
      ${check.warnings?.map((warning) => html`<p role="note">${warning}</p>`) ?? nothing}
      ${busy && check.jobId ? html`<progress aria-label="Tiến độ kiểm tra" max=${Math.max(1, total)} value=${done}></progress>` : nothing}
      ${check.error ? html`<nh-note-box variant="error" heading="Không hoàn tất kiểm tra" message=${check.error}></nh-note-box>` : nothing}
       ${check.status === "preview" ? html`<div class="nh-row-wrap"><nh-button size="sm" variant="primary" label=${`Bắt đầu kiểm tra ${check.requestCount} mục`} @nh-click=${() => void this._startBatch(scope, targetId)}></nh-button><nh-button size="sm" variant="ghost" label="Làm mới xem trước" @nh-click=${() => void this._previewBatch(scope, targetId, check.source, this.checkCredentialId)}></nh-button></div>` : nothing}
       ${check.jobId && busy ? html`<nh-button size="sm" variant="secondary-danger" label="Dừng kiểm tra" ?disabled=${check.status === "cancelling"} @nh-click=${() => void this._cancelBatch(scope, targetId)}></nh-button>` : nothing}
       ${check.revision !== this._checkRevision(check.source) ? html`<p role="status">Cấu hình đã thay đổi kể từ lần kiểm tra này; kết quả chỉ mô tả revision ${check.revision}.</p>` : nothing}
       ${check.items.length ? html`<ol>${check.items.map((item, index) => html`<li><details><summary><strong>${item.order ?? index + 1}. ${item.model_id || item.leg_id || "Mục"}</strong> — ${item.status || "queued"}${item.occurrence_path?.length ? html` · occurrence ${item.occurrence_path.join(" → ")}` : nothing}${item.latency_ms !== undefined ? ` · ${item.latency_ms} ms` : ""}</summary><p>Protocol: ${item.protocol || "—"} · Credential: ${item.cred_label || item.cred_id || "—"} · HTTP: ${item.http_status ?? "—"} · Lỗi: ${item.error_code || "—"}</p>${item.safe_message ? html`<p>${item.safe_message}</p>` : nothing}${item.safe_reply ? html`<p>Phản hồi: ${item.safe_reply}</p>` : nothing}</details></li>`)}</ol>` : nothing}
    </div>`;
  }

  private _chainCheckStatus(targetId: string, legId: string): "running" | "passed" | "failed" | "skipped" | null {
    const check = this.batchChecksByScope[this._batchKey("chain", targetId)];
    if (!check) return null;
    const items = check.items.filter((item) => item.leg_id === legId);
    if (items.length === 0) return null;
    const statuses = items.map((item) => String(item.status || "").toLowerCase());
    if (statuses.some((status) => ["failed", "error"].includes(status))) return "failed";
    if (statuses.some((status) => ["running", "queued", "pending", "starting"].includes(status))) return "running";
    if (statuses.every((status) => ["passed", "success", "ok"].includes(status))) return "passed";
    if (statuses.some((status) => ["skipped", "unsupported", "cancelled"].includes(status))) return "skipped";
    return check.status === "completed" ? "skipped" : "running";
  }

  private _chainCheckFailure(targetId: string, legId: string): string {
    const check = this.batchChecksByScope[this._batchKey("chain", targetId)];
    const failed = check?.items.find((item) => item.leg_id === legId && ["failed", "error"].includes(String(item.status || "").toLowerCase()));
    if (!failed) return "";
    return [failed.error_code, failed.http_status ? `HTTP ${failed.http_status}` : "", failed.safe_message]
      .filter(Boolean).join(" · ") || "Kiểm tra leg thất bại";
  }

  private _chainCheckLabel(targetId: string): string {
    const check = this.batchChecksByScope[this._batchKey("chain", targetId)];
    if (!check) return "";
    const done = Number(check.completed_count ?? check.items.filter((item) => ["passed", "failed", "skipped", "unsupported", "cancelled"].includes(item.status || "")).length);
    const total = Number(check.total ?? check.requestCount);
    const current = check.items.find((item) => ["running", "queued", "pending", "starting"].includes(String(item.status || "").toLowerCase()));
    const currentLeg = current?.leg_id ? this._effectiveLeg(current.leg_id) : undefined;
    if (["previewing", "starting"].includes(check.status)) return "Chuẩn bị kiểm tra dây…";
    if (["queued", "running", "cancelling"].includes(check.status)) {
      const label = currentLeg?.name || currentLeg?.model_id || (current?.leg_id ? `leg ${current.leg_id}` : "leg tiếp theo");
      return `Đang kiểm tra ${label} · ${done}/${total}`;
    }
    if (check.status === "completed") return `Đã kiểm tra ${done}/${total} leg · Đạt ${check.passed ?? 0} · Lỗi ${check.failed ?? 0}`;
    if (check.status === "cancelled") return `Đã dừng kiểm tra · ${done}/${total}`;
    return check.error || "Không hoàn tất kiểm tra dây";
  }

  private _renderChainCheckStatus(targetId: string) {
    const check = this.batchChecksByScope[this._batchKey("chain", targetId)];
    if (!check) return nothing;
    const tone = check.error || ["error", "cancelled"].includes(check.status) ? "error" : check.status === "completed" ? "success" : "running";
    const busy = ["previewing", "starting", "queued", "running", "cancelling"].includes(check.status);
    return html`<div class="nh-studio-chain-check-status nh-studio-chain-check-status--${tone}" role="status" aria-live="polite">
      <span class="nh-studio-chain-check-status__dot" aria-hidden="true"></span>
      <span>${this._chainCheckLabel(targetId)}</span>
      ${busy && check.jobId ? html`<progress aria-label="Tiến độ kiểm tra dây" max=${Math.max(1, Number(check.total ?? check.requestCount))} value=${Number(check.completed_count ?? 0)}></progress>` : nothing}
      ${busy && check.jobId ? html`<nh-button size="xs" variant="ghost" label="Dừng" ?disabled=${check.status === "cancelling"} @nh-click=${() => void this._cancelBatch("chain", targetId)}></nh-button>` : nothing}
    </div>`;
  }

  private _renderModelCheckResult(leg: StudioLeg) {
    const mc = this.modelCheck && this.modelCheck.legId === leg.id ? this.modelCheck : null;
    if (!mc) return "";
    const meta = [
      mc.latencyMs !== undefined ? `${Math.round(mc.latencyMs)} ms` : "",
      mc.protocol || "",
      mc.credLabel ? `key: ${mc.credLabel}` : "",
    ].filter(Boolean).join(" · ");
    const suffix = meta ? ` — ${meta}` : "";
    if (mc.phase === "running") {
      return html`<nh-note-box variant="info" heading="Đang kiểm tra model…" message="Đang gửi một lượt gọi thật tới model, vui lòng chờ."></nh-note-box>`;
    }
    if (mc.phase === "ok") {
      return html`<nh-note-box variant="info" heading="Model hoạt động" message=${`Phản hồi: "${mc.reply || ""}"${suffix}`}></nh-note-box>`;
    }
    return html`<nh-note-box variant="error" heading="Model không hoạt động" message=${`${mc.error || "Không rõ lỗi"}${suffix}`}></nh-note-box>`;
  }

  private async _reactivateCred(credId: string): Promise<void> {
    if (this.busy) return;
    this.busy = true;
    try {
      await apiPatch(`/api/keys/${encodeURIComponent(credId)}`, { status: "active" });
      pushToast({ variant: "success", title: "Đã kích hoạt lại API Key" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Kích hoạt lại Key thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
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

  private _pickTemplateFromInspector(tplId: string): void {
    const tpl = this._templates().find((t) => t.id === tplId);
    if (!tpl) return;
    this.selectedTplId = tpl.id;
    this.selectedChainNode = null;
    this.hookDraft = null;
    const legIds = getChainItems(tpl)
      .filter((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg")
      .map((it) => it.leg_id);
    if (!legIds.includes(this.selectedLegId)) this.selectedLegId = legIds[0] ?? "";
    this._openLane(tpl.id);
  }

  private _pickLegFromInspector(legId: string, tplId: string): void {
    if (!legId) return;
    this.selectedLegId = legId;
    this.selectedTplId = tplId;
    this.selectedChainNode = null;
    this.hookDraft = null;
    if (tplId) this._openLane(tplId);
  }

  private _renderInspectorQuickNav() {
    const tpls = this._templates();
    if (tpls.length === 0) return nothing;
    const selNode = this.selectedChainNode;
    const nodeTpl = selNode ? tpls.find((t) => t.id === selNode.tplId) : undefined;
    const tpl = nodeTpl
      ?? tpls.find((t) => t.id === this.selectedTplId)
      ?? tpls.find((t) => getChainItems(t).some((it) => it.type === "leg" && it.leg_id === this.selectedLegId))
      ?? tpls[0];
    const options = getChainItems(tpl)
      .filter((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg")
      .map((it) => this._effectiveLeg(it.leg_id))
      .filter((l): l is StudioLeg => Boolean(l))
      .map((l) => ({ id: l.id, label: `${l.name || l.id} · ${l.model_id}` }));
    const currentLeg = options.some((o) => o.id === this.selectedLegId) ? this.selectedLegId : "";
    return html`<div class="nh-inspector-quicknav" role="group" aria-label="Chọn nhanh dây và leg">
      ${tpls.length > 1
        ? html`<label class="nh-inspector-quicknav__field">
            <span>Dây</span>
            <select
              class="nh-inspector-select"
              data-quick-template
              aria-label="Chọn nhanh dây"
              .value=${tpl.id}
              @change=${(e: Event) => this._pickTemplateFromInspector((e.target as HTMLSelectElement).value)}
            >
              ${tpls.map((t) => html`<option value=${t.id} ?selected=${t.id === tpl.id}>${t.name}</option>`)}
            </select>
          </label>`
        : nothing}
      ${options.length > 0
        ? html`<label class="nh-inspector-quicknav__field">
            <span>Leg</span>
            <select
              class="nh-inspector-select"
              data-quick-leg
              aria-label="Chọn nhanh leg trong dây"
              .value=${currentLeg}
              @change=${(e: Event) => this._pickLegFromInspector((e.target as HTMLSelectElement).value, tpl.id)}
            >
              ${currentLeg ? nothing : html`<option value="" selected>Chọn leg…</option>`}
              ${repeat(options, (o) => o.id, (o) => html`<option value=${o.id} ?selected=${o.id === currentLeg}>${o.label}</option>`)}
            </select>
          </label>`
        : nothing}
    </div>`;
  }

  private _inspectorSummary(): { label: string; meta: string } {
    const tpls = this._templates();
    const selNode = this.selectedChainNode;
    const nodeTpl = selNode ? tpls.find((t) => t.id === selNode.tplId) : undefined;
    const nodeItem = selNode && nodeTpl ? getChainItems(nodeTpl)[selNode.index] : undefined;
    if (selNode && nodeTpl && nodeItem?.type === "hook") {
      const hookLabel = HOOK_ADD_ITEMS.find((h) => h.id === nodeItem.hook_type)?.label ?? "Hook";
      return { label: nodeItem.label || hookLabel, meta: `Hook · ${nodeTpl.name}` };
    }
    if (selNode && nodeTpl && nodeItem?.type === "template") {
      const sub = tpls.find((t) => t.id === nodeItem.template_id);
      return { label: sub?.name || nodeItem.template_id, meta: `Dây con · ${nodeTpl.name}` };
    }
    const leg = this._effectiveLeg(this.selectedLegId);
    if (leg) {
      const containsLeg = (t: DraftTemplate) => getChainItems(t).some((it) => it.type === "leg" && it.leg_id === leg.id);
      const owner = tpls.find((t) => t.id === this.selectedTplId && containsLeg(t)) ?? tpls.find(containsLeg);
      const provider = this.providersMap[leg.provider_id] || leg.provider_id;
      return {
        label: leg.name || leg.id,
        meta: `${provider} · ${leg.model_id}${owner ? ` · ${owner.name}` : ""}`,
      };
    }
    const tpl = tpls.find((t) => t.id === this.selectedTplId) ?? tpls[0];
    return { label: "Chưa chọn leg", meta: tpl ? `Dây ${tpl.name}` : "Chọn một leg để cấu hình" };
  }

  private _renderInspector() {
    const tpls = this._templates();
    const selNode = this.selectedChainNode;
    const nodeTpl = selNode ? tpls.find((t) => t.id === selNode.tplId) : undefined;
    const nodeItem = selNode && nodeTpl ? getChainItems(nodeTpl)[selNode.index] : undefined;

    const leg = this._effectiveLeg(this.selectedLegId);
    const tpl = nodeTpl
      ?? tpls.find((t) => t.id === this.selectedTplId)
      ?? tpls.find((t) => getChainItems(t).some((it) => it.type === "leg" && it.leg_id === this.selectedLegId));
    const tplHeader = tpl
      ? html`<div class="nh-inspector-bounds nh-inspector-tplbar" data-tpl-header=${tpl.id}>
          <span class="nh-inspector-tplbar__label">Dây</span>
          ${tpls.length > 1
            ? html`<select
                class="nh-inspector-select"
                aria-label="Chọn dây định tuyến"
                .value=${tpl.id}
                @change=${(e: Event) => this._pickTemplateFromInspector((e.target as HTMLSelectElement).value)}
              >
                ${tpls.map((t) => html`<option value=${t.id} ?selected=${t.id === tpl.id}>${t.name}</option>`)}
              </select>`
            : html`<strong>${tpl.name}</strong>`}
        </div>`
      : nothing;

    if (selNode && nodeTpl && nodeItem?.type === "hook") {
      const draft = this.hookDraft ?? hookToFormDraft(nodeItem);
      return html`<div class="nh-stack">
        ${tplHeader}
        ${renderHookInspector({
          tpl: nodeTpl,
          index: selNode.index,
          hookDraft: draft,
          busy: this.busy,
          onChange: (patch) => { this.hookDraft = { ...(this.hookDraft ?? draft), ...patch }; },
          onSave: () => void this._saveHook(nodeTpl.id, selNode.index),
          onRemove: () => void this._removeChainItem(nodeTpl.id, selNode.index),
        })}
      </div>`;
    }

    if (selNode && nodeTpl && nodeItem?.type === "template") {
      return html`<div class="nh-stack">
        ${tplHeader}
        ${renderSubchainInspector({
          tpl: nodeTpl,
          item: nodeItem,
          index: selNode.index,
          templates: tpls,
          busy: this.busy,
          onOpenSubtemplate: (subId) => {
            this.selectedTplId = subId;
            this.selectedChainNode = null;
            this.hookDraft = null;
            const sub = tpls.find((x) => x.id === subId);
            const firstLeg = sub ? getChainItems(sub).find((x) => x.type === "leg") : undefined;
            if (firstLeg && firstLeg.type === "leg") this.selectedLegId = firstLeg.leg_id;
          },
          onRemove: () => void this._removeChainItem(nodeTpl.id, selNode.index),
        })}
      </div>`;
    }

    if (!leg) {
      return html`<div class="nh-stack">
        ${tplHeader}
        <nh-empty-state heading="Chọn 1 Leg" description="Chọn leg trong danh sách nhanh hoặc bấm vào thẻ leg trên canvas để chỉnh cổng và kịch bản lỗi."></nh-empty-state>
      </div>`;
    }
    const cardSt = this._legCardStatus(leg);
    const maxCtx = Number(leg.max_context || 200000);
    const allowCtx = Number(leg.allow_context_up_to ?? maxCtx);
    const maxOut = Number(leg.max_output || 8192);
    const allowOut = Number(leg.allow_output_up_to ?? maxOut);
    const pTurn = this.providersTurnMap[leg.provider_id];
    const hasLegTurn = leg.allow_requests_per_turn != null || (leg.max_requests_per_turn ?? 0) > 0;
    const effScope: TurnLimitScope = hasLegTurn
      ? (leg.turn_limit_scope === "session" ? "session" : "turn")
      : (pTurn?.scope === "session" ? "session" : "turn");
    const scopeLabel = effScope === "session" ? "Theo phiên" : "Theo lượt prompt";
    const legTurnTxt = leg.allow_requests_per_turn != null
      ? `≤ ${leg.allow_requests_per_turn}/${leg.max_requests_per_turn ?? leg.allow_requests_per_turn} ${effScope === "session" ? "phiên" : "lượt"} · ${scopeLabel}`
      : (pTurn?.allow != null
          ? `theo Provider (≤ ${pTurn.allow}/${pTurn.max ?? pTurn.allow} ${effScope === "session" ? "phiên" : "lượt"} · ${scopeLabel})`
          : "Không giới hạn");
    const clientGaps: string[] = [];
    if (tpl) {
      for (const rt of ["VISION", "IMAGE", "VIDEO"] as const) {
        const capOk = leg.catalog_capabilities?.[rt]?.supported !== false
          && leg.capabilities?.[rt]?.supported !== false
          && leg.capabilities?.[rt]?.mode === "allow";
        if (!capOk) continue;
        const missing = this.clients.filter((c) => !c.is_internal && c.enabled !== false
          && c.assignments?.TEXT_TOOL === tpl.id && !c.assignments?.[rt]
          && !c.unused_capabilities?.includes(rt));
        if (missing.length > 0) clientGaps.push(`${rt} chưa nối cho ${missing.map((m) => m.name).join(", ")}`);
      }
    }
    const tplLegItem = tpl
      ? getChainItems(tpl).find((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg" && it.leg_id === leg.id)
      : undefined;
    const chainLegEnabled = tplLegItem ? tplLegItem.enabled !== false : true;
    const effLegEnabled = leg.enabled && chainLegEnabled;
    const hasProviderModels = Object.prototype.hasOwnProperty.call(this.providerModelsById, leg.provider_id);
    const providerModels = this._modelsForProvider(leg);
    const currentModelId = this._effectiveLeg(leg.id)?.model_id || leg.model_id;
    const recentModels = this._recentModels(leg.provider_id).filter((id) => providerModels.includes(id) && id !== currentModelId).slice(0, 3);
    const filteredModels = providerModels.filter((id) => id.toLocaleLowerCase().includes(this.modelSearch.trim().toLocaleLowerCase()));
    const modelLoading = this.providerModelLoading[leg.provider_id] ?? false;
    const modelError = this.providerModelErrors[leg.provider_id] ?? "";
    const inspStatusLabel = !leg.enabled ? "Tắt toàn hệ thống" : !chainLegEnabled ? "Tắt trên dây này" : "Đang bật";
    return html`<div class="nh-stack">
      ${tplHeader}
      <div class="nh-between" style="align-items:flex-start;">
        <div>
          <div class="nh-row-wrap" style="gap:0.375rem;">
            <strong>${leg.name || leg.id}</strong>
            <nh-badge size="xs" variant="neutral" label=${leg.id}></nh-badge>
          </div>
          <div class="nh-studio-model-picker" role="group" aria-label="Model của leg">
            <span class="nh-kpi-sub">${this.providersMap[leg.provider_id] || leg.provider_id} · <strong>${currentModelId}</strong></span>
            <div class="nh-studio-model-recents" role="group" aria-label="Model gần đây">
              ${recentModels.map((modelId) => html`<button type="button" class="nh-studio-model-chip" @click=${() => void this._chooseLegModel(leg, modelId)}>${modelId}</button>`)}
              <button type="button" class="nh-studio-model-toggle" aria-expanded=${String(this.modelListOpen)} aria-controls=${this._modelSearchId(leg.id)} @click=${() => this._toggleProviderModelList(leg)}>${this.modelListOpen ? "Đóng danh sách" : (hasProviderModels ? `Xem model từ provider (${providerModels.length})` : "Tải model từ provider")}</button>
            </div>
            ${this.modelListOpen ? html`<div class="nh-studio-model-list">
              <label for=${this._modelSearchId(leg.id)}>Tìm model provider trả về</label>
              <input id=${this._modelSearchId(leg.id)} type="search" .value=${this.modelSearch} @input=${(e: Event) => { this.modelSearch = (e.currentTarget as HTMLInputElement).value; }} @keydown=${(e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); this.modelListOpen = false; this.modelSearch = ""; } }}>
              <ul aria-label="Model provider trả về">
                ${filteredModels.map((modelId) => html`<li><button type="button" aria-current=${modelId === currentModelId ? "true" : "false"} @click=${() => void this._chooseLegModel(leg, modelId)}><span>${modelId}</span>${modelId === currentModelId ? html`<small>Đang dùng</small>` : nothing}</button></li>`)}
                ${modelLoading ? html`<li class="nh-studio-model-empty" role="status">Đang tải danh sách model từ provider…</li>` : nothing}
                ${!modelLoading && modelError ? html`<li class="nh-studio-model-empty" role="status">Không tải được model: ${modelError}</li>` : nothing}
                ${!modelLoading && !modelError && filteredModels.length === 0 ? html`<li class="nh-studio-model-empty" role="status">${this.modelSearch.trim() ? "Không tìm thấy model phù hợp." : "Provider chưa trả về model nào."}</li>` : nothing}
              </ul>
              <p role="status">${modelLoading ? "Đang truy vấn API provider…" : modelError ? "Kiểm tra kết nối và cấu hình provider." : `${providerModels.length} model từ provider · chỉ áp dụng sau khi bấm Áp dụng`}</p>
            </div>` : nothing}
          </div>
        </div>
        <nh-badge size="sm" variant=${effLegEnabled ? "success" : "neutral"} dot label=${inspStatusLabel}></nh-badge>
      </div>
      ${cardSt.status === "gate-blocked"
        ? html`<nh-note-box variant="warning" heading="Leg đang bị cổng chặn" message=${`${cardSt.gateReason}. Kiểm tra lại ở tab Providers.`}></nh-note-box>`
        : nothing}
      ${(() => {
        const nowSec = Date.now() / 1000;
        const blockedCreds = (leg.credentials ?? []).filter((c) => {
          if (!c.id) return false;
          const st = (c.status || "active").toLowerCase();
          if (st === "active") return false;
          if (st === "cooldown" && typeof c.cooldown_until === "number" && c.cooldown_until > 0 && c.cooldown_until <= nowSec) {
            return false;
          }
          return true;
        });
        if (blockedCreds.length === 0) return nothing;
        return html`<details class="nh-inspector-key-details" data-inspector-blocked-keys=${leg.id}>
          <summary>Key cần chú ý <nh-badge size="xs" variant="warning" label=${String(blockedCreds.length)}></nh-badge></summary>
          <div class="nh-stack nh-inspector-key-list">
            ${blockedCreds.map((c) => {
              const st = (c.status || "dead").toLowerCase();
              const stLabel = st === "dead" ? "Dead" : st === "cooldown" ? "Cooldown" : st === "disabled" ? "Đã tắt" : st === "reauth_required" ? "Cần đăng nhập lại" : (c.status || st);
              const errTxt = (c.last_error || "").trim();
              const shortErr = errTxt.length > 110 ? `${errTxt.slice(0, 110)}…` : errTxt;
              return html`<div class="nh-stack" style="gap:0.25rem;padding:0.375rem 0.5rem;border:1px solid var(--border);border-radius:var(--radius-control);background:var(--surface);">
                <div class="nh-between">
                  <div class="nh-row-wrap" style="gap:0.375rem;">
                    <span style="font-size:0.75rem;font-weight:600;">${c.label || c.masked_value || c.id}</span>
                    <nh-badge size="xs" variant=${st === "dead" ? "error" : st === "disabled" ? "neutral" : "warning"} dot label=${stLabel}></nh-badge>
                  </div>
                  <nh-button size="sm" variant="primary" label="Kích hoạt lại" ?disabled=${this.busy} @nh-click=${() => void this._reactivateCred(c.id!)}></nh-button>
                </div>
                ${shortErr ? html`<span class="nh-key-item__error">${shortErr}</span>` : nothing}
              </div>`;
            })}
          </div>
        </details>`;
      })()}
      <div class="nh-inspector-scopes" aria-label="Phạm vi bật leg">
      ${tpl && tplLegItem
        ? html`<nh-form-field
            kind="switch"
            label="Trên dây này"
            .checked=${effLegEnabled}
            ?disabled=${!leg.enabled}
            @nh-change=${(e: CustomEvent) => void this._setChainLegEnabled(tpl.id, leg.id, Boolean(e.detail.checked))}
          ></nh-form-field>`
        : nothing}
      <nh-form-field kind="switch" label="Toàn hệ thống" .checked=${leg.enabled} @nh-change=${(e: CustomEvent) => void this._setLegAttr(leg.id, "enabled", e.detail.checked)}></nh-form-field>
      </div>
      <div class="nh-inspector-tabs" role="tablist" aria-label="Nhóm thông tin Inspector">
        ${([
          ["gates", "Cổng"],
          ["limits", "Giới hạn"],
          ["diagnostics", "Chẩn đoán"],
        ] as Array<[InspectorTab, string]>).map(([tab, label]) => html`
          <button
            type="button"
            id=${`nh-inspector-tab-${tab}`}
            role="tab"
            aria-selected=${this.inspectorTab === tab ? "true" : "false"}
            tabindex=${this.inspectorTab === tab ? "0" : "-1"}
            @click=${() => this._selectInspectorTab(tab)}
            @keydown=${(e: KeyboardEvent) => {
              if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
              e.preventDefault();
              const tabs: InspectorTab[] = ["gates", "limits", "diagnostics"];
              const next = tabs[(tabs.indexOf(tab) + (e.key === "ArrowRight" ? 1 : 2)) % tabs.length];
              this._selectInspectorTab(next);
              this.updateComplete.then(() => this.querySelector<HTMLElement>(`#nh-inspector-tab-${next}`)?.focus());
            }}
          >${label}</button>
        `)}
      </div>
      <section id="nh-inspector-panel-gates" role="tabpanel" aria-labelledby="nh-inspector-tab-gates" ?hidden=${this.inspectorTab !== "gates"}>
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
        ${clientGaps.length > 0
          ? html`<nh-note-box variant="info" heading="Mở ở Leg nhưng chưa nối ở Clients" message=${`${clientGaps.join(" · ")} — request loại này sẽ bị trả 422 tới khi nối ở tab Clients.`}></nh-note-box>`
          : nothing}
      </section>
      <section id="nh-inspector-panel-limits" role="tabpanel" aria-labelledby="nh-inspector-tab-limits" ?hidden=${this.inspectorTab !== "limits"}>
        <div class="nh-inspector-bounds nh-inspector-limits">
          <div class="nh-inspector-limit-grid">
            <div><span>Context</span><strong>≤ ${formatTokens(allowCtx)}</strong><small>/${formatTokens(maxCtx)}</small></div>
            <div><span>Output</span><strong>≤ ${formatTokens(allowOut)}</strong><small>/${formatTokens(maxOut)}</small></div>
            <div><span>Lượt gọi</span><strong>${legTurnTxt}</strong></div>
          </div>
          <span class="sr-only">Context ≤ ${formatTokens(allowCtx)}/${formatTokens(maxCtx)} · Output ≤ ${formatTokens(allowOut)}/${formatTokens(maxOut)}</span>
          <button type="button" class="nh-link-btn" @click=${() => navigateTo({ tab: "providers" })}>Sửa ở Providers →</button>
        </div>
      </section>
      <section id="nh-inspector-panel-diagnostics" role="tabpanel" aria-labelledby="nh-inspector-tab-diagnostics" ?hidden=${this.inspectorTab !== "diagnostics"}>
        <div class="nh-row-wrap nh-inspector-actions">
          <nh-button size="sm" variant="primary" label=${this.modelCheck?.legId === leg.id && this.modelCheck.phase === "running" ? "Đang kiểm tra…" : "Kiểm tra model"} .icon=${icons.play(13)} ?loading=${this.modelCheck?.legId === leg.id && this.modelCheck.phase === "running"} ?disabled=${this.modelCheck?.legId === leg.id && this.modelCheck.phase === "running"} @nh-click=${() => void this._checkModel(leg)}></nh-button>
          <nh-button size="sm" variant="secondary" label=${["previewing", "starting", "queued", "running", "cancelling"].includes(this.batchChecksByScope[this._batchKey("leg_models", leg.id)]?.status || "") ? "Mở tiến độ kiểm tra…" : "Kiểm tra tất cả model…"} @nh-click=${() => { this.batchSetupLegId = leg.id; if (!["previewing", "starting", "queued", "running", "cancelling"].includes(this.batchChecksByScope[this._batchKey("leg_models", leg.id)]?.status || "")) { this.checkCredentialId = (leg.credentials || []).find((cred) => cred.id && cred.status === "active")?.id || ""; this.batchCheck = null; } }}></nh-button>
          <nh-button size="sm" variant="secondary" label="Kịch bản lỗi 7 lớp…" .icon=${icons.sliders(13)} @nh-click=${() => { this.scriptDlgOpen = true; }}></nh-button>
          <nh-button size="sm" variant="ghost" class="nh-inspector-actions__logs" label="Xem Logs leg này →" @nh-click=${() => navigateTo({ tab: "logs", legId: leg.id, logFilter: { leg_id: leg.id } })}></nh-button>
        </div>
        <div data-model-check=${leg.id} role="status" aria-live="polite" class="nh-stack nh-inspector-model-result">
          ${this._renderModelCheckResult(leg)}
        </div>
        ${this._renderBatchCheck("leg_models", leg.id, leg)}
        <p class="nh-kpi-sub nh-inspector-diagnostic-hint">Kiểm tra model gửi một lượt gọi thật tới model của leg (có thể tốn token).</p>
      </section>
    </div>`;
    return false;
  }

  private _isLegTurnLimitEligible(leg: StudioLeg | undefined): boolean {
    return Boolean(
      leg && (
        (leg.max_requests_per_turn ?? 0) > 0 ||
        (this.providersTurnMap[leg.provider_id]?.max ?? 0) > 0 ||
        leg.credentials?.some((c) => (c.max_requests_per_turn ?? 0) > 0)
      ),
    );
  }

  render() {
    const tpls = this._templates();
    const selLeg = this._effectiveLeg(this.selectedLegId);
    const inspectorSummary = this._inspectorSummary();
    const turnLimitEligible = this._isLegTurnLimitEligible(selLeg);
    const otherLegs = this.legs
      .filter((l) => l.id !== selLeg?.id)
      .map((l) => {
        const eff = this._effectiveLeg(l.id) ?? l;
        return {
          legId: eff.id,
          label: `${this.providersMap[eff.provider_id] || eff.provider_id} · ${eff.name || eff.model_id}`,
          providerId: eff.provider_id,
          preset: eff.error_script_preset || "standard",
          script: eff.error_script || {},
          turnLimitEligible: this._isLegTurnLimitEligible(eff),
        };
      });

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
              <nh-button size="sm" variant="secondary-danger" label="Hủy thay đổi" @nh-click=${() => void this._discardDraft()}></nh-button>
              <nh-button size="sm" variant="primary" label="Áp dụng" ?loading=${this.busy} @nh-click=${() => void this._commit()}></nh-button>
            `}
          ></nh-process-bar>`
        : nothing}

      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${this._renderSearch()}
      <p class="sr-only" role="status">${this.orderMessage}</p>
      <div class="nh-grid-main-side nh-studio-layout">
        <div class="nh-stack nh-studio-lanes" @pointerdown=${(e: PointerEvent) => {
          if (this.reordering) return;
          this._dragCleanup?.();
          this._dragCleanup = handleLanePointerDown(e, e.currentTarget as HTMLElement, (from, to) => {
            const tpl = this._displayTemplates()[from];
            if (tpl) void this._moveLane(tpl.id, to);
          });
        }}>
          ${this.loading && tpls.length === 0
            ? html`<nh-loading variant="skeleton" preset="table-row" rows="3"></nh-loading>`
            : repeat(this._displayTemplates(), (tpl) => tpl.id, (tpl, laneIndex) => {
            const chainItems = getChainItems(tpl);
            const directLegItems = chainItems.filter((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg");
            const directLegIds = new Set(directLegItems.map((it) => it.leg_id));
            const disabledLegCount = directLegItems.filter((it) => {
              const leg = this._effectiveLeg(it.leg_id);
              return it.enabled === false || leg?.enabled === false
                || (leg && (this.providersStatusMap[leg.provider_id] ?? "active").toLowerCase() !== "active");
            }).length;
            const availLegs = this.legs.filter((l) => !directLegIds.has(l.id));
            const availSubchains = tpls.filter((t2) => !wouldSubchainCreateCycle(tpls, tpl.id, t2.id));
            const hookCount = chainItems.filter((it) => it.type === "hook").length;
            const subCount = chainItems.filter((it) => it.type === "template").length;
            const metaParts = [disabledLegCount > 0 ? `${directLegIds.size} leg (${disabledLegCount} tắt)` : `${directLegIds.size} leg`];
            if (hookCount > 0) metaParts.push(`${hookCount} hook`);
            if (subCount > 0) metaParts.push(`${subCount} dây con`);

            const displayed = this._displayTemplates();
            const sameGroup = (index: number) => displayed[index]
              && this.favoriteTplIds.includes(displayed[index].id) === this.favoriteTplIds.includes(tpl.id);
            return html`<div class="nh-studio-lane" data-tpl-id=${tpl.id}>
              <div class="nh-studio-lane__tools">
                <button type="button" class="nh-studio-lane__handle" aria-label=${`Kéo sắp xếp dây ${tpl.name}`} ?disabled=${this.reordering}>${icons.gripVertical(14)}</button>
                <button type="button" data-favorite=${tpl.id} aria-label=${`Yêu thích: ${tpl.name}`}
                  aria-pressed=${this.favoriteTplIds.includes(tpl.id) ? "true" : "false"}
                  @click=${() => void this._toggleFavorite(tpl.id)}>★</button>
                <button type="button" data-lane-prev=${tpl.id} aria-label=${`Đưa dây ${tpl.name} lên`}
                  ?disabled=${!sameGroup(laneIndex - 1) || this.reordering} @click=${() => void this._moveLane(tpl.id, laneIndex - 1)}>↑</button>
                <button type="button" data-lane-next=${tpl.id} aria-label=${`Đưa dây ${tpl.name} xuống`}
                  ?disabled=${!sameGroup(laneIndex + 1) || this.reordering} @click=${() => void this._moveLane(tpl.id, laneIndex + 1)}>↓</button>
              </div>
              <nh-collapsible
              variant="lane"
              .open=${this.openTplId === tpl.id}
              @nh-toggle=${(e: CustomEvent<{ open: boolean }>) => { this._openLane(e.detail.open ? tpl.id : ""); }}
              heading=${tpl.name}
              summary-meta=${metaParts.join(" · ")}
              .actions=${html`
                ${this._renderChainCheckStatus(tpl.id)}
                <nh-button size="sm" variant="secondary" label="Kiểm tra dây" ?disabled=${Boolean(this.batchChecksByScope[this._batchKey("chain", tpl.id)] && ["previewing", "starting", "queued", "running", "cancelling"].includes(this.batchChecksByScope[this._batchKey("chain", tpl.id)]!.status))} @nh-click=${() => void this._runChainCheck(tpl.id)}></nh-button>
                <nh-popover mode="dropdown" trigger-label="+ Thêm leg" trigger-size="sm" searchable .items=${availLegs.map((l) => ({ id: l.id, label: l.name ? `${l.name} (${l.id})` : l.id, description: `${this.providersMap[l.provider_id] || ""} · ${l.model_id}` }))} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addLeg(tpl.id, e.detail.id)}></nh-popover>
                <nh-popover mode="dropdown" trigger-label="+ Hook" trigger-size="sm" .items=${HOOK_ADD_ITEMS} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addHook(tpl.id, e.detail.id)}></nh-popover>
                <nh-popover mode="dropdown" trigger-label="+ Dây con" trigger-size="sm" searchable ?disabled=${availSubchains.length === 0} .items=${availSubchains.map((t2) => ({ id: t2.id, label: t2.name, description: `${expandTemplateLegIds(t2.id, tpls).length} leg` }))} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addSubchain(tpl.id, e.detail.id)}></nh-popover>
                <nh-button size="sm" variant="ghost" label="Nhân bản" @nh-click=${() => { this.cloneSourceId = tpl.id; this.createName = `${tpl.name} (bản sao)`; this._showDlg("studio-create-tpl-dlg"); }}></nh-button>
                <nh-button size="sm" variant="ghost" label="Đổi tên" @nh-click=${() => { this.renameTplId = tpl.id; this.renameName = tpl.name; this._showDlg("studio-rename-tpl-dlg"); }}></nh-button>
                <nh-button size="sm" variant="ghost" label="Xóa" ?disabled=${tpls.length <= 1} @nh-click=${() => { this.deleteTplId = tpl.id; this.deleteTplName = tpl.name; this._showDlg("studio-del-tpl-dlg"); }}></nh-button>
              `}
                .body=${html`<div
                  class="nh-studio-chain"
                role="list" aria-label=${`Thứ tự fallback dây ${tpl.name}`}
                @click=${() => { this.selectedTplId = tpl.id; }}
                @dragstart=${(e: DragEvent) => e.preventDefault()}
                 @pointerdown=${(e: PointerEvent) => {
                   this._dragCleanup?.();
                   this._dragCleanup = handleChainItemPointerDown(e, e.currentTarget as HTMLElement, (fromIdx, toIdx) => void this._moveChainItem(tpl.id, fromIdx, toIdx));
                   e.stopPropagation();
                 }}
              >
                ${chainItems.length === 0
                  ? html`<nh-empty-state heading="Dây rỗng" description="Thêm ít nhất 1 leg, hook hoặc dây con để phục vụ route."></nh-empty-state>`
                  : repeat(chainItems, (item) => item.type === "leg" ? `leg:${item.leg_id}` : item.type === "hook" ? item.id : `template:${item.template_id}`, (item, idx) => {
                      const arrow = html`<span class="nh-studio-step" aria-hidden="true">#${idx + 1}</span>`;
                      const isNodeSelected = this.selectedChainNode?.tplId === tpl.id && this.selectedChainNode.index === idx;
                      if (item.type === "hook") {
                        return html`<div class="nh-studio-chain-item" role="listitem">
                          ${arrow}
                          ${renderHookChainNode({
                            item,
                            idx,
                            total: chainItems.length,
                            selected: isNodeSelected,
                            onSelect: () => {
                              this.selectedTplId = tpl.id;
                              this.selectedChainNode = { tplId: tpl.id, index: idx };
                              this.hookDraft = hookToFormDraft(item);
                            },
                            onMove: (delta) => void this._moveChainItem(tpl.id, idx, idx + delta),
                            onRemove: () => void this._removeChainItem(tpl.id, idx),
                          })}
                        </div>`;
                      }
                      if (item.type === "template") {
                        return html`<div class="nh-studio-chain-item" role="listitem">
                          ${arrow}
                          ${renderSubchainNode({
                            item,
                            templates: tpls,
                            idx,
                            total: chainItems.length,
                            selected: isNodeSelected,
                            onSelect: () => {
                              this.selectedTplId = tpl.id;
                              this.selectedChainNode = { tplId: tpl.id, index: idx };
                              this.hookDraft = null;
                            },
                            onMove: (delta) => void this._moveChainItem(tpl.id, idx, idx + delta),
                            onRemove: () => void this._removeChainItem(tpl.id, idx),
                          })}
                        </div>`;
                      }
                      const leg = this._effectiveLeg(item.leg_id);
                      if (!leg) return nothing;
                      const itemEnabled = item.enabled !== false;
                      const caps: NhLegCapChip[] = CAP_KEYS.map((k) => ({
                        key: k,
                        allowed: leg.catalog_capabilities?.[k]?.supported !== false
                          && leg.capabilities?.[k]?.supported !== false
                          && leg.capabilities?.[k]?.mode !== "block",
                      }));
                      const cardSt = this._legCardStatus(leg);
                      const isCardSelected = !this.selectedChainNode
                        && this.selectedLegId === leg.id
                        && (!this.selectedTplId || this.selectedTplId === tpl.id
                          || !tpls.some((t2) => t2.id === this.selectedTplId && getChainItems(t2).some((x) => x.type === "leg" && x.leg_id === leg.id)));
                        const checkStatus = this._chainCheckStatus(tpl.id, leg.id);
                        const checkFailure = checkStatus === "failed" ? this._chainCheckFailure(tpl.id, leg.id) : "";
                        const effectiveCardStatus = cardSt.status;
                        const effectiveGateReason = cardSt.gateReason;
                        const checkLabel = checkStatus === "running" ? "đang chạy" : checkStatus === "passed" ? "đạt" : checkStatus === "failed" ? "lỗi" : "bỏ qua";
                        const checkTitle = checkStatus === "failed" ? checkFailure : checkStatus === "skipped" ? "Leg không được kiểm tra" : checkStatus ? `Kiểm tra model: ${checkLabel}` : "";
                        return html`<div class="nh-studio-chain-item" role="listitem">
                          ${arrow}
                          <nh-leg-card
                            leg-id=${leg.id}
                            name=${leg.name}
                            provider-name=${this.providersMap[leg.provider_id] || leg.provider_id}
                            model-id=${leg.model_id}
                            stats-text=${leg.model_id}
                            key-count=${leg.credentials?.length ?? 0}
                            .capabilities=${caps}
                            status=${effectiveCardStatus}
                            data-check-status=${checkStatus || nothing}
                            title=${checkTitle || nothing}
                            gate-reason=${effectiveGateReason}
                            ?chain-disabled=${leg.enabled && !itemEnabled}
                            ?toggle-disabled=${!leg.enabled}
                            toggle-title=${!leg.enabled ? "Leg đang tắt toàn hệ thống — bật lại trong Inspector" : (itemEnabled ? "Tạm tắt leg trên dây này" : "Bật lại leg trên dây này")}
                            paused-reason=${!leg.enabled ? "đã tắt toàn hệ thống — bật ở Inspector" : (!itemEnabled ? "đã tắt trên dây này — bị bỏ qua" : "")}
                            ?selected=${isCardSelected}
                            ?draft-new=${(tpl.new_leg_ids || []).includes(leg.id)}
                            draggable
                            ?can-move-prev=${idx > 0}
                            ?can-move-next=${idx < chainItems.length - 1}
                            @nh-leg-select=${() => { this.selectedLegId = leg.id; this.selectedTplId = tpl.id; this.selectedChainNode = null; this.hookDraft = null; }}
                            @nh-leg-move=${(e: CustomEvent<{ direction: "prev" | "next" }>) => void this._moveChainItem(tpl.id, idx, idx + (e.detail.direction === "prev" ? -1 : 1))}
                            @nh-leg-toggle=${(e: CustomEvent<{ enabled?: boolean }>) => void this._setChainLegEnabled(tpl.id, leg.id, e.detail?.enabled)}
                            @nh-leg-remove=${() => void this._removeLeg(tpl.id, leg.id)}
                          ></nh-leg-card>
                          ${checkStatus ? html`<span class="sr-only" role="status" aria-live="polite">Kiểm tra model ${leg.name || leg.id}: ${checkLabel}</span>` : nothing}
                        </div>`;
                    })}
              </div>`}
            ></nh-collapsible></div>`;
          })}
          ${!this.loading || tpls.length > 0
            ? html`<div class="nh-studio-new-lane">
                <nh-button variant="primary" size="sm" label="Template mới" .icon=${icons.plus(14)} @nh-click=${() => {
                  this.cloneSourceId = "";
                  this.createName = "";
                  this._showDlg("studio-create-tpl-dlg");
                }}></nh-button>
              </div>`
            : nothing}
        </div>

         <aside
           id="nh-studio-inspector-panel"
           class="nh-card nh-studio-inspector ${this.inspectorOpen ? "is-open" : ""}"
           aria-label="Inspector thuộc tính Leg"
           role=${this.narrow && this.inspectorOpen ? "dialog" : nothing}
           aria-modal=${this.narrow && this.inspectorOpen ? "true" : nothing}
           @keydown=${this._onInspectorKeydown}
         >
           <div class="nh-studio-inspector__header">
             <span class="nh-studio-inspector__handle" aria-hidden="true"></span>
             <h2 class="nh-card__title">Inspector</h2>
             <button type="button" class="nh-studio-sheet-close" aria-label="Đóng Inspector" @click=${() => this._closeInspector()}>${icons.x(16)}</button>
           </div>
           <div class="nh-studio-inspector__body">
             ${this._renderInspectorQuickNav()}
             ${this._renderInspector()}
           </div>
         </aside>
       </div>

       <button
         type="button"
         class="nh-studio-inspector-dock"
         aria-haspopup="dialog"
         aria-expanded=${this.inspectorOpen ? "true" : "false"}
         aria-controls="nh-studio-inspector-panel"
         @click=${() => this._openInspector()}
       >
         <span class="nh-studio-inspector-dock__copy">
           <span class="nh-studio-inspector-dock__eyebrow">Inspector</span>
           <strong>${inspectorSummary.label}</strong>
           <small>${inspectorSummary.meta}</small>
         </span>
         <span class="nh-studio-inspector-dock__cta">Mở ${icons.chevronDown(15)}</span>
       </button>
       <div class="nh-studio-sheet-backdrop ${this.inspectorOpen ? "is-open" : ""}" aria-hidden="true" @click=${() => this._closeInspector()}></div>

       <nh-error-script-dialog
        ?open=${this.scriptDlgOpen}
        leg-id=${selLeg?.id || ""}
        provider-id=${selLeg?.provider_id || ""}
        provider-label=${selLeg ? (this.providersMap[selLeg.provider_id] || "") : ""}
        model-id=${selLeg?.model_id || ""}
        key-count=${selLeg?.credentials?.length ?? 0}
        ?turn-limit-eligible=${turnLimitEligible}
        .presetLibrary=${errorScriptLibrary}
        .preset=${selLeg?.error_script_preset || "standard"}
        .script=${selLeg?.error_script || {}}
        .otherLegs=${otherLegs}
        @nh-close=${() => { this.scriptDlgOpen = false; }}
        @nh-save-script=${(e: CustomEvent<{ legId: string; preset: ErrorPresetKey; script: NhErrorScriptMap; targetLegIds?: string[] }>) => {
          this.scriptDlgOpen = false;
          const targets = [e.detail.legId, ...(e.detail.targetLegIds ?? []).filter((id) => id && id !== e.detail.legId)];
          void (async () => {
            for (const tid of targets) {
              await applyDraftOpWithState(
                "set_error_script",
                { leg_id: tid, preset: e.detail.preset, rules: e.detail.script },
                (prev, res) => {
                  const cur = (prev.leg_overrides[tid] ??= { base_entity_revision: 1, fields: {} });
                  cur.fields.error_script_preset = (res.error_script_preset as ErrorPresetKey | undefined) ?? e.detail.preset;
                  cur.fields.error_script = (res.error_script as NhErrorScriptMap | undefined) ?? e.detail.script;
                  return prev;
                },
                this.version,
              );
            }
            if (targets.length > 1) {
              pushToast({ variant: "success", title: `Đã lưu kịch bản lỗi cho ${targets.length} Leg vào bản nháp` });
            }
          })().catch((err) => {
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
        simTurnLimitScope: this.simTurnLimitScope,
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
        onSimTurnLimitScope: (v) => { this.simTurnLimitScope = v; },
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
        const tplObj = res.template as { id?: string; items?: ChainItem[] } | undefined;
        const id = String(tplObj?.id ?? res.template_id ?? `tpl-${Date.now()}`);
        const src = this.cloneSourceId ? prev.templates.find((t) => t.id === this.cloneSourceId) : undefined;
        const clonedItems = Array.isArray(tplObj?.items)
          ? structuredClone(tplObj.items)
          : (src ? structuredClone(getChainItems(src)) : []);
        const legIds = extractLegIds(clonedItems);
        prev.templates = [
          { id, name: this.createName.trim(), sort_order: 0, leg_ids: legIds, items: clonedItems },
          ...prev.templates,
        ].map((x, i) => ({ ...x, sort_order: i }));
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
      if (this.selectedChainNode?.tplId === this.deleteTplId) {
        this.selectedChainNode = null;
        this.hookDraft = null;
      }
      if (this.selectedTplId === this.deleteTplId) {
        this.selectedTplId = "";
      }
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
      body.turn_limit_scope = this.simTurnLimitScope;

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
