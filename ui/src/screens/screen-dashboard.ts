import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiGet, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/empty-state";
import "../components/common/loading";
import "../components/common/note-box";
import "../components/common/segmented";
import "../components/common/table";
import "../components/dashboard/chart";
import type { NhChartPoint } from "../components/dashboard/chart";
import "../components/providers/quota-bar";
import { formatNumber, formatPct, formatShortTime, formatTokens, formatVnd } from "../lib/format-vi";
import { icons } from "../lib/icons";
import { navigateTo, pushToast } from "../lib/toast-bus";

interface DashboardMetrics {
  kpis: {
    cache_hit: { hit_rate_pct: number; cached_tokens: number; saved_vnd: number; total_requests: number; total_tokens: number; live_rpm: number; live_tpm: number };
    cost_today: { actual_cost_vnd: number; no_cache_cost_vnd: number; cost_per_1m_tokens_vnd: number; cost_per_req_vnd: number };
    errors_24h: { total_router_errors: number; errors_5xx: number; errors_timeout: number; client_4xx: number; errors_4xx?: number; gate_blocked?: number; error_rate_pct: number };
    cost_per_turn: { avg_cost_per_turn_vnd: number; total_turns: number; max_turn_cost_vnd: number };
  };
  token_summary?: { input: number; output: number; cache_read: number };
  live_activity?: { requests: Array<Record<string, unknown>>; turns: Array<Record<string, unknown>> };
  by_client?: Array<{ client_id: string; client_label: string; requests: number; cost_vnd: number; share_pct: number }>;
  by_type?: Array<{ request_type: string; requests: number; share_pct: number; success_rate_pct: number; cache_hit_pct: number | null }>;
  by_provider?: Array<{ id: string; name: string; status: string; billing_mode: string; cost_vnd: number; last_balance_vnd?: number | null; quota_limit?: number; quota_used_api?: number | null; plan_name?: string }>;
  top_legs?: Array<{ leg_id: string; requests: number; error_rate_pct: number; cache_hit_pct: number; cost_vnd: number }>;
  chart_series?: Array<{ bucket_ts: number; rpm: number; error_pct: number; errors_5xx: number; cache_hit_pct: number; input_tokens: number; cached_tokens: number; output_tokens: number }>;
  recent_versions?: Array<{ version: number; diff_summary: string; committed_by: string; committed_at: number }>;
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

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    window.addEventListener("nh-sse-event", this._onSse);
    void this._load(true);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener("nh-sse-event", this._onSse);
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) {
      void this._load(false);
    }
  }

  private _onSse = (e: Event) => {
    const det = (e as CustomEvent<{ ev: string }>).detail;
    if (det?.ev === "request_logged" || det?.ev === "routing_committed" || det?.ev === "snapshot_reloaded") {
      void this._load(false);
    }
  };

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      this.data = await apiGet<DashboardMetrics>(`/api/dashboard/metrics?window_seconds=${this.windowSec}`);
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      this.loading = false;
    }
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

  private _renderAttention(d: DashboardMetrics) {
    const alerts: Array<{ tone: "warning" | "error" | "info"; text: string; action?: () => void; actionLabel?: string }> = [];
    for (const p of d.by_provider ?? []) {
      if (p.billing_mode === "topup" && typeof p.last_balance_vnd === "number" && p.last_balance_vnd < 100000) {
        alerts.push({ tone: "warning", text: `Ví "${p.name}" còn ${formatVnd(p.last_balance_vnd)}`, actionLabel: "Mở Providers", action: () => navigateTo({ tab: "providers" }) });
      }
      if (p.quota_limit && p.quota_used_api && p.quota_used_api / p.quota_limit >= 0.85) {
        alerts.push({ tone: "warning", text: `Quota "${p.name}" đạt ${formatPct((p.quota_used_api / p.quota_limit) * 100, 0)}`, actionLabel: "Kiểm tra", action: () => navigateTo({ tab: "providers" }) });
      }
    }
    if ((d.kpis.errors_24h.total_router_errors ?? 0) > 0) {
      alerts.push({ tone: "error", text: `${formatNumber(d.kpis.errors_24h.total_router_errors)} lỗi router (${formatPct(d.kpis.errors_24h.error_rate_pct)})`, actionLabel: "Xem Logs lỗi", action: () => navigateTo({ tab: "logs", logFilter: { outcome: "final_error" } }) });
    }
    if ((d.kpis.errors_24h.gate_blocked ?? 0) > 0) {
      alerts.push({ tone: "info", text: `${formatNumber(d.kpis.errors_24h.gate_blocked ?? 0)} request bị cổng năng lực chặn`, actionLabel: "Mở Studio", action: () => navigateTo({ tab: "studio" }) });
    }
    return alerts;
  }

  render() {
    const d = this.data;
    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Tổng quan hệ thống</h1>
          <p class="nh-page-subtitle">Giám sát chi phí, cache prompt, tỷ lệ lỗi và hoạt động trực tiếp</p>
        </div>
        <div class="nh-toolbar">
          <nh-segmented
            size="sm"
            label="Khoảng thời gian thống kê"
            .options=${WIN_OPTIONS}
            .value=${this.windowSec}
            @nh-change=${(e: CustomEvent<{ value: string }>) => {
              this.windowSec = e.detail.value;
              void this._load(true);
            }}
          ></nh-segmented>
          <nh-button size="sm" variant="secondary" label="Làm mới" .icon=${icons.refresh(14)} @nh-click=${() => void this._load(true)}></nh-button>
        </div>
      </div>

      ${this.loading && !d ? html`<nh-loading variant="skeleton" preset="kpi" rows="4" delay-ms="0"></nh-loading>` : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${d ? html`
        <section class="nh-grid-4" aria-label="4 chỉ số chính">
          <div class="nh-card">
            <span class="nh-kpi-sub">Cache Hit Prompt</span>
            <span class="nh-kpi-value">${formatPct(d.kpis.cache_hit.hit_rate_pct)}</span>
            <span class="nh-kpi-sub">Tiết kiệm ${formatVnd(d.kpis.cache_hit.saved_vnd)} · ${formatNumber(d.kpis.cache_hit.live_rpm)} rpm</span>
          </div>
          <div class="nh-card">
            <span class="nh-kpi-sub">Chi phí thực (${formatNumber(d.kpis.cache_hit.total_requests)} req)</span>
            <span class="nh-kpi-value">${formatVnd(d.kpis.cost_today.actual_cost_vnd)}</span>
            <span class="nh-kpi-sub">Chưa cache: ${formatVnd(d.kpis.cost_today.no_cache_cost_vnd)}</span>
          </div>
          <div class="nh-card">
            <span class="nh-kpi-sub">Lỗi Router / Cổng</span>
            <span class="nh-kpi-value">${formatNumber(d.kpis.errors_24h.total_router_errors)} (${formatPct(d.kpis.errors_24h.error_rate_pct)})</span>
            <span class="nh-kpi-sub">5xx: ${formatNumber(d.kpis.errors_24h.errors_5xx)} · Chặn cổng: ${formatNumber(d.kpis.errors_24h.gate_blocked ?? 0)}</span>
          </div>
          <div class="nh-card">
            <span class="nh-kpi-sub">Chi phí / Lượt prompt</span>
            <span class="nh-kpi-value">${formatVnd(d.kpis.cost_per_turn.avg_cost_per_turn_vnd)}</span>
            <span class="nh-kpi-sub">${formatNumber(d.kpis.cost_per_turn.total_turns)} lượt · Max ${formatVnd(d.kpis.cost_per_turn.max_turn_cost_vnd)}</span>
          </div>
        </section>

        <div class="nh-grid-main-side">
          <section class="nh-card">
            <div class="nh-card__header">
              <h2 class="nh-card__title">Xu hướng Request, Lỗi &amp; Cache</h2>
              ${d.token_summary
                ? html`<span class="nh-kpi-sub">In ${formatTokens(d.token_summary.input)} · Out ${formatTokens(d.token_summary.output)} · Cache ${formatTokens(d.token_summary.cache_read)}</span>`
                : nothing}
            </div>
            <nh-chart
              .series=${this._toChartSeries()}
              .mode=${this.chartMode}
              @nh-chart-mode=${(e: CustomEvent<{ mode: "requests" | "tokens" }>) => { this.chartMode = e.detail.mode; }}
            ></nh-chart>
          </section>

          <aside class="nh-stack">
            <section class="nh-card">
              <h2 class="nh-card__title">Cần chú ý</h2>
              ${(() => {
                const alerts = this._renderAttention(d);
                if (alerts.length === 0) return html`<nh-note-box variant="info" message="Hệ thống vận hành ổn định, chưa có cảnh báo."></nh-note-box>`;
                return alerts.map((a) => html`<nh-note-box variant=${a.tone} message=${a.text} .content=${a.action ? html`<nh-button size="sm" variant="ghost" label=${a.actionLabel ?? "Xem"} @nh-click=${a.action}></nh-button>` : undefined}></nh-note-box>`);
              })()}
            </section>

            <section class="nh-card">
              <div class="nh-card__header">
                <h2 class="nh-card__title">Hoạt động trực tiếp</h2>
                <nh-button size="sm" variant="ghost" label="Tất cả" @nh-click=${() => navigateTo({ tab: "logs" })}></nh-button>
              </div>
              ${(d.live_activity?.requests ?? []).length === 0
                ? html`<nh-empty-state heading="Chưa có request gần đây" description="Request đi qua proxy sẽ xuất hiện trực tiếp tại đây."></nh-empty-state>`
                : html`<div class="nh-stack">
                    ${(d.live_activity?.requests ?? []).slice(0, 6).map((r) => html`
                      <div class="nh-live-row nh-between" style="font-size:0.75rem;border-bottom:1px solid var(--border);padding-bottom:0.375rem;">
                        <div>
                          <strong>${String(r.client_label || r.client_id || "—")}</strong>
                          <span class="nh-kpi-sub"> · ${String(r.path_summary || r.request_type)}</span>
                        </div>
                        <nh-badge size="xs" variant=${r.outcome_category === "final_error" ? "error" : r.outcome_category === "recovered" ? "warning" : "success"} label=${String(r.status_code ?? r.outcome_category ?? "OK")}></nh-badge>
                      </div>
                    `)}
                  </div>`}
            </section>
          </aside>
        </div>

        <section class="nh-grid-2">
          <div class="nh-card">
            <h2 class="nh-card__title">Theo Client</h2>
            <nh-table compact caption="Phân bổ theo client" empty-text="Chưa có dữ liệu client." .columns=${[
              { key: "client_label", label: "Client", rowHeader: true, emphasis: true },
              { key: "requests", label: "Requests", numeric: true, render: (x: { requests: number }) => formatNumber(x.requests) },
              { key: "share_pct", label: "Tỷ trọng", numeric: true, render: (x: { share_pct: number }) => formatPct(x.share_pct) },
              { key: "cost_vnd", label: "Chi phí", numeric: true, render: (x: { cost_vnd: number }) => formatVnd(x.cost_vnd) },
            ]} .rows=${d.by_client ?? []}></nh-table>
          </div>

          <div class="nh-card">
            <h2 class="nh-card__title">Theo Loại Request</h2>
            <nh-table compact caption="Phân bổ theo loại request" empty-text="Chưa có dữ liệu phân loại." .columns=${[
              { key: "request_type", label: "Loại", rowHeader: true, emphasis: true },
              { key: "requests", label: "Requests", numeric: true, render: (x: { requests: number }) => formatNumber(x.requests) },
              { key: "success_rate_pct", label: "Thành công", numeric: true, render: (x: { success_rate_pct: number }) => formatPct(x.success_rate_pct) },
              { key: "cache_hit_pct", label: "Cache", numeric: true, render: (x: { cache_hit_pct: number | null }) => (x.cache_hit_pct === null ? "—" : formatPct(x.cache_hit_pct)) },
            ]} .rows=${d.by_type ?? []}></nh-table>
          </div>

          <div class="nh-card">
            <h2 class="nh-card__title">Providers &amp; Hạn mức</h2>
            ${(d.by_provider ?? []).length === 0
              ? html`<nh-empty-state heading="Chưa có Provider" action-label="Thêm Provider" @nh-empty-state-action=${() => navigateTo({ tab: "providers" })}></nh-empty-state>`
              : (d.by_provider ?? []).map((p) => html`
                  <div style="border-bottom:1px solid var(--border);padding-bottom:0.5rem;">
                    <div class="nh-between" style="margin-bottom:0.25rem;">
                      <strong>${p.name}</strong>
                      <span class="nh-kpi-sub">${p.billing_mode === "topup" ? (typeof p.last_balance_vnd === "number" ? `Ví ${formatVnd(p.last_balance_vnd)}` : "Top-up") : (p.plan_name || "Subscription")} · Đã chi ${formatVnd(p.cost_vnd)}</span>
                    </div>
                    ${p.billing_mode === "subscription"
                      ? html`<nh-quota-bar label=${p.plan_name || "Quota gói"} used=${p.quota_used_api ?? 0} limit=${p.quota_limit ?? 0} ?unknown=${!p.quota_limit}></nh-quota-bar>`
                      : nothing}
                  </div>
                `)}
          </div>

          <div class="nh-card">
            <div class="nh-card__header">
              <h2 class="nh-card__title">Top Legs &amp; Phiên bản gần đây</h2>
              <nh-button size="sm" variant="secondary-danger" label="Hoàn tác 1 bước" .icon=${icons.undo(13)} @nh-click=${() => void this._undoLast()}></nh-button>
            </div>
            <nh-table compact caption="Top legs sử dụng" empty-text="Chưa có leg hoạt động." .columns=${[
              { key: "leg_id", label: "Leg", rowHeader: true, emphasis: true },
              { key: "requests", label: "Reqs", numeric: true, render: (x: { requests: number }) => formatNumber(x.requests) },
              { key: "error_rate_pct", label: "Lỗi", numeric: true, render: (x: { error_rate_pct: number }) => formatPct(x.error_rate_pct) },
              { key: "cost_vnd", label: "Chi phí", numeric: true, render: (x: { cost_vnd: number }) => formatVnd(x.cost_vnd) },
            ]} .rows=${d.top_legs ?? []}></nh-table>
            ${(d.recent_versions ?? []).map((v) => html`<div class="nh-kpi-sub">v${v.version}: ${v.diff_summary || "(không mô tả)"}</div>`)}
          </div>
        </section>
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
