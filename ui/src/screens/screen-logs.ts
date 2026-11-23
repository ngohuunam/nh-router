import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiDelete, apiDownloadUrl, apiGet, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import "../components/common/dialog";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/loading";
import "../components/common/quick-filter";
import "../components/common/segmented";
import "../components/common/select";
import "../components/common/table";
import "../components/logs/attempt-list";
import type { NhAttemptItem } from "../components/logs/attempt-list";
import "../components/logs/pagination";
import "../components/logs/path-cell";
import type { NhPathHop } from "../components/logs/path-cell";
import "../components/logs/tag-chip";
import "../components/logs/turn-row";
import type { NhTurnChildRequest } from "../components/logs/turn-row";
import { calcCachePct, formatNumber, formatPct, formatTime, formatTokens, formatVnd } from "../lib/format-vi";
import { icons } from "../lib/icons";
import { navigateTo, pushToast } from "../lib/toast-bus";

interface LogRequestItem {
  request_id: string;
  session_id: string;
  turn_id: string;
  timestamp: number;
  client_id: string;
  client_label: string;
  request_type: string;
  model_id: string;
  path_summary: string;
  outcome_category: string;
  status_code: number;
  latency_ms: number;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_vnd: number;
  cache_pct: number | null;
  final_error_message: string;
  route_reason?: string;
  tags?: Array<{ tag: string }>;
  attempts?: Array<{ attempt_no: number; leg_id: string; provider_id?: string; model_id?: string; key_masked?: string; status_code?: number; attempt_kind?: string; latency_ms?: number; script_action?: string; gate_reason?: string; error_message?: string }>;
}

interface LogTurnItem {
  session_id: string;
  turn_id: string;
  started_at: number;
  client_id: string;
  client_label: string;
  request_count: number;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  total_tokens?: number;
  latency_ms?: number;
  cost_vnd: number;
  cache_pct: number | null;
  turn_status: "ok" | "error";
  recovered_count: number;
  tags?: Array<{ tag: string }>;
}

function parseHops(summary: string, finalErr: boolean): NhPathHop[] {
  const parts = (summary || "").split("->").map((s) => s.trim()).filter(Boolean);
  return parts.map((legId, idx) => ({
    legId,
    status: finalErr || idx < parts.length - 1 ? "error" : "ok",
  }));
}

@customElement("nh-screen-logs")
export class NhScreenLogs extends LitElement {
  @property({ type: String }) initialLegId = "";
  @property({ type: String }) initialFilter = "";
  @property({ type: Number }) refreshTick = 0;

  @state() private viewMode: "requests" | "turns" = "requests";
  @state() private q = "";
  @state() private outcome = "";
  @state() private legId = "";
  @state() private cacheStatus = "";
  @state() private requestType = "";
  @state() private page = 1;
  @state() private pageSize = 50;
  @state() private total = 0;
  @state() private summary: Record<string, number> = {};
  @state() private requests: LogRequestItem[] = [];
  @state() private turns: LogTurnItem[] = [];
  @state() private allTags: string[] = [];
  @state() private loading = true;
  @state() private error = "";
  @state() private newRowsCount = 0;
  @state() private detail: LogRequestItem | null = null;
  @state() private turnChildren: Record<string, { items: NhTurnChildRequest[]; total: number; loading: boolean }> = {};

  protected createRenderRoot() { return this; }

  connectedCallback() {
    super.connectedCallback();
    if (this.initialLegId) this.legId = this.initialLegId;
    if (this.initialFilter) this.outcome = this.initialFilter;
    window.addEventListener("nh-sse-event", this._onSse);
    void this._load(true);
    void apiGet<{ tags: Array<{ tag: string }> }>("/api/logs/tags").then((r) => { this.allTags = (r.tags ?? []).map((t) => t.tag); }).catch(() => undefined);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener("nh-sse-event", this._onSse);
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) void this._load(false);
  }

  private _onSse = (e: Event) => {
    if ((e as CustomEvent<{ ev: string }>).detail?.ev === "request_logged") {
      if (this.page === 1) void this._load(false);
      else this.newRowsCount += 1;
    }
  };

  private _filterParams(): Record<string, string> {
    return {
      q: this.q.trim(),
      outcome: this.outcome,
      leg_id: this.legId.trim(),
      cache_status: this.cacheStatus,
      request_type: this.requestType,
    };
  }

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      const qs = new URLSearchParams({ page: String(this.page), page_size: String(this.pageSize) });
      for (const [k, v] of Object.entries(this._filterParams())) if (v) qs.set(k, v);
      const endpoint = this.viewMode === "requests" ? `/api/logs/requests?${qs}` : `/api/logs/turns?${qs}`;
      const res = await apiGet<{ total: number; summary: Record<string, number>; items: unknown[] }>(endpoint);
      this.total = res.total ?? 0;
      this.summary = res.summary ?? {};
      if (this.viewMode === "requests") this.requests = (res.items ?? []) as LogRequestItem[];
      else this.turns = (res.items ?? []) as LogTurnItem[];
      this.newRowsCount = 0;
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      this.loading = false;
    }
  }

  private async _openDetail(requestId: string): Promise<void> {
    try {
      this.detail = await apiGet<LogRequestItem>(`/api/logs/requests/${encodeURIComponent(requestId)}`);
      const dlg = this.querySelector<NhDialog>("#logs-detail-dlg");
      if (dlg) { if (dlg.hasUpdated) dlg.show(); else void dlg.updateComplete.then(() => dlg.show()); }
    } catch (err) {
      pushToast({ variant: "error", title: "Không đọc được chi tiết", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _loadTurnChildren(sessionId: string, turnId: string, offset = 0): Promise<void> {
    const key = `${sessionId}::${turnId}`;
    const prev = this.turnChildren[key]?.items ?? [];
    this.turnChildren = { ...this.turnChildren, [key]: { items: prev, total: this.turnChildren[key]?.total ?? 0, loading: true } };
    try {
      const res = await apiGet<{ items: LogRequestItem[]; turn_totals?: { cnt?: number } }>(
        `/api/logs/turns/${encodeURIComponent(sessionId)}/${encodeURIComponent(turnId)}/requests?offset=${offset}&limit=10`,
      );
      const mapped: NhTurnChildRequest[] = (res.items ?? []).map((r) => ({
        id: r.request_id,
        timeText: formatTime(r.timestamp),
        requestType: r.request_type,
        modelId: r.model_id,
        pathHops: parseHops(r.path_summary, r.outcome_category === "final_error"),
        finalError: r.outcome_category === "final_error",
        errorSnippet: r.final_error_message,
        latencyMs: r.latency_ms,
        totalTokens: r.total_tokens,
        cachePct: r.cache_pct ?? calcCachePct(r.input_tokens, r.cached_tokens) ?? 0,
        status: (r.outcome_category === "final_error" ? "error" : r.outcome_category === "recovered" ? "recovered" : r.outcome_category === "gate_blocked_all" ? "gate_blocked" : "ok"),
      }));
      this.turnChildren = {
        ...this.turnChildren,
        [key]: { items: offset === 0 ? mapped : [...prev, ...mapped], total: res.turn_totals?.cnt ?? mapped.length, loading: false },
      };
    } catch {
      this.turnChildren = { ...this.turnChildren, [key]: { items: prev, total: prev.length, loading: false } };
    }
  }

  private async _toggleTag(reqId: string, tag: string, add: boolean): Promise<void> {
    try {
      if (add) await apiPost(`/api/logs/requests/${encodeURIComponent(reqId)}/tags`, { tag });
      else await apiDelete(`/api/logs/requests/${encodeURIComponent(reqId)}/tags/${encodeURIComponent(tag)}`);
      if (!this.allTags.includes(tag) && add) this.allTags = [...this.allTags, tag];
      await this._openDetail(reqId);
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật tag thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  render() {
    const csvUrl = apiDownloadUrl("/api/logs/export", { ...this._filterParams(), format: "csv", view: this.viewMode });
    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Nhật ký (Logs)</h1>
          <p class="nh-page-subtitle">${this.viewMode === "requests"
            ? `Tổng ${formatNumber(this.total)} dòng · Cache ${formatPct(this.summary.cache_hit_pct ?? 0)} · Chi phí ${formatVnd(this.summary.total_cost_vnd ?? 0)}`
            : `Tổng ${formatNumber(this.total)} lượt · Cache TB ${formatPct(this.summary.avg_cache_pct ?? 0)} · TB ${formatVnd(this.summary.avg_cost_per_turn_vnd ?? 0)}/lượt`}</p>
        </div>
        <div class="nh-toolbar">
          <nh-segmented
            size="sm"
            label="Chế độ xem logs"
            .options=${[{ value: "requests", label: "Theo Request" }, { value: "turns", label: "Theo Lượt prompt" }]}
            .value=${this.viewMode}
            @nh-change=${(e: CustomEvent<{ value: string }>) => { this.viewMode = e.detail.value as "requests" | "turns"; this.page = 1; void this._load(true); }}
          ></nh-segmented>
          <a class="nh-nav-tab" style="border:1px solid var(--border);display:inline-flex;align-items:center;gap:0.25rem;text-decoration:none;" href=${csvUrl} download="nh-router-logs.csv">${icons.download(13)} CSV</a>
        </div>
      </div>

      <nh-quick-filter
        placeholder="Tìm request_id, session, prompt hoặc leg..."
        .query=${this.q}
        .activeChip=${this.outcome || "all"}
        .chips=${[{ value: "all", label: "Tất cả" }, { value: "200", label: "Thành công" }, { value: "recovered", label: "Đã cứu" }, { value: "final_error", label: "Lỗi cuối" }, { value: "gate_blocked_only", label: "Cổng chặn" }]}
        shown-count=${this.viewMode === "requests" ? this.requests.length : this.turns.length}
        total-count=${this.total}
        unit="dòng"
        @nh-filter-change=${(e: CustomEvent<{ query: string; chip: string }>) => {
          this.q = e.detail.query;
          this.outcome = e.detail.chip === "all" ? "" : e.detail.chip;
          this.page = 1;
          void this._load(true);
        }}
        @nh-filter-reset=${() => { this.q = ""; this.outcome = ""; this.legId = ""; this.cacheStatus = ""; this.requestType = ""; this.page = 1; void this._load(true); }}
      ></nh-quick-filter>

      <nh-collapsible
        variant="details"
        heading="Bộ lọc nâng cao"
        .body=${html`<div class="nh-grid-4">
          <nh-form-field label="Lọc theo Leg ID" placeholder="vd: A-1" .value=${this.legId} @nh-change=${(e: CustomEvent) => { this.legId = e.detail.value; this.page = 1; void this._load(true); }}></nh-form-field>
          <nh-select label="Trạng thái Cache" empty-label="— Tất cả —" .options=${[{ value: "hit", label: "Cache Hit (>0)" }, { value: "miss", label: "Cache Miss (=0)" }]} .value=${this.cacheStatus} @nh-change=${(e: CustomEvent) => { this.cacheStatus = e.detail.value; this.page = 1; void this._load(true); }}></nh-select>
          <nh-select label="Loại request" empty-label="— Tất cả —" .options=${["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"].map((x) => ({ value: x, label: x }))} .value=${this.requestType} @nh-change=${(e: CustomEvent) => { this.requestType = e.detail.value; this.page = 1; void this._load(true); }}></nh-select>
        </div>`}
      ></nh-collapsible>

      ${this.loading ? html`<nh-loading variant="skeleton" preset="table-row" rows="5" delay-ms="0"></nh-loading>` : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${!this.loading && this.viewMode === "requests"
        ? (this.requests.length === 0
            ? html`<nh-empty-state heading="Chưa có request nào khớp bộ lọc" description="Thử nới lỏng điều kiện lọc hoặc gửi request qua gateway."></nh-empty-state>`
            : html`<div class="nh-card">
                <nh-table
                  caption="Nhật ký theo từng Request"
                  clickable
                  .columns=${[
                    { key: "timestamp", label: "Thời gian", rowHeader: true, render: (r: LogRequestItem) => formatTime(r.timestamp) },
                    { key: "client_label", label: "Client", render: (r: LogRequestItem) => html`<nh-badge size="xs" variant="info" label=${r.client_label || r.client_id}></nh-badge>` },
                    { key: "model_id", label: "Model / Loại", render: (r: LogRequestItem) => html`<span style="font-size:0.75rem;">${r.model_id} · <nh-badge size="xs" variant="neutral" label=${r.request_type}></nh-badge></span>` },
                    { key: "path", label: "Đường đi", render: (r: LogRequestItem) => html`<nh-path-cell .hops=${parseHops(r.path_summary, r.outcome_category === "final_error")} ?gate-blocked=${r.outcome_category === "gate_blocked_all"} ?final-error=${r.outcome_category === "final_error"} error-snippet=${r.final_error_message || ""}></nh-path-cell>` },
                    { key: "tokens", label: "Tokens / Cache", numeric: true, render: (r: LogRequestItem) => `${formatTokens(r.total_tokens)} (${r.cache_pct ?? 0}%)` },
                    { key: "latency_ms", label: "Độ trễ", numeric: true, render: (r: LogRequestItem) => `${formatNumber(r.latency_ms)} ms` },
                    { key: "cost_vnd", label: "Chi phí", numeric: true, render: (r: LogRequestItem) => formatVnd(r.cost_vnd) },
                    { key: "tags", label: "Tags", render: (r: LogRequestItem) => html`${(r.tags ?? []).map((t) => html`<nh-tag-chip mode="chip" label=${t.tag}></nh-tag-chip>`)}` },
                  ]}
                  .rows=${this.requests}
                  @nh-row-click=${(e: CustomEvent<{ row: LogRequestItem }>) => void this._openDetail(e.detail.row.request_id)}
                ></nh-table>
              </div>`)
        : nothing}

      ${!this.loading && this.viewMode === "turns"
        ? (this.turns.length === 0
            ? html`<nh-empty-state heading="Chưa có Lượt prompt nào" description="Mỗi nhóm session + turn_id sẽ được gộp thành một hàng." ></nh-empty-state>`
            : html`<div class="nh-stack">
                ${this.turns.map((t) => {
                  const key = `${t.session_id}::${t.turn_id}`;
                  const ch = this.turnChildren[key];
                  return html`<nh-turn-row
                    session-id=${t.session_id}
                    turn-id=${t.turn_id}
                    turn-label=${`${t.turn_id} (${formatTime(t.started_at)})`}
                    client-name=${t.client_label || t.client_id}
                    request-count=${t.request_count}
                    total-tokens=${t.total_tokens ?? (t.input_tokens + t.output_tokens)}
                    latency-ms=${Math.round(t.latency_ms ?? 0)}
                    cache-pct=${t.cache_pct ?? 0}
                    status=${t.turn_status === "error" ? "error" : t.recovered_count > 0 ? "recovered" : "ok"}
                    .tags=${(t.tags ?? []).map((x) => x.tag)}
                    .requests=${ch?.items ?? []}
                    total-child-count=${ch?.total ?? t.request_count}
                    ?loading=${Boolean(ch?.loading)}
                    @nh-turn-toggle=${(e: CustomEvent<{ expanded: boolean }>) => { if (e.detail.expanded && !ch) void this._loadTurnChildren(t.session_id, t.turn_id, 0); }}
                    @nh-turn-load-more=${(e: CustomEvent<{ offset: number }>) => void this._loadTurnChildren(t.session_id, t.turn_id, e.detail.offset)}
                    @nh-turn-request-select=${(e: CustomEvent<{ requestId: string }>) => void this._openDetail(e.detail.requestId)}
                  ></nh-turn-row>`;
                })}
              </div>`)
        : nothing}

      <nh-pagination
        page=${this.page}
        page-size=${this.pageSize}
        total=${this.total}
        new-rows-count=${this.newRowsCount}
        @nh-page-change=${(e: CustomEvent<{ page: number }>) => { this.page = e.detail.page; void this._load(true); }}
        @nh-page-size-change=${(e: CustomEvent<{ pageSize: number }>) => { this.pageSize = e.detail.pageSize; this.page = 1; void this._load(true); }}
        @nh-page-jump-new=${() => { this.page = 1; this.newRowsCount = 0; void this._load(true); }}
      ></nh-pagination>

      <nh-dialog
        id="logs-detail-dlg"
        size="wide"
        closedby="any"
        heading=${this.detail ? `Chi tiết Request ${this.detail.request_id}` : "Chi tiết Request"}
        .body=${this.detail
          ? html`<div class="nh-stack">
              <div class="nh-between">
                <span>${this.detail.client_label || this.detail.client_id} · <code>${this.detail.model_id}</code> · HTTP ${this.detail.status_code}</span>
                <span>${formatVnd(this.detail.cost_vnd)} · ${formatNumber(this.detail.latency_ms)} ms</span>
              </div>
              <nh-tag-chip
                mode="bar"
                .tags=${(this.detail.tags ?? []).map((t) => t.tag)}
                .availableTags=${this.allTags}
                @nh-tag-add=${(e: CustomEvent<{ tag: string }>) => this.detail && void this._toggleTag(this.detail.request_id, e.detail.tag, true)}
                @nh-tag-remove=${(e: CustomEvent<{ tag: string }>) => this.detail && void this._toggleTag(this.detail.request_id, e.detail.tag, false)}
              ></nh-tag-chip>
              <nh-attempt-list
                route-reason=${this.detail.route_reason || ""}
                .attempts=${(this.detail.attempts ?? []).map((a): NhAttemptItem => ({
                  attemptNo: a.attempt_no,
                  legId: a.leg_id,
                  providerName: a.provider_id,
                  modelId: a.model_id,
                  maskedKey: a.key_masked,
                  statusCode: a.status_code,
                  outcome: a.attempt_kind === "gate_blocked" ? "gate_blocked" : (a.status_code && a.status_code >= 400 ? "error" : "ok"),
                  latencyMs: a.latency_ms,
                  scriptAction: a.script_action,
                  gateReason: a.gate_reason,
                  errorMessage: a.error_message,
                }))}
                @nh-attempt-filter-leg=${(e: CustomEvent<{ legId: string }>) => {
                  this.legId = e.detail.legId;
                  this.page = 1;
                  this.querySelector<NhDialog>("#logs-detail-dlg")?.close();
                  void this._load(true);
                }}
                @nh-attempt-open-leg=${(e: CustomEvent<{ legId: string }>) => {
                  this.querySelector<NhDialog>("#logs-detail-dlg")?.close();
                  navigateTo({ tab: "studio", legId: e.detail.legId });
                }}
              ></nh-attempt-list>
            </div>`
          : nothing}
        .footer=${html`<nh-button variant="secondary" label="Đóng" @nh-click=${() => this.querySelector<NhDialog>("#logs-detail-dlg")?.close()}></nh-button>`}
      ></nh-dialog>
    </div>`;
  }
}
