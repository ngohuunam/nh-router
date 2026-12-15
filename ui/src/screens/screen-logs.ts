import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/dialog";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/loading";
import "../components/common/segmented";
import "../components/common/select";
import "../components/common/table";
import "../components/logs/filter-bar";
import {
  createEmptyLogsFilter,
  filterToQueryRecord,
  queryRecordToFilter,
  type LogFacetsData,
  type LogsCatalogOptions,
  type LogsFilterState,
  type NhLogsFilterBar,
} from "../components/logs/filter-bar";
import "../components/logs/pagination";
import "../components/logs/path-cell";
import "../components/logs/tag-chip";
import "../components/logs/turn-row";
import type { NhTurnChildRequest } from "../components/logs/turn-row";
import { writeClipboardText } from "../components/providers/masked-secret/nh-masked-secret.helpers";
import {
  calcCachePct,
  chainLabelForType,
  chainVariantForType,
  formatBridgeBadge,
  formatCompactDateTime,
  formatCompactShortDateTime,
  formatDateTime,
  formatDurationCompact,
  formatErrorStageBadge,
  formatNumber,
  formatPct,
  formatTokenBreakdown,
  formatTurnErrorStageBadge,
  formatVnd,
  truncateMiddle,
} from "../lib/format-vi";
import { icons } from "../lib/icons";
import { renderLimitPill, shortSessionId } from "../lib/limit-usage";
import { createReadyLatch, readScreenCache, writeScreenCache } from "../lib/screen-cache";
import { navigateTo, pushToast, type LogViewMode } from "../lib/toast-bus";
import {
  ALL_USERS_ID,
  EMPTY_SCOPE_CLIENT_ID,
  getActiveUserId,
  getUserClientIds,
  isWorkspaceLoaded,
  loadWorkspaceConfig,
  resolveScopedClientIdParam,
} from "../lib/ui-state";
import {
  EMPTY_DIAG_FILTER,
  EMPTY_SYS_FILTER,
  buildLogsHash,
  diagFilterToRecord,
  loadLogsSessionState,
  matchesSseLogEvent,
  parseHops,
  parseSseLoggedBundle,
  parseLogsHash,
  saveLogsSessionState,
  sseGroupToSessionItem,
  sseGroupToTurnItem,
  sseRequestToLogItem,
  sysFilterToRecord,
  type SseGroupRow,
  type SseLoggedBundle,
  type SseRequestRow,
  type DiagFilterState,
  type DiagnosticEventItem,
  type LogDiagnosticsResponse,
  type LogRequestItem,
  type LogSessionItem,
  type LogTurnItem,
  type SystemEventItem,
  type SystemFilterState,
} from "./screen-logs-state";
import { renderSessionsView, type SessionTurnsBucket } from "./screen-logs-sessions";
import {
  renderDetailDialogBody,
  renderDiagnosticsView,
  renderExportDropdown,
  renderSystemView,
} from "./screen-logs-views";

const TURN_SORT_OPTIONS = [
  { value: "timestamp:desc", label: "Mới nhất" },
  { value: "timestamp:asc", label: "Cũ nhất" },
  { value: "cost_vnd:desc", label: "Chi phí cao nhất" },
  { value: "request_count:desc", label: "Nhiều request nhất" },
  { value: "latency_ms:desc", label: "Độ trễ lớn nhất" },
  { value: "cache_pct:desc", label: "Cache % cao nhất" },
  { value: "total_tokens:desc", label: "Nhiều token nhất" },
];

const COL_TO_SORT_KEY: Record<string, string> = {
  timestamp: "timestamp",
  tokens: "total_tokens",
  latency_ms: "latency_ms",
  cost_vnd: "cost_vnd",
  path: "drift_count",
};

const LIVE_RESYNC_MS = 60_000;

@customElement("nh-screen-logs")
export class NhScreenLogs extends LitElement {
  @property({ type: String }) initialLegId = "";
  @property({ type: String }) initialClientId = "";
  @property({ type: String }) initialProviderId = "";
  @property({ type: String }) initialFilter = "";
  @property({ attribute: false }) initialFilterMap?: Record<string, string>;
  @property({ type: String }) initialView: LogViewMode | "" = "";
  @property({ type: String }) openRequestId = "";
  @property({ type: String }) openTurnKey = "";
  @property({ type: String }) openSessionId = "";
  @property({ type: Number }) refreshTick = 0;

  @state() private viewMode: LogViewMode = "requests";
  @state() private filter: LogsFilterState = createEmptyLogsFilter();
  @state() private diagFilter: DiagFilterState = { ...EMPTY_DIAG_FILTER };
  @state() private sysFilter: SystemFilterState = { ...EMPTY_SYS_FILTER };
  @state() private facets: LogFacetsData | null = null;
  @state() private catalog: LogsCatalogOptions = { clients: [], providers: [], legs: [], models: [], tags: [] };
  @state() private page = 1;
  @state() private pageSize = 50;
  @state() private total = 0;
  @state() private summary: Record<string, number> = {};
  @state() private requests: LogRequestItem[] = [];
  @state() private turns: LogTurnItem[] = [];
  @state() private sessions: LogSessionItem[] = [];
  @state() private diagEvents: DiagnosticEventItem[] = [];
  @state() private sysEvents: SystemEventItem[] = [];
  @state() private allTags: string[] = [];
  @state() private loading = true;
  @state() private refreshing = false;
  @state() private error = "";
  @state() private livePaused = false;
  @state() private newRowsCount = 0;
  @state() private detail: LogRequestItem | null = null;
  @state() private diagnostics: LogDiagnosticsResponse | null = null;
  @state() private copiedReqId = "";
  @state() private copiedSessionId = "";
  @state() private turnChildren: Record<string, { items: NhTurnChildRequest[]; total: number; loading: boolean }> = {};
  @state() private expandedTurns: Record<string, boolean> = {};
  @state() private sessionTurns: Record<string, SessionTurnsBucket> = {};
  @state() private expandedSessions: Record<string, boolean> = {};

  private _hasLoadedOnce = false;
  private _pendingOpenRequestId = "";
  private _pendingOpenTurnKey = "";
  private _pendingOpenSessionId = "";
  private _lastConsumedReqId = "";
  private _lastConsumedTurnKey = "";
  private _lastConsumedSessionId = "";
  private _reloadAfterUpdate = false;
  private _loadSeq = 0;
  private _facetsSeq = 0;
  private _detailSeq = 0;
  private _nextTurnChildSeq = 0;
  private _turnChildSeq: Record<string, number> = {};
  private _nextSessionTurnSeq = 0;
  private _sessionTurnSeq: Record<string, number> = {};
  private _loadAbort: AbortController | null = null;
  private _facetsAbort: AbortController | null = null;
  private _sseTimer: ReturnType<typeof setTimeout> | null = null;
  private _lastSseLoadAt = 0;
  private _reqCopyTimer: ReturnType<typeof setTimeout> | null = null;
  private _sessCopyTimer: ReturnType<typeof setTimeout> | null = null;
  private _undoFilter: { toastId: string; prev: LogsFilterState } | null = null;
  private _ready = createReadyLatch();
  private _liveTimer: ReturnType<typeof setInterval> | null = null;
  private _itemRevisions = new Map<string, number>();
  private _groupRevisions = new Map<string, number>();

  get whenReady(): Promise<void> {
    return this._ready.promise;
  }

  protected createRenderRoot() { return this; }

  private _isRequestFamily(v: LogViewMode): boolean {
    return v === "requests" || v === "turns" || v === "sessions";
  }

  private _paramsForView(v: LogViewMode): Record<string, string> {
    if (v === "system") return sysFilterToRecord(this.sysFilter);
    const rec = v === "diagnostics" ? diagFilterToRecord(this.diagFilter) : filterToQueryRecord(this.filter);
    const scope = resolveScopedClientIdParam(rec.client_id || "");
    if (scope.activeUserId !== ALL_USERS_ID) {
      rec.client_id = scope.effectiveClientId;
    }
    return rec;
  }

  private _viewCacheKey(view: LogViewMode = this.viewMode): string {
    const params = Object.entries(this._paramsForView(view))
      .filter(([, val]) => Boolean(val))
      .sort(([a], [b]) => a.localeCompare(b));
    return `logs:u:${getActiveUserId()}:view:${view}:p${this.page}:s${this.pageSize}:${JSON.stringify(params)}`;
  }

  private _hydrateViewFromCache(view: LogViewMode = this.viewMode): boolean {
    const cached = readScreenCache<{ total: number; summary: Record<string, number>; items: unknown[] }>(
      this,
      this._viewCacheKey(view),
    );
    if (!cached) return false;
    this.total = cached.total;
    this.summary = cached.summary;
    if (view === "requests") this.requests = cached.items as LogRequestItem[];
    else if (view === "turns") this.turns = cached.items as LogTurnItem[];
    else if (view === "sessions") this.sessions = cached.items as LogSessionItem[];
    else if (view === "diagnostics") this.diagEvents = cached.items as DiagnosticEventItem[];
    else this.sysEvents = cached.items as SystemEventItem[];
    this._hasLoadedOnce = true;
    this.loading = false;
    return true;
  }

  private _sanitizeSortForView(v: LogViewMode): void {
    const sb = this.filter.sortBy;
    const invalidForRequests = sb === "turn_count" || sb === "request_count" || sb === "cache_pct";
    const invalidForTurns = sb === "turn_count";
    if ((v === "requests" && invalidForRequests) || (v === "turns" && invalidForTurns)) {
      this.filter = { ...this.filter, sortBy: "timestamp" };
    }
  }

  connectedCallback() {
    super.connectedCallback();
    const hasExplicitProps = Boolean(
      this.initialLegId || this.initialClientId || this.initialProviderId ||
      this.initialFilter || this.initialView || this.openRequestId || this.openTurnKey || this.openSessionId ||
      (this.initialFilterMap && Object.keys(this.initialFilterMap).length > 0),
    );

    if (hasExplicitProps) {
      this._applyExternalProps();
    } else {
      const fromHash = typeof window !== "undefined" ? parseLogsHash(window.location.hash) : null;
      if (fromHash && (Object.keys(fromHash.filterMap).length > 0 || fromHash.viewMode !== "requests")) {
        this.viewMode = fromHash.viewMode;
        if (fromHash.viewMode === "diagnostics") {
          this.diagFilter = { ...EMPTY_DIAG_FILTER, ...this._mapToDiag(fromHash.filterMap) };
        } else if (fromHash.viewMode === "system") {
          this.sysFilter = { ...EMPTY_SYS_FILTER, ...this._mapToSys(fromHash.filterMap) };
        } else {
          this.filter = queryRecordToFilter(fromHash.filterMap);
        }
      } else {
        const saved = loadLogsSessionState();
        if (saved) {
          if (saved.viewMode) this.viewMode = saved.viewMode;
          if (saved.pageSize) this.pageSize = saved.pageSize;
          if (saved.filter) this.filter = { ...createEmptyLogsFilter(), ...saved.filter };
          if (saved.diagFilter) this.diagFilter = { ...EMPTY_DIAG_FILTER, ...saved.diagFilter };
          if (saved.sysFilter) this.sysFilter = { ...EMPTY_SYS_FILTER, ...saved.sysFilter };
        }
      }
    }

    window.addEventListener("nh-sse-event", this._onSse);
    window.addEventListener("nh-sse-status", this._onSseStatus);
    window.addEventListener("keydown", this._onKeyDown);
    window.addEventListener("nh-toast-action", this._onToastAction as EventListener);
    window.addEventListener("nh-user-changed", this._onUserChanged);
    window.addEventListener("nh-workspace-updated", this._onWorkspaceUpdated);
    if (!isWorkspaceLoaded()) void loadWorkspaceConfig();
    const cachedCat = readScreenCache<{ allTags: string[]; catalog: LogsCatalogOptions }>(this, "logs:catalog");
    if (cachedCat) {
      this.allTags = cachedCat.allTags;
      this.catalog = cachedCat.catalog;
    }
    const cachedFacets = readScreenCache<LogFacetsData>(this, "logs:facets");
    if (cachedFacets) {
      this.facets = cachedFacets;
    }
    const hit = this._hydrateViewFromCache();
    if (hit) this._ready.resolve();
    void this._loadCatalogAndTags();
    void this._load(!hit);
    if (this._isRequestFamily(this.viewMode)) void this._loadFacets();
    this._liveTimer = setInterval(() => {
      if (!this.livePaused && this._isRequestFamily(this.viewMode)) void this._load(false);
    }, LIVE_RESYNC_MS);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._ready.resolve();
    this._loadSeq += 1;
    this._facetsSeq += 1;
    this._detailSeq += 1;
    this._turnChildSeq = {};
    this._sessionTurnSeq = {};
    this._loadAbort?.abort();
    this._facetsAbort?.abort();
    if (this._sseTimer) { clearTimeout(this._sseTimer); this._sseTimer = null; }
    if (this._reqCopyTimer) { clearTimeout(this._reqCopyTimer); this._reqCopyTimer = null; }
    if (this._sessCopyTimer) { clearTimeout(this._sessCopyTimer); this._sessCopyTimer = null; }
    if (this._liveTimer) { clearInterval(this._liveTimer); this._liveTimer = null; }
    window.removeEventListener("nh-sse-event", this._onSse);
    window.removeEventListener("nh-sse-status", this._onSseStatus);
    window.removeEventListener("keydown", this._onKeyDown);
    window.removeEventListener("nh-toast-action", this._onToastAction as EventListener);
    window.removeEventListener("nh-user-changed", this._onUserChanged);
    window.removeEventListener("nh-workspace-updated", this._onWorkspaceUpdated);
  }

  private _onUserChanged = (): void => {
    const saved = loadLogsSessionState();
    this.viewMode = saved?.viewMode ?? "requests";
    this.pageSize = saved?.pageSize ?? 50;
    this.filter = saved?.filter ? { ...createEmptyLogsFilter(), ...saved.filter } : createEmptyLogsFilter();
    this.diagFilter = saved?.diagFilter ? { ...EMPTY_DIAG_FILTER, ...saved.diagFilter } : { ...EMPTY_DIAG_FILTER };
    this.sysFilter = saved?.sysFilter ? { ...EMPTY_SYS_FILTER, ...saved.sysFilter } : { ...EMPTY_SYS_FILTER };
    this._sanitizeSortForView(this.viewMode);
    this._persistState();
    this.page = 1;
    this.newRowsCount = 0;
    this._clearExpandedCaches();
    const hit = this._hydrateViewFromCache();
    void this._load(!hit);
    if (this._isRequestFamily(this.viewMode)) void this._loadFacets();
  };

  private _onWorkspaceUpdated = (): void => {
    if (getActiveUserId() === ALL_USERS_ID) return;
    this._clearExpandedCaches();
    void this._load(false);
    if (this._isRequestFamily(this.viewMode)) void this._loadFacets();
  };

  private _mapToDiag(m: Record<string, string>): Partial<DiagFilterState> {
    return {
      q: m.q || "", minSeverity: m.min_severity || "", severity: m.severity || "",
      category: m.category || "", eventCode: m.event_code || "", source: m.source || "",
      requestId: m.request_id || "", traceId: m.trace_id || "", legId: m.leg_id || "",
      providerId: m.provider_id || "", clientId: m.client_id || "",
      since: m.since ?? m.since_ts ?? EMPTY_DIAG_FILTER.since, until: m.until || m.until_ts || "",
    };
  }

  private _mapToSys(m: Record<string, string>): Partial<SystemFilterState> {
    return {
      q: m.q || "", minSeverity: m.min_severity || "", severity: m.severity || "",
      category: m.category || "", eventCode: m.event_code || "", component: m.component || "",
      since: m.since ?? m.since_ts ?? EMPTY_SYS_FILTER.since, until: m.until || m.until_ts || "",
    };
  }

  private _applyExternalProps(): void {
    const merged: Record<string, string> = { ...(this.initialFilterMap ?? {}) };
    if (this.initialLegId) merged.leg_id = this.initialLegId;
    if (this.initialClientId) merged.client_id = this.initialClientId;
    if (this.initialProviderId) merged.provider_id = this.initialProviderId;
    if (this.initialFilter) merged.outcome = this.initialFilter;

    if (
      this.initialView === "requests" || this.initialView === "turns" ||
      this.initialView === "sessions" || this.initialView === "diagnostics" || this.initialView === "system"
    ) {
      this.viewMode = this.initialView;
    } else if (this.openSessionId) {
      this.viewMode = "sessions";
    } else if (this.openTurnKey) {
      this.viewMode = "turns";
    }

    if (Object.keys(merged).length > 0) {
      if (this.viewMode === "diagnostics") this.diagFilter = { ...EMPTY_DIAG_FILTER, ...this._mapToDiag(merged) };
      else if (this.viewMode === "system") this.sysFilter = { ...EMPTY_SYS_FILTER, ...this._mapToSys(merged) };
      else this.filter = queryRecordToFilter(merged);
    }

    if (this.openRequestId && this.openRequestId !== this._lastConsumedReqId) {
      this._pendingOpenRequestId = this.openRequestId;
    }
    if (this.openTurnKey && this.openTurnKey !== this._lastConsumedTurnKey) {
      this._pendingOpenTurnKey = this.openTurnKey;
    }
    if (this.openSessionId && this.openSessionId !== this._lastConsumedSessionId) {
      this._pendingOpenSessionId = this.openSessionId;
    }
  }

  protected willUpdate(changed: PropertyValues<this>) {
    if (!this.hasUpdated) return;
    let dirty = false;
    if (changed.has("initialView") && this.initialView && this.viewMode !== this.initialView) {
      this.viewMode = this.initialView;
      this._sanitizeSortForView(this.viewMode);
      this.page = 1;
      if (this.viewMode !== "turns" && this.viewMode !== "sessions") {
        this._turnChildSeq = {};
        if (Object.keys(this.turnChildren).length > 0) this.turnChildren = {};
      }
      if (this.viewMode !== "sessions") {
        this._sessionTurnSeq = {};
        if (Object.keys(this.sessionTurns).length > 0) this.sessionTurns = {};
      }
      dirty = true;
    }
    if (changed.has("initialFilterMap") && this.initialFilterMap && Object.keys(this.initialFilterMap).length > 0) {
      if (this.viewMode === "diagnostics") this.diagFilter = { ...EMPTY_DIAG_FILTER, ...this._mapToDiag(this.initialFilterMap) };
      else if (this.viewMode === "system") this.sysFilter = { ...EMPTY_SYS_FILTER, ...this._mapToSys(this.initialFilterMap) };
      else this.filter = queryRecordToFilter(this.initialFilterMap);
      this.page = 1;
      dirty = true;
    }
    if (changed.has("initialLegId") && this.filter.legId !== this.initialLegId) {
      this.filter = { ...this.filter, legId: this.initialLegId };
      this.page = 1;
      dirty = true;
    }
    if (changed.has("initialClientId") && this.filter.clientId !== this.initialClientId) {
      this.filter = { ...this.filter, clientId: this.initialClientId };
      this.page = 1;
      dirty = true;
    }
    if (changed.has("initialProviderId") && this.filter.providerId !== this.initialProviderId) {
      this.filter = { ...this.filter, providerId: this.initialProviderId };
      this.page = 1;
      dirty = true;
    }
    if (changed.has("initialFilter")) {
      const nextOcs = this.initialFilter ? this.initialFilter.split(",").map((x) => x.trim()).filter(Boolean) : [];
      if (nextOcs.join(",") !== this.filter.outcomes.join(",")) {
        this.filter = { ...this.filter, outcomes: nextOcs };
        this.page = 1;
        dirty = true;
      }
    }
    if (changed.has("openRequestId") && this.openRequestId && this.openRequestId !== this._lastConsumedReqId) {
      this._pendingOpenRequestId = this.openRequestId;
    }
    if (changed.has("openTurnKey") && this.openTurnKey && this.openTurnKey !== this._lastConsumedTurnKey) {
      this._pendingOpenTurnKey = this.openTurnKey;
      if (!this.initialView && this.viewMode !== "turns") {
        this.viewMode = "turns";
        this.page = 1;
        dirty = true;
      }
    }
    if (changed.has("openSessionId") && this.openSessionId && this.openSessionId !== this._lastConsumedSessionId) {
      this._pendingOpenSessionId = this.openSessionId;
      if (!this.initialView && this.viewMode !== "sessions") {
        this.viewMode = "sessions";
        this.page = 1;
        dirty = true;
      }
    }
    if (dirty) this._reloadAfterUpdate = true;
  }

  protected updated(changed: PropertyValues<this>) {
    const reload = this._reloadAfterUpdate;
    this._reloadAfterUpdate = false;
    if (reload || (changed.has("refreshTick") && changed.get("refreshTick") !== undefined)) {
      void this.updateComplete.then(() => {
        void this._load(reload);
        if (this._isRequestFamily(this.viewMode)) void this._loadFacets();
      });
    } else if (!this.loading && (this._pendingOpenRequestId || this._pendingOpenTurnKey || this._pendingOpenSessionId)) {
      void this.updateComplete.then(() => this._consumePendingDeepLinks());
    }
  }

  private _persistState(syncHash = true): void {
    saveLogsSessionState({
      viewMode: this.viewMode,
      pageSize: this.pageSize,
      filter: this.filter,
      diagFilter: this.diagFilter,
      sysFilter: this.sysFilter,
    });
    if (syncHash && typeof window !== "undefined" && (this.closest("nh-app") || window.location.hash.startsWith("#logs"))) {
      const nextHash = buildLogsHash(this.viewMode, this.filter, this.diagFilter, this.sysFilter);
      if (window.location.hash !== nextHash) {
        try { window.history.replaceState(null, "", nextHash); } catch { /* ignore */ }
      }
    }
  }

  private async _loadCatalogAndTags(): Promise<void> {
    const [tagsRes, cliRes, catRes] = await Promise.allSettled([
      apiGet<{ tags: Array<{ tag: string }> }>("/api/logs/tags"),
      apiGet<{ clients: Array<{ id: string; name: string }> }>("/api/clients"),
      apiGet<{ providers?: Array<{ id: string; name: string }>; legs?: Array<{ id: string; name?: string; model_id?: string }> }>("/api/routing/catalog"),
    ]);
    const tags = tagsRes.status === "fulfilled" ? (tagsRes.value.tags ?? []).map((t) => t.tag) : this.allTags;
    this.allTags = tags;
    const clients = cliRes.status === "fulfilled"
      ? (cliRes.value.clients ?? []).map((c) => ({ value: c.id, label: c.name || c.id }))
      : [];
    const providers = catRes.status === "fulfilled"
      ? (catRes.value.providers ?? []).map((p) => ({ value: p.id, label: p.name || p.id }))
      : [];
    const legs = catRes.status === "fulfilled"
      ? (catRes.value.legs ?? []).map((l) => ({ value: l.id, label: l.name ? `${l.id} (${l.name})` : l.id }))
      : [];
    const models = catRes.status === "fulfilled"
      ? Array.from(new Set((catRes.value.legs ?? []).map((l) => l.model_id || "").filter(Boolean)))
      : [];
    this.catalog = { clients, providers, legs, models, tags };
    writeScreenCache(this, "logs:catalog", { allTags: this.allTags, catalog: this.catalog });
  }

  private async _loadFacets(): Promise<void> {
    const seq = ++this._facetsSeq;
    this._facetsAbort?.abort();
    const rec = filterToQueryRecord(this.filter);
    const scope = resolveScopedClientIdParam(rec.client_id || "");
    if (scope.emptyScope) {
      this.facets = null;
      return;
    }
    if (scope.activeUserId !== ALL_USERS_ID) {
      rec.client_id = scope.effectiveClientId;
    }
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    this._facetsAbort = ctrl;
    try {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(rec)) {
        if (k === "sort_by" || k === "sort_dir") continue;
        if (v) qs.set(k, v);
      }
      const res = await apiGet<LogFacetsData>(`/api/logs/facets${qs.toString() ? `?${qs}` : ""}`, { signal: ctrl?.signal });
      if (seq !== this._facetsSeq) return;
      if (res && typeof res === "object") {
        this.facets = res;
        writeScreenCache(this, "logs:facets", res);
      }
    } catch {
      // Facets are best-effort enhancement; ignore abort or offline errors
    }
  }

  private _activeParams(): Record<string, string> {
    return this._paramsForView(this.viewMode);
  }

  private async _load(showSkeleton: boolean, opts?: { pageFlip?: boolean }): Promise<void> {
    const seq = ++this._loadSeq;
    const targetView = this.viewMode;
    this._loadAbort?.abort();
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    this._loadAbort = ctrl;

    const activeParams = this._paramsForView(targetView);
    if (targetView !== "system" && activeParams.client_id === EMPTY_SCOPE_CLIENT_ID) {
      this._loadAbort?.abort();
      this.total = 0;
      this.summary = {};
      if (targetView === "requests") this.requests = [];
      else if (targetView === "turns") this.turns = [];
      else if (targetView === "sessions") this.sessions = [];
      else this.diagEvents = [];
      this._hasLoadedOnce = true;
      this.loading = false;
      this.refreshing = false;
      this._ready.resolve();
      return;
    }

    const useFullSkeleton = showSkeleton && (
      !this._hasLoadedOnce ||
      (targetView === "requests" && this.requests.length === 0) ||
      (targetView === "turns" && this.turns.length === 0) ||
      (targetView === "sessions" && this.sessions.length === 0) ||
      (targetView === "diagnostics" && this.diagEvents.length === 0) ||
      (targetView === "system" && this.sysEvents.length === 0)
    );
    if (useFullSkeleton) this.loading = true;
    else if (showSkeleton) this.refreshing = true;
    this.error = "";

    let loadedOk = false;
    try {
      this._sanitizeSortForView(targetView);
      const qs = new URLSearchParams({ page: String(this.page), page_size: String(this.pageSize) });
      if (targetView === "diagnostics" || targetView === "system") {
        qs.set("limit", String(this.pageSize));
        qs.set("offset", String((this.page - 1) * this.pageSize));
      } else if (opts?.pageFlip) {
        qs.set("include_summary", "false");
      }
      for (const [k, v] of Object.entries(activeParams)) if (v) qs.set(k, v);

      const endpoint = targetView === "requests"
        ? `/api/logs/requests?${qs}`
        : targetView === "turns"
          ? `/api/logs/turns?${qs}`
          : targetView === "sessions"
            ? `/api/logs/sessions?${qs}`
            : targetView === "diagnostics"
              ? `/api/logs/diagnostics?${qs}`
              : `/api/logs/system?${qs}`;

      const res = await apiGet<{ total?: number; summary?: Record<string, number> | null; items?: unknown[]; events?: unknown[] }>(endpoint, { signal: ctrl?.signal });
      if (seq !== this._loadSeq || targetView !== this.viewMode) return;

      const list = (res.items ?? res.events ?? []) as unknown[];
      this.total = res.total ?? list.length;
      if (res.summary && typeof res.summary === "object") this.summary = res.summary;
      else if (!opts?.pageFlip && this._isRequestFamily(targetView)) this.summary = {};

      if (targetView === "requests") {
        this.requests = list as LogRequestItem[];
      } else if (targetView === "turns") {
        this.turns = list as LogTurnItem[];
        for (const t of this.turns) {
          const key = `${t.session_id}::${t.turn_id}`;
          if (this.expandedTurns[key] && !this.turnChildren[key]) {
            void this._loadTurnChildren(t.session_id, t.turn_id, 0);
          }
        }
      } else if (targetView === "sessions") {
        this.sessions = list as LogSessionItem[];
        for (const s of this.sessions) {
          if (this.expandedSessions[s.session_id] && !this.sessionTurns[s.session_id]) {
            void this._loadSessionTurns(s.session_id, 0);
          }
        }
      } else if (targetView === "diagnostics") {
        this.diagEvents = list as DiagnosticEventItem[];
      } else {
        this.sysEvents = list as SystemEventItem[];
      }

      writeScreenCache(this, this._viewCacheKey(targetView), {
        total: this.total,
        summary: this.summary,
        items: list,
      });
      this.newRowsCount = 0;
      this._hasLoadedOnce = true;
      loadedOk = true;
    } catch (err) {
      if ((err as { name?: string })?.name === "AbortError") return;
      if (seq !== this._loadSeq || targetView !== this.viewMode) return;
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      if (seq === this._loadSeq) {
        this.loading = false;
        this.refreshing = false;
        this._ready.resolve();
      }
    }

    if (loadedOk && seq === this._loadSeq && targetView === this.viewMode) {
      await this.updateComplete;
      if (seq === this._loadSeq && targetView === this.viewMode) {
        await this._consumePendingDeepLinks();
      }
    }
  }

  private _refreshTurnChildrenOnSse(): void {
    if (this.viewMode !== "turns" && this.viewMode !== "sessions") {
      this._turnChildSeq = {};
      if (Object.keys(this.turnChildren).length > 0) this.turnChildren = {};
      this._sessionTurnSeq = {};
      if (Object.keys(this.sessionTurns).length > 0) this.sessionTurns = {};
      return;
    }
    if (this.viewMode === "sessions") {
      const nextS: Record<string, SessionTurnsBucket> = {};
      const reloadS: string[] = [];
      for (const [sid, isExp] of Object.entries(this.expandedSessions)) {
        if (!isExp) continue;
        if (this.sessionTurns[sid]) nextS[sid] = this.sessionTurns[sid];
        if (sid) reloadS.push(sid);
      }
      this._sessionTurnSeq = {};
      this.sessionTurns = nextS;
      for (const sid of reloadS) void this._loadSessionTurns(sid, 0);
    }
    const next: typeof this.turnChildren = {};
    const toReload: Array<[string, string]> = [];
    for (const [key, isExpanded] of Object.entries(this.expandedTurns)) {
      if (!isExpanded) continue;
      if (this.turnChildren[key]) next[key] = this.turnChildren[key];
      const sepIdx = key.indexOf("::");
      const sid = sepIdx >= 0 ? key.slice(0, sepIdx) : "";
      const tid = sepIdx >= 0 ? key.slice(sepIdx + 2) : "";
      if (sid && tid) toReload.push([sid, tid]);
    }
    this._turnChildSeq = {};
    this.turnChildren = next;
    for (const [sid, tid] of toReload) void this._loadTurnChildren(sid, tid, 0);
  }

  private _triggerLiveSseReload(): void {
    this._lastSseLoadAt = Date.now();
    void this._load(false);
    this._refreshTurnChildrenOnSse();
  }

  private _onSseStatus = (e: Event) => {
    const st = (e as CustomEvent<{ state?: string }>).detail?.state;
    if (st !== "connected") return;
    if (this.viewMode === "diagnostics" || this.viewMode === "system") return;
    void this._load(false);
    if (this.viewMode === "turns" || this.viewMode === "sessions") this._refreshTurnChildrenOnSse();
  };

  private _mapChildRequest(r: LogRequestItem): NhTurnChildRequest {
    const stBadge = formatErrorStageBadge(r);
    const childStatus: NhTurnChildRequest["status"] =
      r.outcome_category === "gate_blocked_all"
        ? "gate_blocked"
        : r.outcome_category === "recovered"
          ? "recovered"
          : (r.outcome_category === "final_error" || r.outcome_category === "client_4xx" || r.outcome_category === "unassigned_type" || r.outcome_category === "client_disabled" || (r.status_code ?? 200) >= 400)
            ? "error"
            : "ok";
    return {
      id: r.request_id,
      timeText: formatCompactDateTime(r.timestamp),
      timeTitle: formatDateTime(r.timestamp),
      requestType: r.request_type,
      modelId: r.model_id,
      pathHops: parseHops(r.path_summary, r.outcome_category === "final_error"),
      finalError: r.outcome_category === "final_error",
      errorSnippet: r.final_error_message,
      latencyMs: r.latency_ms,
      totalTokens: r.total_tokens,
      inputTokens: r.input_tokens,
      outputTokens: r.output_tokens,
      cachedTokens: r.cached_tokens,
      costVnd: r.cost_vnd,
      srcProto: r.src_proto,
      protocol: r.protocol,
      errorStageLabel: stBadge?.label,
      errorStageVariant: stBadge?.variant,
      driftCount: r.drift_count ?? 0,
      gateBlocked: r.outcome_category === "gate_blocked_all",
      cachePct: r.cache_pct ?? calcCachePct(r.input_tokens, r.cached_tokens) ?? 0,
      status: childStatus,
      limitUsage: r.limit_usage,
    };
  }

  private _upsertByKey<T>(list: T[], keyOf: (x: T) => string, item: T, insertAtHead: boolean): T[] {
    const key = keyOf(item);
    const idx = list.findIndex((x) => keyOf(x) === key);
    if (idx >= 0) {
      const next = [...list];
      next[idx] = item;
      if (insertAtHead && idx > 0) {
        next.splice(idx, 1);
        next.unshift(item);
      }
      return next;
    }
    return insertAtHead ? [item, ...list] : [...list, item];
  }

  private _applySseBundle(bundle: SseLoggedBundle): boolean {
    const reqRow = bundle.request as SseRequestRow;
    const item = sseRequestToLogItem(reqRow);
    const itemRev = Number(reqRow.revision ?? reqRow.id ?? 0);
    const knownItemRev = this._itemRevisions.get(item.request_id);
    if (knownItemRev !== undefined && itemRev < knownItemRev) return false;
    this._itemRevisions.set(item.request_id, Math.max(knownItemRev ?? 0, itemRev));

    const sortBy = this.filter.sortBy || "timestamp";
    const sortDir = this.filter.sortDir || "desc";
    const insertAtHead = sortBy === "timestamp" && sortDir === "desc";

    let changed = false;
    if (this.viewMode === "requests" && this.page === 1) {
      const exists = this.requests.some((r) => r.request_id === item.request_id);
      let next = this._upsertByKey(this.requests, (r) => r.request_id, item, insertAtHead);
      if (next.length > this.pageSize) next = next.slice(0, this.pageSize);
      if (!exists) this.total += 1;
      this.requests = next;
      changed = true;
    }

    const prompt = bundle.prompt as SseGroupRow | null | undefined;
    if (prompt && prompt.session_id && prompt.turn_id) {
      const key = `${prompt.session_id}::${prompt.turn_id}`;
      const rev = Number(prompt.revision ?? 0);
      const known = this._groupRevisions.get(`turn:${key}`);
      if (known === undefined || rev >= known) {
        this._groupRevisions.set(`turn:${key}`, rev);
        const turnItem = sseGroupToTurnItem(prompt);
        if (this.viewMode === "turns" && this.page === 1) {
          const exists = this.turns.some((t) => `${t.session_id}::${t.turn_id}` === key);
          let next = this._upsertByKey(this.turns, (t) => `${t.session_id}::${t.turn_id}`, turnItem, insertAtHead);
          if (next.length > this.pageSize) next = next.slice(0, this.pageSize);
          if (!exists) this.total += 1;
          this.turns = next;
          changed = true;
        }
        if (this.viewMode === "sessions") {
          const bucket = this.sessionTurns[prompt.session_id];
          if (bucket) {
            const exists = bucket.items.some((t) => `${t.session_id}::${t.turn_id}` === key);
            let items = this._upsertByKey(bucket.items, (t) => `${t.session_id}::${t.turn_id}`, turnItem, insertAtHead);
            if (items.length > 10) items = items.slice(0, 10);
            this.sessionTurns = {
              ...this.sessionTurns,
              [prompt.session_id]: { ...bucket, items, total: Math.max(bucket.total, exists ? bucket.total : bucket.total + 1) },
            };
            changed = true;
          }
        }
        const childKey = key;
        if (this.expandedTurns[childKey]) {
          const bucket = this.turnChildren[childKey];
          if (bucket) {
            const child = this._mapChildRequest(item);
            const exists = bucket.items.some((c) => c.id === child.id);
            let items = this._upsertByKey(bucket.items, (c) => c.id, child, true);
            if (items.length > 10) items = items.slice(0, 10);
            this.turnChildren = {
              ...this.turnChildren,
              [childKey]: { ...bucket, items, total: Math.max(bucket.total, exists ? bucket.total : bucket.total + 1) },
            };
            changed = true;
          }
        }
      }
    }

    const session = bundle.session as SseGroupRow | null | undefined;
    if (session && session.session_id) {
      const rev = Number(session.revision ?? 0);
      const known = this._groupRevisions.get(`session:${session.session_id}`);
      if (known === undefined || rev >= known) {
        this._groupRevisions.set(`session:${session.session_id}`, rev);
        if (this.viewMode === "sessions" && this.page === 1) {
          const sessItem = sseGroupToSessionItem(session);
          const exists = this.sessions.some((s) => s.session_id === sessItem.session_id);
          let next = this._upsertByKey(this.sessions, (s) => s.session_id, sessItem, insertAtHead);
          if (next.length > this.pageSize) next = next.slice(0, this.pageSize);
          if (!exists) this.total += 1;
          this.sessions = next;
          changed = true;
        }
      }
    }
    return changed;
  }

  private _onSse = (e: Event) => {
    const detail = (e as CustomEvent<{ ev: string; data?: unknown }>).detail;
    if (detail?.ev !== "request_logged") return;
    if (this.viewMode === "diagnostics" || this.viewMode === "system") return;
    const bundle = parseSseLoggedBundle(detail.data);
    const flat = bundle
      ? bundle.request
      : (detail.data && typeof detail.data === "object" ? (detail.data as Record<string, unknown>) : {});
    const scopedIds = getUserClientIds();
    if (scopedIds !== null) {
      if (scopedIds.length === 0) return;
      const cid = String((flat as Record<string, unknown>).client_id ?? "").trim();
      if (cid && !scopedIds.includes(cid)) return;
    }
    if (!matchesSseLogEvent(detail.data, this.filter)) return;

    if (this.livePaused || this.page !== 1) {
      this.newRowsCount += 1;
      return;
    }

    if (bundle) {
      if (this._applySseBundle(bundle)) return;
      return;
    }
    const elapsed = Date.now() - this._lastSseLoadAt;
    if (elapsed >= 1500) {
      if (this._sseTimer) { clearTimeout(this._sseTimer); this._sseTimer = null; }
      this._triggerLiveSseReload();
    } else if (!this._sseTimer) {
      this._sseTimer = setTimeout(() => {
        this._sseTimer = null;
        if (!this.livePaused && this.page === 1) this._triggerLiveSseReload();
      }, 1500 - elapsed);
    }
  };

  private _onToastAction = (e: CustomEvent<{ id: string }>) => {
    if (this._undoFilter && e.detail?.id === this._undoFilter.toastId) {
      const prev = this._undoFilter.prev;
      this._undoFilter = null;
      this.filter = prev;
      this.page = 1;
      this._persistState();
      void this._load(true);
      void this._loadFacets();
    }
  };

  private _onKeyDown = (e: KeyboardEvent) => {
    if (e.isComposing) return;
    const dlg = this.querySelector<NhDialog>("#logs-detail-dlg");
    const dlgOpen = Boolean(dlg?.querySelector("dialog")?.hasAttribute("open"));
    if (dlgOpen && this.detail && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      const idx = this.requests.findIndex((r) => r.request_id === this.detail?.request_id);
      if (idx >= 0) {
        const nextIdx = e.key === "ArrowDown" ? idx + 1 : idx - 1;
        if (nextIdx >= 0 && nextIdx < this.requests.length) {
          e.preventDefault();
          void this._openDetail(this.requests[nextIdx]!.request_id);
        }
      }
      return;
    }
    if (e.key === "Escape" && dlgOpen) {
      dlg?.close();
      return;
    }
    const active = document.activeElement as HTMLElement | null;
    const isInput = Boolean(active && (active.tagName === "INPUT" || active.tagName === "TEXTAREA" || active.tagName === "SELECT" || active.isContentEditable));
    if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !isInput) {
      e.preventDefault();
      const fb = this.querySelector<NhLogsFilterBar>("nh-logs-filter-bar");
      if (fb) fb.focusSearch();
      else this.querySelector<HTMLInputElement>(".nh-logs-subfilter input")?.focus();
    }
  };

  private _clearExpandedCaches(): void {
    this._turnChildSeq = {};
    if (Object.keys(this.turnChildren).length > 0) this.turnChildren = {};
    this._sessionTurnSeq = {};
    if (Object.keys(this.sessionTurns).length > 0) this.sessionTurns = {};
  }

  private _onFilterChange(next: LogsFilterState): void {
    this.filter = next;
    this.page = 1;
    this._clearExpandedCaches();
    this._persistState();
    void this._load(true);
    void this._loadFacets();
  }

  private _onFilterReset(empty: LogsFilterState): void {
    this.filter = empty;
    this.page = 1;
    this._clearExpandedCaches();
    this._persistState();
    void this._load(true);
    void this._loadFacets();
  }

  private _applyQuickFilter(patch: Partial<LogsFilterState>, desc: string): void {
    const prev = { ...this.filter, outcomes: [...this.filter.outcomes] };
    const toastId = `logs-qf-${Date.now()}`;
    this._undoFilter = { toastId, prev };
    if (this.viewMode === "diagnostics" || this.viewMode === "system") this.viewMode = "requests";
    this.filter = { ...this.filter, ...patch };
    this.page = 1;
    this._clearExpandedCaches();
    this.querySelector<NhDialog>("#logs-detail-dlg")?.close();
    this._persistState();
    pushToast({ id: toastId, variant: "info", title: `Đã lọc: ${desc}`, actionLabel: "Hoàn tác", durationMs: 5000 });
    void this._load(true);
    void this._loadFacets();
  }

  private _switchView(next: LogViewMode): void {
    if (this.viewMode === next) return;
    this.viewMode = next;
    this._sanitizeSortForView(next);
    this.page = 1;
    this.newRowsCount = 0;
    if (next !== "turns" && next !== "sessions") {
      this._turnChildSeq = {};
      if (Object.keys(this.turnChildren).length > 0) this.turnChildren = {};
    }
    if (next !== "sessions") {
      this._sessionTurnSeq = {};
      if (Object.keys(this.sessionTurns).length > 0) this.sessionTurns = {};
    }
    const hit = this._hydrateViewFromCache(next);
    this._persistState();
    void this._load(!hit);
    if (this._isRequestFamily(next)) void this._loadFacets();
  }

  private async _consumePendingDeepLinks(): Promise<void> {
    const reqId = this._pendingOpenRequestId;
    const turnKey = this._pendingOpenTurnKey;
    const sessId = this._pendingOpenSessionId;
    if (!reqId && !turnKey && !sessId) return;
    this._pendingOpenRequestId = "";
    this._pendingOpenTurnKey = "";
    this._pendingOpenSessionId = "";
    if (reqId) this._lastConsumedReqId = reqId;
    if (turnKey) this._lastConsumedTurnKey = turnKey;
    if (sessId) this._lastConsumedSessionId = sessId;
    this.dispatchEvent(new CustomEvent("nh-logs-nav-consumed", { bubbles: true }));
    if (reqId) {
      await this._openDetail(reqId);
    } else if (sessId) {
      this.expandedSessions = { ...this.expandedSessions, [sessId]: true };
      await this._loadSessionTurns(sessId, 0);
    } else if (turnKey) {
      const sepIdx = turnKey.indexOf("::");
      const sid = sepIdx >= 0 ? turnKey.slice(0, sepIdx) : "";
      const tid = sepIdx >= 0 ? turnKey.slice(sepIdx + 2) : turnKey;
      if (sid && tid) {
        this.expandedTurns = { ...this.expandedTurns, [turnKey]: true };
        await this._loadTurnChildren(sid, tid, 0);
      }
    }
  }

  private async _openDetail(requestId: string): Promise<void> {
    const seq = ++this._detailSeq;
    this.diagnostics = null;
    this.copiedReqId = "";
    if (this._reqCopyTimer) { clearTimeout(this._reqCopyTimer); this._reqCopyTimer = null; }
    try {
      const encId = encodeURIComponent(requestId);
      const [detRes, diagRes] = await Promise.allSettled([
        apiGet<LogRequestItem>(`/api/logs/requests/${encId}`),
        apiGet<LogDiagnosticsResponse>(`/api/logs/requests/${encId}/diagnostics`),
      ]);
      if (seq !== this._detailSeq) return;
      if (detRes.status === "rejected") throw detRes.reason;
      this.detail = detRes.value;
      this.diagnostics = diagRes.status === "fulfilled" ? diagRes.value : null;
      const dlg = this.querySelector<NhDialog>("#logs-detail-dlg");
      if (dlg) { if (dlg.hasUpdated) dlg.show(); else void dlg.updateComplete.then(() => dlg.show()); }
    } catch (err) {
      if (seq !== this._detailSeq) return;
      pushToast({ variant: "error", title: "Không đọc được chi tiết", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _copyRequestId(requestId: string): Promise<void> {
    const id = requestId.trim();
    if (!id) return;
    if (!(await writeClipboardText(id))) {
      pushToast({ variant: "error", title: "Không sao chép được Request ID" });
      return;
    }
    this.copiedReqId = id;
    pushToast({ variant: "success", title: "Đã sao chép Request ID", description: id });
    if (this._reqCopyTimer) clearTimeout(this._reqCopyTimer);
    this._reqCopyTimer = setTimeout(() => { this.copiedReqId = ""; this._reqCopyTimer = null; }, 1800);
  }

  private async _copySessionId(sessionId: string): Promise<void> {
    const id = sessionId.trim();
    if (!id) return;
    if (!(await writeClipboardText(id))) {
      pushToast({ variant: "error", title: "Không sao chép được Session ID" });
      return;
    }
    this.copiedSessionId = id;
    pushToast({ variant: "success", title: "Đã sao chép Session ID", description: id });
    if (this._sessCopyTimer) clearTimeout(this._sessCopyTimer);
    this._sessCopyTimer = setTimeout(() => { this.copiedSessionId = ""; this._sessCopyTimer = null; }, 1800);
  }

  private async _loadSessionTurns(sessionId: string, offset = 0): Promise<void> {
    if (this.viewMode !== "sessions") return;
    const seq = (this._sessionTurnSeq[sessionId] = ++this._nextSessionTurnSeq);
    const prev = this.sessionTurns[sessionId]?.items ?? [];
    this.sessionTurns = {
      ...this.sessionTurns,
      [sessionId]: { items: prev, total: this.sessionTurns[sessionId]?.total ?? 0, loading: true },
    };
    try {
      const qs = new URLSearchParams({ offset: String(offset), limit: "10" });
      const rec = filterToQueryRecord(this.filter);
      const scope = resolveScopedClientIdParam(rec.client_id || "");
      if (scope.activeUserId !== ALL_USERS_ID) rec.client_id = scope.effectiveClientId;
      for (const [k, v] of Object.entries(rec)) {
        if (v && k !== "session_id" && k !== "sort_by" && k !== "sort_dir") qs.set(k, v);
      }
      const res = await apiGet<{ items: LogTurnItem[]; session_totals?: { turn_count?: number } }>(
        `/api/logs/sessions/${encodeURIComponent(sessionId)}/turns?${qs}`,
      );
      if (seq !== this._sessionTurnSeq[sessionId] || this.viewMode !== "sessions") return;
      const items = res.items ?? [];
      this.sessionTurns = {
        ...this.sessionTurns,
        [sessionId]: {
          items: offset === 0 ? items : [...prev, ...items],
          total: res.session_totals?.turn_count ?? items.length,
          loading: false,
        },
      };
    } catch {
      if (seq !== this._sessionTurnSeq[sessionId] || this.viewMode !== "sessions") return;
      this.sessionTurns = {
        ...this.sessionTurns,
        [sessionId]: { items: prev, total: prev.length, loading: false },
      };
    }
  }

  private async _loadTurnChildren(sessionId: string, turnId: string, offset = 0): Promise<void> {
    if (this.viewMode !== "turns" && this.viewMode !== "sessions") return;
    const key = `${sessionId}::${turnId}`;
    const seq = (this._turnChildSeq[key] = ++this._nextTurnChildSeq);
    const prev = this.turnChildren[key]?.items ?? [];
    this.turnChildren = { ...this.turnChildren, [key]: { items: prev, total: this.turnChildren[key]?.total ?? 0, loading: true } };
    try {
      const qs = new URLSearchParams({ offset: String(offset), limit: "10" });
      const rec = filterToQueryRecord(this.filter);
      const scope = resolveScopedClientIdParam(rec.client_id || "");
      if (this.filter.turnScope !== "turns") {
        if (scope.activeUserId !== ALL_USERS_ID) rec.client_id = scope.effectiveClientId;
        const skip = new Set(["session_id", "turn_id", "sort_by", "sort_dir", "turn_scope", "min_turn_requests", "min_turn_cost_vnd"]);
        for (const [k, v] of Object.entries(rec)) {
          if (v && !skip.has(k)) qs.set(k, v);
        }
      } else if (scope.activeUserId !== ALL_USERS_ID) {
        qs.set("client_id", scope.effectiveClientId);
      }
      const res = await apiGet<{ items: LogRequestItem[]; turn_totals?: { cnt?: number } }>(
        `/api/logs/turns/${encodeURIComponent(sessionId)}/${encodeURIComponent(turnId)}/requests?${qs}`,
      );
      if (seq !== this._turnChildSeq[key] || (this.viewMode !== "turns" && this.viewMode !== "sessions")) return;
      const mapped: NhTurnChildRequest[] = (res.items ?? []).map((r) => this._mapChildRequest(r));
      this.turnChildren = {
        ...this.turnChildren,
        [key]: { items: offset === 0 ? mapped : [...prev, ...mapped], total: res.turn_totals?.cnt ?? mapped.length, loading: false },
      };
    } catch {
      if (seq !== this._turnChildSeq[key] || (this.viewMode !== "turns" && this.viewMode !== "sessions")) return;
      this.turnChildren = { ...this.turnChildren, [key]: { items: prev, total: prev.length, loading: false } };
    }
  }

  private async _toggleTag(reqId: string, tag: string, add: boolean): Promise<void> {
    try {
      if (add) await apiPost(`/api/logs/requests/${encodeURIComponent(reqId)}/tags`, { tag });
      else await apiDelete(`/api/logs/requests/${encodeURIComponent(reqId)}/tags/${encodeURIComponent(tag)}`);
      if (!this.allTags.includes(tag) && add) {
        this.allTags = [...this.allTags, tag];
        this.catalog = { ...this.catalog, tags: this.allTags };
      }
      await this._openDetail(reqId);
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật tag thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private _renderSubtitle(): string {
    if (this.viewMode === "requests") {
      return `Tổng ${formatNumber(this.total)} dòng · Cache ${formatPct(this.summary.cache_hit_pct ?? 0)} · Chi phí ${formatVnd(this.summary.total_cost_vnd ?? 0)}`;
    }
    if (this.viewMode === "turns") {
      return `Tổng ${formatNumber(this.total)} lượt · Cache TB ${formatPct(this.summary.avg_cache_pct ?? 0)} · TB ${formatVnd(this.summary.avg_cost_per_turn_vnd ?? 0)}/lượt`;
    }
    if (this.viewMode === "sessions") {
      return `Tổng ${formatNumber(this.total)} session · Cache TB ${formatPct(this.summary.avg_cache_pct ?? 0)} · TB ${formatVnd(this.summary.avg_cost_per_session_vnd ?? 0)}/session`;
    }
    if (this.viewMode === "diagnostics") {
      return `Tổng ${formatNumber(this.total)} sự kiện chẩn đoán Wire / Bridge / Routing`;
    }
    return `Tổng ${formatNumber(this.total)} sự kiện hệ thống`;
  }

  render() {
    const activeColSortKey = Object.entries(COL_TO_SORT_KEY).find(([, s]) => s === this.filter.sortBy)?.[0] ?? "timestamp";
    const shownCount = this.viewMode === "requests"
      ? this.requests.length
      : this.viewMode === "turns"
        ? this.turns.length
        : this.sessions.length;
    const isReqFamily = this._isRequestFamily(this.viewMode);

    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Nhật ký (Logs)</h1>
          <p class="nh-page-subtitle">${this._renderSubtitle()}</p>
        </div>
        <div class="nh-toolbar">
          <nh-segmented
            size="sm"
            label="Chế độ xem logs"
            .options=${[
              { value: "requests", label: "Theo Request" },
              { value: "turns", label: "Theo Lượt prompt" },
              { value: "sessions", label: "Theo Session" },
              { value: "diagnostics", label: "Chẩn đoán" },
              { value: "system", label: "Hệ thống" },
            ]}
            .value=${this.viewMode}
            @nh-change=${(e: CustomEvent<{ value: string }>) => this._switchView(e.detail.value as LogViewMode)}
          ></nh-segmented>
          ${isReqFamily
            ? html`<button
                type="button"
                class=${`nh-logs-live-btn${this.livePaused ? " nh-logs-live-btn--paused" : ""}`}
                aria-pressed=${this.livePaused ? "true" : "false"}
                @click=${() => {
                  this.livePaused = !this.livePaused;
                  if (!this.livePaused && this.newRowsCount > 0) {
                    this.page = 1;
                    this.newRowsCount = 0;
                    void this._load(false);
                  }
                }}
              >
                <span aria-hidden="true">${this.livePaused ? icons.play(12) : icons.pause(12)}</span>
                <span>${this.livePaused ? `Tạm dừng${this.newRowsCount > 0 ? ` (+${this.newRowsCount})` : ""}` : "LIVE"}</span>
              </button>`
            : nothing}
          ${renderExportDropdown({ viewMode: this.viewMode, params: this._activeParams(), total: this.total })}
        </div>
      </div>

      ${isReqFamily
        ? html`<nh-logs-filter-bar
            .filter=${this.filter}
            .facets=${this.facets}
            .catalog=${(() => {
              const scopedIds = getUserClientIds();
              return scopedIds === null
                ? this.catalog
                : { ...this.catalog, clients: this.catalog.clients.filter((c) => scopedIds.includes(c.value)) };
            })()}
            view-mode=${this.viewMode as "requests" | "turns" | "sessions"}
            shown-count=${shownCount}
            total-count=${this.total}
            @nh-logs-filter-change=${(e: CustomEvent<{ filter: LogsFilterState }>) => this._onFilterChange(e.detail.filter)}
            @nh-logs-filter-reset=${(e: CustomEvent<{ filter: LogsFilterState }>) => this._onFilterReset(e.detail.filter)}
          ></nh-logs-filter-bar>`
        : nothing}

      <div class="nh-logs-stage">
        ${this.refreshing ? html`<div class="nh-logs-busy-bar" role="status" aria-label="Đang cập nhật nhật ký"></div>` : nothing}
        ${isReqFamily && this.loading ? html`<nh-loading variant="skeleton" preset="table-row" rows="5"></nh-loading>` : nothing}
        ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${!this.loading && this.viewMode === "requests"
        ? (this.requests.length === 0
            ? html`<nh-empty-state heading="Chưa có request nào khớp bộ lọc" description="Thử nới lỏng điều kiện lọc hoặc gửi request qua gateway."></nh-empty-state>`
            : html`<div class="nh-card nh-logs-table-card">
                <nh-table
                  class="nh-logs-table"
                  caption="Nhật ký theo từng Request"
                  compact
                  clickable
                  sticky-first-col
                  .rowKey=${"request_id"}
                  .rowClass=${(r: LogRequestItem) => (r.outcome_category === "final_error" ? "nh-table__row--error" : "")}
                  sort-key=${activeColSortKey}
                  sort-direction=${this.filter.sortDir}
                  @nh-sort-change=${(e: CustomEvent<{ key: string; direction: "asc" | "desc" }>) => {
                    const apiKey = COL_TO_SORT_KEY[e.detail.key] || "timestamp";
                    this._onFilterChange({ ...this.filter, sortBy: apiKey, sortDir: e.detail.direction });
                  }}
                  .columns=${[
                    {
                      key: "timestamp",
                      label: "Thời gian",
                      rowHeader: true,
                      sortable: true,
                      render: (r: LogRequestItem) => html`<span class="nh-ts-inline" title=${formatDateTime(r.timestamp)}>${formatCompactDateTime(r.timestamp)}</span>`,
                    },
                    {
                      key: "request_type",
                      label: "Loại",
                      render: (r: LogRequestItem) => html`<button
                        type="button"
                        class="nh-logs-clickable-cell"
                        title=${`Lọc theo loại ${r.request_type}`}
                        @click=${(e: Event) => { e.stopPropagation(); this._applyQuickFilter({ requestType: r.request_type }, `Loại ${r.request_type}`); }}
                      ><nh-badge size="xs" variant=${chainVariantForType(r.request_type)} label=${chainLabelForType(r.request_type)}></nh-badge></button>`,
                    },
                    {
                      key: "client_label",
                      label: "Client",
                      render: (r: LogRequestItem) => {
                        const full = r.client_label || r.client_id;
                        const sessShort = shortSessionId(r.session_id);
                        return html`<span class="nh-logs-client-inline">
                          <button
                            type="button"
                            class="nh-logs-clickable-cell"
                            title=${`Lọc theo Client ${full}`}
                            @click=${(e: Event) => { e.stopPropagation(); this._applyQuickFilter({ clientId: r.client_id }, `Client ${full}`); }}
                          ><nh-badge size="xs" variant="info" label=${truncateMiddle(full, 12, 6, 4)}></nh-badge></button>
                          ${sessShort
                            ? html`<button
                                type="button"
                                class="nh-sess-chip"
                                title=${`Lọc theo Session: ${r.session_id}`}
                                @click=${(e: Event) => { e.stopPropagation(); this._applyQuickFilter({ sessionId: r.session_id }, `Session ${sessShort}`); }}
                              >#${sessShort}</button>`
                            : nothing}
                        </span>`;
                      },
                    },
                    {
                      key: "model_id",
                      label: "Model",
                      render: (r: LogRequestItem) => r.model_id
                        ? html`<button
                            type="button"
                            class="nh-logs-clickable-cell"
                            title=${`Lọc theo Model ${r.model_id}`}
                            @click=${(e: Event) => { e.stopPropagation(); this._applyQuickFilter({ modelId: r.model_id }, `Model ${r.model_id}`); }}
                          ><code class="nh-logs-model" title=${r.model_id}>${r.model_id}</code></button>`
                        : html`<code class="nh-logs-model">—</code>`,
                    },
                    {
                      key: "protocol",
                      label: "Giao thức",
                      render: (r: LogRequestItem) => {
                        const pb = formatBridgeBadge(r.src_proto, r.protocol);
                        return pb
                          ? html`<span title=${pb.title}><nh-badge size="xs" variant=${pb.bridged ? "info" : "neutral"} label=${pb.label}></nh-badge></span>`
                          : html`<span class="nh-kpi-sub">—</span>`;
                      },
                    },
                    {
                      key: "path",
                      label: "Đường đi / Nguồn lỗi",
                      sortable: true,
                      render: (r: LogRequestItem) => {
                        const st = formatErrorStageBadge(r);
                        return html`<span class="nh-logs-path-inline">
                          <nh-path-cell
                            .hops=${parseHops(r.path_summary, r.outcome_category === "final_error")}
                            ?gate-blocked=${r.outcome_category === "gate_blocked_all"}
                            ?final-error=${r.outcome_category === "final_error"}
                            error-snippet=${r.final_error_message || ""}
                            @nh-hop-click=${(e: CustomEvent<{ legId: string }>) => this._applyQuickFilter({ legId: e.detail.legId }, `Leg ${e.detail.legId}`)}
                          ></nh-path-cell>
                          ${renderLimitPill(r.limit_usage)}
                          ${st ? html`<button type="button" class="nh-logs-clickable-cell" title=${st.title} @click=${(e: Event) => {
                            e.stopPropagation();
                            if (r.final_error_class) this._applyQuickFilter({ errorClass: r.final_error_class }, `Lớp lỗi ${r.final_error_class}`);
                            else if (r.outcome_category) this._applyQuickFilter({ outcomes: [r.outcome_category] }, st.label);
                          }}><nh-badge size="xs" variant=${st.variant} label=${st.label}></nh-badge></button>` : nothing}
                          ${(r.drift_count ?? 0) > 0 ? html`<button type="button" class="nh-logs-clickable-cell" title="Lọc các request có Wire Drift" @click=${(e: Event) => { e.stopPropagation(); this._applyQuickFilter({ hasDrift: true }, "Có Wire Drift"); }}><nh-badge size="xs" variant="warning" label=${`⚠ Wire (${r.drift_count})`}></nh-badge></button>` : nothing}
                        </span>`;
                      },
                    },
                    {
                      key: "tokens",
                      label: "Tokens / Cache",
                      numeric: true,
                      sortable: true,
                      render: (r: LogRequestItem) => {
                        const tb = formatTokenBreakdown(r.input_tokens, r.output_tokens, r.cached_tokens, r.cache_pct);
                        return html`<span class="nh-tok-cell" title=${tb.title}><span class="nh-tok-in">In ${tb.inputText}</span> <span class="nh-tok-sep">|</span> <span class="nh-tok-out">Out ${tb.outputText}</span> <span class="nh-tok-sep">|</span> <span class=${`nh-tok-cache${tb.hasCache ? " nh-tok-cache--hit" : ""}`}>Cache ${tb.cacheText} <span class="nh-tok-sep">|</span> ${tb.pctText}</span></span>`;
                      },
                    },
                    {
                      key: "latency_ms",
                      label: "Độ trễ",
                      numeric: true,
                      sortable: true,
                      render: (r: LogRequestItem) => html`<span title=${`${formatNumber(r.latency_ms)} ms`}>${formatDurationCompact(r.latency_ms)}</span>`,
                    },
                    { key: "cost_vnd", label: "Chi phí", numeric: true, sortable: true, render: (r: LogRequestItem) => formatVnd(r.cost_vnd) },
                    {
                      key: "tags",
                      label: "Tags",
                      render: (r: LogRequestItem) => html`<span class="nh-logs-tags-inline">${(r.tags ?? []).map((t) => html`<nh-tag-chip mode="chip" label=${t.tag} @nh-tag-click=${(e: CustomEvent<{ tag: string }>) => this._applyQuickFilter({ tag: e.detail.tag }, `Tag #${e.detail.tag}`)}></nh-tag-chip>`)}</span>`,
                    },
                  ]}
                  .rows=${this.requests}
                  @nh-row-click=${(e: CustomEvent<{ row: LogRequestItem }>) => void this._openDetail(e.detail.row.request_id)}
                ></nh-table>
              </div>`)
        : nothing}

      ${!this.loading && this.viewMode === "turns"
        ? html`<div class="nh-stack">
            <div class="nh-logs-turns-bar">
              <span class="nh-kpi-sub">Sắp xếp lượt</span>
              <nh-select
                size="sm"
                aria-label="Sắp xếp lượt prompt"
                .options=${TURN_SORT_OPTIONS}
                .value=${`${this.filter.sortBy}:${this.filter.sortDir}`}
                @nh-change=${(e: CustomEvent<{ value: string }>) => {
                  const [sb, sd] = e.detail.value.split(":");
                  this._onFilterChange({ ...this.filter, sortBy: sb || "timestamp", sortDir: sd === "asc" ? "asc" : "desc" });
                }}
              ></nh-select>
            </div>
            ${this.turns.length === 0
              ? html`<nh-empty-state heading="Chưa có Lượt prompt nào" description="Mỗi nhóm session + turn_id sẽ được gộp thành một hàng."></nh-empty-state>`
              : html`<div class="nh-logs-dense-card">
                  <div class="nh-logs-list-scroll">
                    <div class="nh-logs-dense-list">
                      ${this.turns.map((t) => {
                        const key = `${t.session_id}::${t.turn_id}`;
                        const ch = this.turnChildren[key];
                        const turnErr = formatTurnErrorStageBadge(t);
                        return html`<nh-turn-row
                          session-id=${t.session_id}
                          turn-id=${t.turn_id}
                          turn-label=${truncateMiddle(t.turn_id, 14, 6, 5)}
                          time-text=${formatCompactShortDateTime(t.started_at)}
                          time-title=${formatDateTime(t.started_at)}
                          client-name=${truncateMiddle(t.client_label || t.client_id, 12, 6, 4)}
                          .requestTypes=${t.request_types ?? []}
                          .limitUsage=${t.limit_usage ?? []}
                          src-proto=${t.src_proto ?? ""}
                          protocol=${t.protocol ?? ""}
                          request-count=${t.request_count}
                          input-tokens=${t.input_tokens ?? 0}
                          output-tokens=${t.output_tokens ?? 0}
                          cached-tokens=${t.cached_tokens ?? 0}
                          cost-vnd=${t.cost_vnd ?? 0}
                          total-tokens=${t.total_tokens ?? (t.input_tokens + t.output_tokens)}
                          latency-ms=${Math.round(t.latency_ms ?? 0)}
                          cache-pct=${t.cache_pct ?? 0}
                          drift-count=${t.drift_count ?? 0}
                          error-stage-label=${turnErr?.label ?? ""}
                          error-stage-variant=${turnErr?.variant ?? "error"}
                          error-stage-title=${turnErr?.title ?? ""}
                          status=${t.turn_status === "error" ? "error" : t.recovered_count > 0 ? "recovered" : "ok"}
                          .tags=${(t.tags ?? []).map((x) => x.tag)}
                          .requests=${ch?.items ?? []}
                          total-child-count=${ch?.total ?? t.request_count}
                          ?expanded=${Boolean(this.expandedTurns[key])}
                          ?loading=${Boolean(ch?.loading || (this.expandedTurns[key] && !ch))}
                          @nh-turn-toggle=${(e: CustomEvent<{ expanded: boolean }>) => {
                            this.expandedTurns = { ...this.expandedTurns, [key]: e.detail.expanded };
                            if (e.detail.expanded && !ch) void this._loadTurnChildren(t.session_id, t.turn_id, 0);
                          }}
                          @nh-turn-load-more=${(e: CustomEvent<{ offset: number }>) => void this._loadTurnChildren(t.session_id, t.turn_id, e.detail.offset)}
                          @nh-turn-request-select=${(e: CustomEvent<{ requestId: string }>) => void this._openDetail(e.detail.requestId)}
                          @nh-turn-id-copy=${(e: CustomEvent<{ turnId: string }>) => pushToast({ variant: "success", title: "Đã sao chép Turn ID", description: e.detail.turnId })}
                          @nh-turn-session-click=${(e: CustomEvent<{ sessionId: string }>) => this._applyQuickFilter({ sessionId: e.detail.sessionId }, `Session ${shortSessionId(e.detail.sessionId)}`)}
                          @nh-tag-click=${(e: CustomEvent<{ tag: string }>) => this._applyQuickFilter({ tag: e.detail.tag }, `Tag #${e.detail.tag}`)}
                          @nh-hop-click=${(e: CustomEvent<{ legId: string }>) => this._applyQuickFilter({ legId: e.detail.legId }, `Leg ${e.detail.legId}`)}
                        ></nh-turn-row>`;
                      })}
                    </div>
                  </div>
                </div>`}
          </div>`
        : nothing}

      ${!this.loading && this.viewMode === "sessions"
        ? renderSessionsView({
            sessions: this.sessions,
            sortBy: this.filter.sortBy,
            sortDir: this.filter.sortDir,
            expandedSessions: this.expandedSessions,
            sessionTurns: this.sessionTurns,
            expandedTurns: this.expandedTurns,
            turnChildren: this.turnChildren,
            copiedSessionId: this.copiedSessionId,
            onSortChange: (sortBy, sortDir) => this._onFilterChange({ ...this.filter, sortBy, sortDir }),
            onToggleSession: (sid, expanded) => {
              this.expandedSessions = { ...this.expandedSessions, [sid]: expanded };
              if (expanded && !this.sessionTurns[sid]) void this._loadSessionTurns(sid, 0);
            },
            onLoadMoreSessionTurns: (sid, offset) => void this._loadSessionTurns(sid, offset),
            onCopySessionId: (sid) => void this._copySessionId(sid),
            onFilterSessionRequests: (sid) => {
              this.viewMode = "requests";
              this._sanitizeSortForView("requests");
              this._applyQuickFilter({ sessionId: sid }, `Session ${shortSessionId(sid)}`);
            },
            onToggleTurn: (sid, tid, expanded) => {
              const key = `${sid}::${tid}`;
              this.expandedTurns = { ...this.expandedTurns, [key]: expanded };
              if (expanded && !this.turnChildren[key]) void this._loadTurnChildren(sid, tid, 0);
            },
            onLoadMoreTurnRequests: (sid, tid, offset) => void this._loadTurnChildren(sid, tid, offset),
            onSelectRequest: (reqId) => void this._openDetail(reqId),
            onCopyTurnId: (turnId) => pushToast({ variant: "success", title: "Đã sao chép Turn ID", description: turnId }),
            onTagClick: (tag) => this._applyQuickFilter({ tag }, `Tag #${tag}`),
            onHopClick: (legId) => this._applyQuickFilter({ legId }, `Leg ${legId}`),
          })
        : nothing}

      ${this.viewMode === "diagnostics"
        ? renderDiagnosticsView({
            filter: this.diagFilter,
            items: this.diagEvents,
            loading: this.loading,
            onPatch: (p) => { this.diagFilter = { ...this.diagFilter, ...p }; this.page = 1; this._persistState(); void this._load(true); },
            onReset: () => { this.diagFilter = { ...EMPTY_DIAG_FILTER }; this.page = 1; this._persistState(); void this._load(true); },
            onOpenRequest: (reqId) => void this._openDetail(reqId),
          })
        : nothing}

      ${this.viewMode === "system"
        ? renderSystemView({
            filter: this.sysFilter,
            items: this.sysEvents,
            loading: this.loading,
            onPatch: (p) => { this.sysFilter = { ...this.sysFilter, ...p }; this.page = 1; this._persistState(); void this._load(true); },
            onReset: () => { this.sysFilter = { ...EMPTY_SYS_FILTER }; this.page = 1; this._persistState(); void this._load(true); },
          })
        : nothing}
      </div>

      <nh-pagination
        page=${this.page}
        page-size=${this.pageSize}
        total=${this.total}
        new-rows-count=${this.newRowsCount}
        @nh-page-change=${(e: CustomEvent<{ page: number }>) => { this.page = e.detail.page; void this._load(true, { pageFlip: true }); }}
        @nh-page-size-change=${(e: CustomEvent<{ pageSize: number }>) => { this.pageSize = e.detail.pageSize; this.page = 1; this._persistState(false); void this._load(true); }}
        @nh-page-jump-new=${() => { this.page = 1; this.newRowsCount = 0; this.livePaused = false; void this._load(true); }}
      ></nh-pagination>

      <nh-dialog
        id="logs-detail-dlg"
        size="wide"
        closedby="any"
        heading=${this.detail ? `Chi tiết Request ${this.detail.request_id}` : "Chi tiết Request"}
        .headerActions=${this.detail
          ? html`<button
              type="button"
              class=${`nh-copy-id-btn${this.copiedReqId === this.detail.request_id ? " nh-copy-id-btn--copied" : ""}`}
              title=${`Copy Request ID: ${this.detail.request_id}`}
              aria-label=${`Copy Request ID ${this.detail.request_id}`}
              @click=${() => this.detail && void this._copyRequestId(this.detail.request_id)}
            >
              <span aria-hidden="true">${this.copiedReqId === this.detail.request_id ? icons.check(13) : icons.copy(13)}</span>
              <span>${this.copiedReqId === this.detail.request_id ? "Đã copy" : "Copy ID"}</span>
            </button>`
          : null}
        .body=${this.detail
          ? renderDetailDialogBody({
              detail: this.detail,
              diagnostics: this.diagnostics,
              allTags: this.allTags,
              onToggleTag: (id, tag, add) => void this._toggleTag(id, tag, add),
              onQuickFilter: (patch, desc) => this._applyQuickFilter(patch, desc),
              onOpenLegInStudio: (legId) => {
                this.querySelector<NhDialog>("#logs-detail-dlg")?.close();
                navigateTo({ tab: "studio", legId });
              },
            })
          : nothing}
        .footer=${html`<nh-button variant="secondary" label="Đóng" @nh-click=${() => this.querySelector<NhDialog>("#logs-detail-dlg")?.close()}></nh-button>`}
      ></nh-dialog>
    </div>`;
  }
}
