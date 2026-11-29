import { LitElement, html, nothing, type PropertyValues, type TemplateResult } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiGet, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/empty-state";
import "../components/common/loading";
import "../components/common/note-box";
import "../components/common/segmented";
import "../components/dashboard/chart";
import type { NhChartPoint } from "../components/dashboard/chart";
import "../components/providers/quota-bar";
import {
  calcCachePct,
  chainLabelForType,
  chainVariantForType,
  formatBridgeBadge,
  formatDateHeader,
  formatDateTime,
  formatDurationCompact,
  formatNumber,
  formatPct,
  formatShortTime,
  formatTime,
  formatTokens,
  formatVnd,
  truncateMiddle,
} from "../lib/format-vi";
import { icons } from "../lib/icons";
import { renderLimitPill, shortSessionId, type LimitUsageEntry } from "../lib/limit-usage";
import { createReadyLatch, readScreenCache, writeScreenCache } from "../lib/screen-cache";
import { navigateTo, pushToast } from "../lib/toast-bus";
import {
  ALL_USERS_ID,
  EMPTY_SCOPE_CLIENT_ID,
  getActiveUserId,
  isWorkspaceLoaded,
  loadWorkspaceConfig,
  patchUserUiState,
  readUserUiState,
  resolveScopedClientIdParam,
} from "../lib/ui-state";

interface LiveRequestRow {
  request_id?: string;
  session_id?: string;
  turn_id?: string;
  timestamp?: number;
  client_id?: string;
  client_label?: string;
  path_summary?: string;
  request_type?: string;
  src_proto?: string;
  protocol?: string;
  outcome_category?: string;
  status_code?: number;
  cost_vnd?: number;
  latency_ms?: number;
  input_tokens?: number;
  cached_tokens?: number;
  output_tokens?: number;
  limit_usage?: LimitUsageEntry[];
}

interface LiveTurnRow {
  session_id?: string;
  turn_id?: string;
  started_at?: number;
  client_id?: string;
  client_label?: string;
  request_count?: number;
  total_tokens?: number;
  cost_vnd?: number;
  turn_status?: string;
  recovered_count?: number;
  limit_usage?: LimitUsageEntry[];
}

interface LiveSessionRow {
  session_id?: string;
  started_at?: number;
  last_at?: number;
  client_id?: string;
  client_label?: string;
  turn_count?: number;
  request_count?: number;
  total_tokens?: number;
  cost_vnd?: number;
  session_status?: string;
  recovered_count?: number;
  limit_usage?: LimitUsageEntry[];
}

interface DashboardMetrics {
  kpis: {
    cache_hit: { hit_rate_pct: number; cached_tokens: number; saved_vnd: number; total_requests: number; total_tokens: number; live_rpm: number; live_tpm: number };
    cost_today: { actual_cost_vnd: number; no_cache_cost_vnd: number; cost_per_1m_tokens_vnd: number; cost_per_req_vnd: number };
    errors_24h: { total_router_errors: number; errors_5xx: number; errors_timeout: number; client_4xx: number; errors_4xx?: number; gate_blocked?: number; error_rate_pct: number };
    cost_per_turn: { avg_cost_per_turn_vnd: number; total_turns: number; max_turn_cost_vnd: number };
  };
  token_summary?: { input: number; output: number; cache_read: number };
  live_activity?: { requests: LiveRequestRow[]; turns: LiveTurnRow[]; sessions?: LiveSessionRow[] };
  by_client?: Array<{ client_id: string; client_label: string; requests: number; cost_vnd: number; share_pct: number }>;
  by_type?: Array<{ request_type: string; requests: number; share_pct: number; success_rate_pct: number; cache_hit_pct: number | null }>;
  by_provider?: Array<{ id: string; name: string; status: string; billing_mode: string; cost_vnd: number; last_balance_vnd?: number | null; quota_limit?: number; quota_used_api?: number | null; plan_name?: string }>;
  top_legs?: Array<{ leg_id: string; requests: number; errors?: number; error_rate_pct: number; cache_hit_pct: number; cost_vnd: number }>;
  chart_series?: Array<{ bucket_ts: number; rpm: number; error_pct: number; errors_5xx: number; cache_hit_pct: number; input_tokens: number; cached_tokens: number; output_tokens: number }>;
  recent_versions?: Array<{ version: number; diff_summary: string; committed_by: string; committed_at: number }>;
}

interface AttentionItem {
  tone: "warning" | "error" | "info";
  text: string;
  content?: TemplateResult | null;
}

const WIN_OPTIONS = [
  { value: "3600", label: "1H" },
  { value: "86400", label: "24H" },
  { value: "604800", label: "7D" },
  { value: "2592000", label: "30D" },
];

@customElement("nh-screen-dashboard")
export class NhScreenDashboard extends LitElement {
  @property({ type: Number }) refreshTick = 0;

  @state() private windowSec = "86400";
  @state() private data: DashboardMetrics | null = null;
  @state() private loading = true;
  @state() private error = "";
  @state() private chartMode: "requests" | "tokens" = "requests";
  @state() private livePaused = false;
  @state() private pausedPending = 0;

  private _loadSeq = 0;
  private _ready = createReadyLatch();

  get whenReady(): Promise<void> {
    return this._ready.promise;
  }

  protected createRenderRoot() {
    return this;
  }

  private _hydrateFromUserState(): void {
    const saved = readUserUiState().dashboard;
    this.windowSec = saved?.windowSec && WIN_OPTIONS.some((o) => o.value === saved.windowSec) ? saved.windowSec : "86400";
    this.chartMode = saved?.chartMode === "tokens" ? "tokens" : "requests";
  }

  private _cacheKey(): string {
    return `dashboard:${getActiveUserId()}:${this.windowSec}`;
  }

  private _onUserChanged = (): void => {
    this._hydrateFromUserState();
    const cached = readScreenCache<DashboardMetrics>(this, this._cacheKey());
    if (cached) {
      this.data = cached;
      this.loading = false;
      void this._load(false);
    } else {
      void this._load(true);
    }
  };

  private _onWorkspaceUpdated = (): void => {
    if (getActiveUserId() !== ALL_USERS_ID) void this._load(false);
  };

  connectedCallback() {
    super.connectedCallback();
    this._hydrateFromUserState();
    window.addEventListener("nh-sse-event", this._onSse);
    window.addEventListener("nh-user-changed", this._onUserChanged);
    window.addEventListener("nh-workspace-updated", this._onWorkspaceUpdated);
    if (!isWorkspaceLoaded()) void loadWorkspaceConfig();
    const cached = readScreenCache<DashboardMetrics>(this, this._cacheKey());
    if (cached) {
      this.data = cached;
      this.loading = false;
      this._ready.resolve();
      void this._load(false);
    } else {
      void this._load(true);
    }
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._ready.resolve();
    window.removeEventListener("nh-sse-event", this._onSse);
    window.removeEventListener("nh-user-changed", this._onUserChanged);
    window.removeEventListener("nh-workspace-updated", this._onWorkspaceUpdated);
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) {
      void this._load(false);
    }
  }

  private _onSse = (e: Event) => {
    const det = (e as CustomEvent<{ ev: string }>).detail;
    if (det?.ev === "request_logged") {
      if (this.livePaused) {
        this.pausedPending += 1;
        return;
      }
      void this._load(false);
    } else if (det?.ev === "routing_committed" || det?.ev === "snapshot_reloaded") {
      void this._load(false);
    }
  };

  private async _load(showSkeleton: boolean): Promise<void> {
    const seq = ++this._loadSeq;
    if (showSkeleton) this.loading = true;
    this.error = "";
    const { activeUserId, effectiveClientId, emptyScope } = resolveScopedClientIdParam("");
    const clientParam = activeUserId !== ALL_USERS_ID
      ? `&client_id=${encodeURIComponent(emptyScope ? EMPTY_SCOPE_CLIENT_ID : effectiveClientId)}`
      : "";
    try {
      const res = await apiGet<DashboardMetrics>(`/api/dashboard/metrics?window_seconds=${this.windowSec}${clientParam}`);
      if (seq !== this._loadSeq) return;
      this.data = res;
      writeScreenCache(this, `dashboard:${activeUserId}:${this.windowSec}`, res);
    } catch (err) {
      if (seq !== this._loadSeq) return;
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      if (seq === this._loadSeq) {
        this.loading = false;
        this._ready.resolve();
      }
    }
  }

  private _formatTurnLabel(turnId: unknown): string {
    const raw = String(turnId || "").trim();
    if (!raw) return "Lượt —";
    if (raw.startsWith("single_req-")) {
      const suffix = raw.slice("single_req-".length);
      return `Lượt đơn #${suffix.slice(-6)}`;
    }
    if (raw.length > 14) return `Lượt ${raw.slice(0, 8)}…`;
    return `Lượt ${raw}`;
  }

  private _toChartSeries(): NhChartPoint[] {
    const raw = this.data?.chart_series ?? [];
    const bucketMins = Math.max(1, Number(this.windowSec) / 24 / 60);
    return raw.map((b) => ({
      ts: b.bucket_ts,
      label: formatShortTime(b.bucket_ts),
      requests: Math.round(b.rpm * bucketMins),
      errors: b.errors_5xx,
      cachePct: b.cache_hit_pct,
      p50Ms: 0,
      p95Ms: 0,
      inputTok: b.input_tokens,
      outputTok: b.output_tokens,
      cacheReadTok: b.cached_tokens,
    }));
  }

  private _renderAttention(d: DashboardMetrics): AttentionItem[] {
    const alerts: AttentionItem[] = [];
    if ((d.kpis.errors_24h.gate_blocked ?? 0) > 0) {
      alerts.push({
        tone: "warning",
        text: `${formatNumber(d.kpis.errors_24h.gate_blocked ?? 0)} request bị cổng năng lực chặn`,
        content: html`<div class="nh-row-wrap">
          <nh-button size="sm" variant="ghost" label="Xem log cổng chặn →" @nh-click=${() => navigateTo({ tab: "logs", logFilter: { outcome: "gate_blocked_only" } })}></nh-button>
          <nh-button size="sm" variant="ghost" label="Mở Studio" @nh-click=${() => navigateTo({ tab: "studio" })}></nh-button>
        </div>`,
      });
    }
    if ((d.kpis.errors_24h.total_router_errors ?? 0) > 0) {
      alerts.push({
        tone: "error",
        text: `${formatNumber(d.kpis.errors_24h.total_router_errors)} lỗi router (${formatPct(d.kpis.errors_24h.error_rate_pct)})`,
        content: html`<nh-button size="sm" variant="ghost" label="Xem log →" @nh-click=${() => navigateTo({ tab: "logs", logFilter: { outcome: "final_error" } })}></nh-button>`,
      });
    }
    const lowCacheLeg = (d.top_legs ?? []).find((lg) => lg.requests >= 5 && lg.cache_hit_pct < 40);
    if (lowCacheLeg) {
      alerts.push({
        tone: "info",
        text: `Cache hit leg ${lowCacheLeg.leg_id} thấp (${formatPct(lowCacheLeg.cache_hit_pct, 0)})`,
        content: html`<nh-button size="sm" variant="ghost" label="Xem log →" @nh-click=${() => navigateTo({ tab: "logs", legId: lowCacheLeg.leg_id })}></nh-button>`,
      });
    }
    for (const p of d.by_provider ?? []) {
      if (p.billing_mode === "topup" && typeof p.last_balance_vnd === "number" && p.last_balance_vnd < 100000) {
        alerts.push({
          tone: "warning",
          text: `Ví "${p.name}" sắp cạn (còn ${formatVnd(p.last_balance_vnd)})`,
          content: html`<nh-button size="sm" variant="ghost" label="Mở Providers →" @nh-click=${() => navigateTo({ tab: "providers" })}></nh-button>`,
        });
      }
      if (p.quota_limit && p.quota_used_api && p.quota_used_api / p.quota_limit >= 0.85) {
        alerts.push({
          tone: "warning",
          text: `Quota "${p.name}" đạt ${formatPct((p.quota_used_api / p.quota_limit) * 100, 0)}`,
          content: html`<nh-button size="sm" variant="ghost" label="Mở Providers →" @nh-click=${() => navigateTo({ tab: "providers" })}></nh-button>`,
        });
      }
    }
    const ver = d.recent_versions?.[0];
    if (ver) {
      alerts.push({
        tone: "info",
        text: `Cấu hình v${ver.version}: ${ver.diff_summary || "Đã cập nhật"}`,
        content: html`<div class="nh-row-wrap">
          <nh-button size="sm" variant="ghost" label="Mở Studio" @nh-click=${() => navigateTo({ tab: "studio" })}></nh-button>
          <nh-button size="sm" variant="ghost" label="Hoàn tác" @nh-click=${() => void this._undoLast()}></nh-button>
        </div>`,
      });
    }
    return alerts;
  }

  private _renderKpiRow(d: DashboardMetrics) {
    const k = d.kpis;
    const avgReqPerTurn = k.cost_per_turn.total_turns > 0
      ? formatNumber(k.cache_hit.total_requests / k.cost_per_turn.total_turns, 1)
      : "0";
    const err4xx = k.errors_24h.client_4xx ?? k.errors_24h.errors_4xx ?? 0;

    return html`<section class="nh-grid-4" aria-label="4 chỉ số chính">
      <div class="nh-card nh-kpi-card--cache">
        <span class="nh-kpi-label">CACHE HIT 24H</span>
        <span class="nh-kpi-value" style="color:var(--cache);">${formatPct(k.cache_hit.hit_rate_pct)}</span>
        <span class="nh-kpi-sub">cache đọc ${formatTokens(k.cache_hit.cached_tokens)} · tiết kiệm ${formatVnd(k.cache_hit.saved_vnd)}</span>
        <span class="nh-kpi-sub">${formatNumber(k.cache_hit.total_requests)} req · tokens ${formatTokens(k.cache_hit.total_tokens)} · live ${formatTokens(k.cache_hit.live_tpm)} TPM</span>
      </div>
      <div class="nh-card">
        <span class="nh-kpi-label">CHI PHÍ HÔM NAY (THỰC TRẢ)</span>
        <span class="nh-kpi-value">${formatVnd(k.cost_today.actual_cost_vnd)}</span>
        <span class="nh-kpi-sub">không cache: ${formatVnd(k.cost_today.no_cache_cost_vnd)}</span>
        <span class="nh-kpi-sub">≈${formatVnd(k.cost_today.cost_per_1m_tokens_vnd)}/1M tokens · ≈${formatVnd(k.cost_today.cost_per_req_vnd)}/req</span>
      </div>
      <div class="nh-card nh-kpi-card--error">
        <span class="nh-kpi-label">LỖI 24H</span>
        <span class="nh-kpi-value" style="color:var(--error-strong);">${formatNumber(k.errors_24h.total_router_errors)}</span>
        <span class="nh-kpi-sub">5xx ${formatNumber(k.errors_24h.errors_5xx)} · 4xx ${formatNumber(err4xx)} · timeout ${formatNumber(k.errors_24h.errors_timeout)}</span>
        <span class="nh-kpi-sub">cổng chặn ${formatNumber(k.errors_24h.gate_blocked ?? 0)} (không tính lỗi)</span>
      </div>
      <div class="nh-card">
        <span class="nh-kpi-label">CHI PHÍ / LƯỢT PROMPT</span>
        <span class="nh-kpi-value">${formatVnd(k.cost_per_turn.avg_cost_per_turn_vnd)}</span>
        <span class="nh-kpi-sub">${formatNumber(k.cost_per_turn.total_turns)} lượt · TB ${avgReqPerTurn} req/lượt</span>
        <span class="nh-kpi-sub">lượt đắt nhất ${formatVnd(k.cost_per_turn.max_turn_cost_vnd)}</span>
      </div>
    </section>`;
  }

  private _renderLiveActivity(d: DashboardMetrics) {
    const reqs = (d.live_activity?.requests ?? []).slice(0, 8);
    const turns = (d.live_activity?.turns ?? []).slice(0, 5);
    const sessions = (d.live_activity?.sessions ?? []).slice(0, 5);
    const liveBadgeLabel = this.livePaused
      ? (this.pausedPending > 0 ? `Đang tạm dừng — ${this.pausedPending} request mới` : "Đang tạm dừng")
      : "LIVE";

    return html`<section class="nh-card" aria-label="Hoạt động trực tiếp">
      <div class="nh-card__header">
        <div class="nh-row-wrap">
          <h2 class="nh-card__title">Hoạt động trực tiếp</h2>
          <nh-badge size="sm" variant=${this.livePaused ? "warning" : "success"} dot label=${liveBadgeLabel}></nh-badge>
        </div>
        <div class="nh-toolbar">
          <nh-button
            size="sm"
            variant="secondary"
            label=${this.livePaused ? "Dõi tiếp" : "Tạm dừng"}
            .icon=${this.livePaused ? icons.play(13) : icons.pause(13)}
            @nh-click=${() => {
              if (this.livePaused) {
                this.livePaused = false;
                this.pausedPending = 0;
                void this._load(false);
              } else {
                this.livePaused = true;
              }
            }}
          ></nh-button>
          <button type="button" class="nh-link-btn" @click=${() => navigateTo({ tab: "logs" })}>Mở Logs →</button>
        </div>
      </div>

      <div class="nh-live-stack">
        <div class="nh-live-col-reqs">
          <div class="nh-kpi-label" style="margin-bottom:0.375rem;">REQUEST MỚI NHẤT</div>
          ${reqs.length === 0
            ? html`<nh-empty-state heading="Chưa có request gần đây" description="Request đi qua proxy sẽ xuất hiện trực tiếp tại đây."></nh-empty-state>`
            : html`<div class="nh-live-req-scroll">
                <div class="nh-live-req-head nh-live-req-grid" aria-hidden="true">
                  <span>Thời gian</span>
                  <span>Loại</span>
                  <span>Client</span>
                  <span>Đường đi</span>
                  <span class="nh-live-cell--center">Giao thức</span>
                  <span class="nh-live-cell--center">Mã</span>
                  <span class="nh-live-cell--num">Trễ</span>
                  <span class="nh-live-cell--num">Vào</span>
                  <span class="nh-live-cell--num">Cache</span>
                  <span class="nh-live-cell--num">Ra</span>
                  <span class="nh-live-cell--num">Cache %</span>
                  <span class="nh-live-cell--num">Chi phí</span>
                </div>
                ${reqs.map((r) => {
                  const isFinalErr = r.outcome_category === "final_error";
                  const isClient4xx = r.outcome_category === "client_4xx";
                  const isGateBlocked =
                    r.outcome_category === "gate_blocked_all"
                    || r.outcome_category === "unassigned_type"
                    || r.outcome_category === "client_disabled";
                  const badgeVar = isFinalErr ? "error" : isGateBlocked ? "warning" : isClient4xx ? "neutral" : "success";
                  const rt = String(r.request_type || "TEXT_TOOL");
                  const inp = Number(r.input_tokens || 0);
                  const cached = Number(r.cached_tokens || 0);
                  const out = Number(r.output_tokens || 0);
                  const cachePct = calcCachePct(inp, cached);
                  const clientText = String(r.client_label || r.client_id || "—");
                  const pathText = String(r.path_summary || "—");
                  const pb = formatBridgeBadge(r.src_proto, r.protocol);
                  const reqTs = Number(r.timestamp || 0);
                  const sessShort = shortSessionId(r.session_id);

                  return html`<div
                    class=${`nh-live-row nh-live-req-grid ${isFinalErr ? "nh-live-row--error" : ""}`}
                    @click=${() => navigateTo({ tab: "logs", logView: "requests", openRequestId: String(r.request_id || "") })}
                  >
                    <span class="nh-ts-inline" title=${formatDateTime(reqTs)}>${formatTime(reqTs)}</span>
                    <span class="nh-live-cell--nowrap"><nh-badge size="xs" variant=${chainVariantForType(rt)} label=${chainLabelForType(rt)}></nh-badge></span>
                    <span class="nh-live-inline-cell">
                      <strong class="nh-live-cell--ellipsis" title=${clientText}>${truncateMiddle(clientText, 14, 6, 4)}</strong>
                      ${sessShort ? html`<span class="nh-sess-micro" title=${`Session: ${r.session_id}`}>#${sessShort}</span>` : nothing}
                    </span>
                    <span class="nh-live-inline-cell">
                      <span class="nh-kpi-sub nh-live-cell--ellipsis" title=${pathText}>${pathText}</span>
                      ${renderLimitPill(r.limit_usage, { micro: true })}
                    </span>
                    <span class="nh-live-cell--center">${pb ? html`<span title=${pb.title}><nh-badge size="xs" variant=${pb.bridged ? "info" : "neutral"} label=${pb.label}></nh-badge></span>` : html`<span class="nh-kpi-sub">—</span>`}</span>
                    <span class="nh-live-cell--center"><nh-badge size="xs" variant=${badgeVar} label=${String(r.status_code ?? (isFinalErr ? "5xx" : "200"))}></nh-badge></span>
                    <span class="nh-kpi-sub nh-live-cell--num" title=${`${formatNumber(Number(r.latency_ms || 0))} ms`}>${formatDurationCompact(Number(r.latency_ms || 0))}</span>
                    <span class="nh-live-cell--num nh-tok-in">${formatTokens(inp)}</span>
                    <span class=${`nh-live-cell--num nh-tok-cache ${cached > 0 ? "nh-tok-cache--hit" : ""}`}>${formatTokens(cached)}</span>
                    <span class="nh-live-cell--num nh-tok-out">${formatTokens(out)}</span>
                    <span class=${`nh-live-cell--num nh-tok-cache ${cached > 0 || (cachePct !== null && cachePct >= 50) ? "nh-tok-cache--hit" : ""}`}>${cachePct === null ? "—" : `${cached > 0 ? "⚡ " : ""}${cachePct}%`}</span>
                    <strong class="nh-live-cell--num">${formatVnd(Number(r.cost_vnd || 0))}</strong>
                  </div>`;
                })}
              </div>`}
        </div>

        <div class="nh-grid-live-bottom">
          <div class="nh-live-col-turns">
            <div class="nh-between" style="margin-bottom:0.375rem;">
              <div class="nh-kpi-label">LƯỢT PROMPT MỚI NHẤT</div>
              <button type="button" class="nh-link-btn" @click=${() => navigateTo({ tab: "logs", logView: "turns" })}>Xem lượt →</button>
            </div>
            ${turns.length === 0
              ? html`<p class="nh-kpi-sub" style="margin:0;">Chưa ghi nhận lượt prompt nào.</p>`
              : turns.map((t) => {
                  const st = String(t.turn_status || "ok");
                  const clientName = String(t.client_label || t.client_id || "—");
                  const rawTurnId = String(t.turn_id || "—");
                  const turnTs = Number(t.started_at || 0);
                  const sessShort = shortSessionId(t.session_id);
                  const reqCnt = Number(t.request_count || 0);
                  const tok = Number(t.total_tokens || 0);
                  const rec = Number(t.recovered_count || 0);
                  return html`<div
                    class="nh-turn-live-row"
                    @click=${() => navigateTo({ tab: "logs", logView: "turns", openTurnKey: `${t.session_id || ""}::${t.turn_id || ""}` })}
                  >
                    <span class="nh-live-dense__left">
                      <span class="nh-ts-inline" title=${formatDateTime(turnTs)}>${formatShortTime(turnTs)}</span>
                      <strong class="nh-live-cell--ellipsis" title=${`${clientName} · ${rawTurnId}${t.session_id ? ` · Session ${t.session_id}` : ""}`}>${truncateMiddle(clientName, 12, 6, 4)}${sessShort ? ` · #${sessShort}` : ""} · ${this._formatTurnLabel(t.turn_id)}</strong>
                    </span>
                    <span class="nh-live-dense__right">
                      <span class="nh-kpi-sub" title=${`${formatNumber(reqCnt)} request`}>${formatNumber(reqCnt)}r</span>
                      ${renderLimitPill(t.limit_usage, { micro: true })}
                      <span class="nh-kpi-sub" title=${`${formatNumber(tok)} tokens`}>${formatTokens(tok)}</span>
                      <strong class="nh-live-cell--num" style="color:var(--text);">${formatVnd(Number(t.cost_vnd || 0))}</strong>
                      ${rec > 0 ? html`<span class="nh-live-rec-chip" title=${`${formatNumber(rec)} request lỗi, đã failover cứu`}>▲${formatNumber(rec)}</span>` : nothing}
                      <span class="nh-live-cell--nowrap">${st === "running"
                        ? html`<nh-badge size="xs" variant="success" dot label="LIVE"></nh-badge>`
                        : st === "error"
                          ? html`<span style="color:var(--error-strong);font-size:0.6875rem;font-weight:600;">Lỗi</span>`
                          : html`<span class="nh-kpi-sub">Xong</span>`}</span>
                    </span>
                  </div>`;
                })}
          </div>

          <div class="nh-live-col-sessions">
            <div class="nh-between" style="margin-bottom:0.375rem;">
              <div class="nh-kpi-label">SESSION MỚI NHẤT</div>
              <button type="button" class="nh-link-btn" @click=${() => navigateTo({ tab: "logs", logView: "sessions" })}>Xem session →</button>
            </div>
            ${sessions.length === 0
              ? html`<p class="nh-kpi-sub" style="margin:0;">Chưa ghi nhận session nào.</p>`
              : sessions.map((s) => {
                  const st = String(s.session_status || "ok");
                  const clientName = String(s.client_label || s.client_id || "—");
                  const rawSid = String(s.session_id || "");
                  const sessShort = shortSessionId(rawSid) || "—";
                  const sessTs = Number(s.last_at || s.started_at || 0);
                  const turnCnt = Number(s.turn_count || 0);
                  const reqCnt = Number(s.request_count || 0);
                  const tok = Number(s.total_tokens || 0);
                  const rec = Number(s.recovered_count || 0);
                  return html`<div
                    class="nh-turn-live-row nh-session-live-row"
                    data-session-id=${rawSid}
                    @click=${() => navigateTo({ tab: "logs", logView: "sessions", openSessionId: rawSid })}
                  >
                    <span class="nh-live-dense__left">
                      <span class="nh-ts-inline" title=${formatDateTime(sessTs)}>${formatShortTime(sessTs)}</span>
                      <strong class="nh-live-cell--ellipsis" title=${`${clientName} · Session ${rawSid}`}>${truncateMiddle(clientName, 12, 6, 4)} · #${sessShort}</strong>
                    </span>
                    <span class="nh-live-dense__right">
                      <span class="nh-kpi-sub" title=${`${formatNumber(turnCnt)} lượt · ${formatNumber(reqCnt)} request`}>${formatNumber(turnCnt)}L·${formatNumber(reqCnt)}r</span>
                      ${renderLimitPill(s.limit_usage, { micro: true })}
                      <span class="nh-kpi-sub" title=${`${formatNumber(tok)} tokens`}>${formatTokens(tok)}</span>
                      <strong class="nh-live-cell--num" style="color:var(--text);">${formatVnd(Number(s.cost_vnd || 0))}</strong>
                      ${rec > 0 ? html`<span class="nh-live-rec-chip" title=${`${formatNumber(rec)} request lỗi, đã failover cứu`}>▲${formatNumber(rec)}</span>` : nothing}
                      <span class="nh-live-cell--nowrap">${st === "running"
                        ? html`<nh-badge size="xs" variant="success" dot label="LIVE"></nh-badge>`
                        : st === "error"
                          ? html`<span style="color:var(--error-strong);font-size:0.6875rem;font-weight:600;">Lỗi</span>`
                          : html`<span class="nh-kpi-sub">Xong</span>`}</span>
                    </span>
                  </div>`;
                })}
          </div>
        </div>
      </div>
    </section>`;
  }

  private _renderBottomTiles(d: DashboardMetrics) {
    const clients = (d.by_client ?? []).slice(0, 4);
    const types = d.by_type ?? [];
    const providers = d.by_provider ?? [];
    const topLegs = (d.top_legs ?? []).slice(0, 5);

    return html`<section class="nh-grid-4">
      <div class="nh-card">
        <h2 class="nh-card__title">Theo client</h2>
        ${clients.length === 0
          ? html`<p class="nh-kpi-sub" style="margin:0;">Chưa có dữ liệu client.</p>`
          : clients.map((c) => {
              const cName = c.client_label || c.client_id;
              return html`<div class="nh-row-wrap">
                <span title=${cName} style="min-width:5.5rem;font-size:0.75rem;white-space:nowrap;">${truncateMiddle(cName, 16, 7, 5)}</span>
                <div class="nh-bar-track"><div class="nh-bar-fill" style=${`width:${Math.min(100, Math.max(2, c.share_pct))}%`}></div></div>
                <strong style="font-size:0.75rem;min-width:2.5rem;text-align:right;">${formatPct(c.share_pct, 0)}</strong>
              </div>`;
            })}
      </div>

      <div class="nh-card">
        <h2 class="nh-card__title">Theo dây</h2>
        ${types.length === 0
          ? html`<p class="nh-kpi-sub" style="margin:0;">Chưa có dữ liệu phân loại.</p>`
          : types.map((t) => html`<div class="nh-between" style="font-size:0.75rem;">
              <nh-badge size="xs" variant=${chainVariantForType(t.request_type)} label=${chainLabelForType(t.request_type)}></nh-badge>
              <strong>${formatPct(t.share_pct, 0)}</strong>
              <span style="color:var(--success);">✓ ${formatPct(t.success_rate_pct)}</span>
              <span style=${t.cache_hit_pct !== null ? "color:var(--cache);font-weight:600;" : "color:var(--muted);font-weight:600;"}>
                ${t.cache_hit_pct === null ? "—" : formatPct(t.cache_hit_pct, 0)}
              </span>
            </div>`)}
      </div>

      <div class="nh-card">
        <h2 class="nh-card__title">Theo provider · số dư ví</h2>
        ${providers.length === 0
          ? html`<nh-empty-state heading="Chưa có Provider" action-label="Thêm Provider" @nh-empty-state-action=${() => navigateTo({ tab: "providers" })}></nh-empty-state>`
          : providers.map((p) => {
              const isTopup = p.billing_mode === "topup";
              const hasBal = typeof p.last_balance_vnd === "number";
              const lowBal = isTopup && hasBal && (p.last_balance_vnd as number) < 100000;
              const pct = isTopup && hasBal
                ? Math.max(5, Math.min(100, ((p.last_balance_vnd as number) / Math.max((p.last_balance_vnd as number) + p.cost_vnd, 1)) * 100))
                : p.quota_limit && p.quota_used_api
                  ? Math.max(5, Math.min(100, (p.quota_used_api / p.quota_limit) * 100))
                  : 50;
              const fillColor = lowBal ? "var(--error)" : "var(--success)";

              return html`<div class="nh-stack" style="gap:0.25rem;">
                <div class="nh-between" style="font-size:0.75rem;">
                  <strong>${p.name}</strong>
                  <span style=${`color:${p.status === "active" ? "var(--success)" : "var(--warning)"};font-size:0.6875rem;`}>● ${p.status}</span>
                </div>
                <div class="nh-bar-track"><div class="nh-bar-fill" style=${`width:${pct}%;background:${fillColor};`}></div></div>
                <span class="nh-kpi-sub">
                  chi phí ${formatVnd(p.cost_vnd)} · ${isTopup ? (hasBal ? `ví còn ${formatVnd(p.last_balance_vnd)}` : "Top-up") : (p.plan_name || "Subscription")}
                </span>
                ${lowBal
                  ? html`<button
                      type="button"
                      class="nh-link-btn"
                      style="background:var(--warning-bg);color:var(--warning-strong);padding:0.25rem 0.5rem;border-radius:8px;"
                      @click=${() => navigateTo({ tab: "providers" })}
                    >${p.name} sắp cạn — nạp ví ↗</button>`
                  : nothing}
              </div>`;
            })}
      </div>

      <div class="nh-card">
        <h2 class="nh-card__title">Top leg</h2>
        ${topLegs.length === 0
          ? html`<p class="nh-kpi-sub" style="margin:0;">Chưa có leg hoạt động.</p>`
          : html`<table class="nh-mini-table">
              <thead><tr><th>LEG</th><th>REQ</th><th>LỖI</th><th style="text-align:right;">CACHE</th></tr></thead>
              <tbody>
                ${topLegs.map((lg) => {
                  const errCnt = typeof lg.errors === "number" ? lg.errors : Math.round((lg.requests * lg.error_rate_pct) / 100);
                  const lowCache = lg.requests >= 5 && lg.cache_hit_pct < 40;
                  return html`<tr>
                    <td><strong>${lg.leg_id}</strong></td>
                    <td>${formatNumber(lg.requests)}</td>
                    <td style=${errCnt > 0 ? "color:var(--error-strong);font-weight:600;" : ""}>${formatNumber(errCnt)}</td>
                    <td style=${`text-align:right;${lowCache ? "color:var(--error-strong);font-weight:600;" : ""}`}>
                      ${formatPct(lg.cache_hit_pct, 0)}${lowCache ? " ↓" : ""}
                    </td>
                  </tr>`;
                })}
              </tbody>
            </table>`}
        <button type="button" class="nh-link-btn" @click=${() => navigateTo({ tab: "studio" })}>Mở trong Routing Studio →</button>
      </div>
    </section>`;
  }

  render() {
    const d = this.data;
    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Tổng quan</h1>
          <p class="nh-page-subtitle">Cập nhật trực tiếp · ${formatDateHeader()}</p>
        </div>
        <nh-segmented
          size="sm"
          label="Khoảng thời gian thống kê"
          .options=${WIN_OPTIONS}
          .value=${this.windowSec}
          @nh-change=${(e: CustomEvent<{ value: string }>) => {
            this.windowSec = e.detail.value;
            patchUserUiState({ dashboard: { windowSec: this.windowSec, chartMode: this.chartMode } });
            const cached = readScreenCache<DashboardMetrics>(this, this._cacheKey());
            if (cached) {
              this.data = cached;
              this.loading = false;
              void this._load(false);
            } else {
              void this._load(true);
            }
          }}
        ></nh-segmented>
      </div>

      ${this.loading && !d
        ? html`<div class="nh-grid-4">
            <nh-loading variant="skeleton" preset="kpi"></nh-loading>
            <nh-loading variant="skeleton" preset="kpi"></nh-loading>
            <nh-loading variant="skeleton" preset="kpi"></nh-loading>
            <nh-loading variant="skeleton" preset="kpi"></nh-loading>
          </div>`
        : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${d ? html`
        ${this._renderKpiRow(d)}
        ${this._renderLiveActivity(d)}

        <div class="nh-grid-dash-mid">
          <section class="nh-card">
            <div class="nh-card__header">
              <h2 class="nh-card__title">Xu hướng Request, Lỗi &amp; Cache</h2>
              ${d.token_summary
                ? html`<span class="nh-kpi-sub"><span class="nh-tok-in">In ${formatTokens(d.token_summary.input)}</span> · <span class="nh-tok-out">Out ${formatTokens(d.token_summary.output)}</span> · <span class="nh-tok-cache">Cache read ${formatTokens(d.token_summary.cache_read)}</span></span>`
                : nothing}
            </div>
            <nh-chart
              .series=${this._toChartSeries()}
              .mode=${this.chartMode}
              @nh-chart-mode=${(e: CustomEvent<{ mode: "requests" | "tokens" }>) => {
                this.chartMode = e.detail.mode;
                patchUserUiState({ dashboard: { windowSec: this.windowSec, chartMode: this.chartMode } });
              }}
            ></nh-chart>
          </section>

          <aside class="nh-card" aria-label="Cần chú ý">
            <h2 class="nh-card__title" style="text-transform:uppercase;">CẦN CHÚ Ý</h2>
            ${(() => {
              const alerts = this._renderAttention(d);
              if (alerts.length === 0) return html`<nh-note-box variant="info" message="Hệ thống vận hành ổn định, chưa có cảnh báo."></nh-note-box>`;
              return alerts.map((a) => html`<nh-note-box variant=${a.tone} message=${a.text} .content=${a.content ?? null}></nh-note-box>`);
            })()}
          </aside>
        </div>

        ${this._renderBottomTiles(d)}
      ` : nothing}
    </div>`;
  }

  private async _undoLast(): Promise<void> {
    try {
      await apiPost("/api/routing/undo", {});
      pushToast({ variant: "success", title: "Đã hoàn tác về phiên bản trước" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Không thể hoàn tác", description: err instanceof Error ? err.message : String(err) });
    }
  }
}
