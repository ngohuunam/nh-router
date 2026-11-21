import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import { apiGet } from "../api/client";

interface DashboardSummary {
  kpis: {
    cache_hit: { hit_rate_pct: number; cached_tokens: number; saved_vnd: number; total_requests: number; live_rpm: number; live_tpm: number };
    cost_today: { actual_cost_vnd: number; no_cache_cost_vnd: number; cost_per_req_vnd: number };
    errors_24h: { total_router_errors: number; errors_5xx: number; errors_timeout: number; client_4xx: number; error_rate_pct: number };
    cost_per_turn: { avg_cost_per_turn_vnd: number; total_turns: number; max_turn_cost_vnd: number };
  };
  live_activity: { requests: Array<Record<string, unknown>>; turns: Array<Record<string, unknown>> };
}

@customElement("nh-screen-dashboard")
export class NhScreenDashboard extends LitElement {
  @state() private data: DashboardSummary | null = null;
  @state() private error = "";

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    void this.load();
  }

  async load() {
    try {
      this.data = await apiGet<DashboardSummary>("/api/dashboard/metrics");
    } catch (e) {
      this.error = String(e);
    }
  }

  render() {
    if (this.error) return html`<div class="nh-card">${this.error}</div>`;
    if (!this.data) return html`<div class="nh-card">Đang tải số liệu...</div>`;
    const { cache_hit, cost_today, errors_24h, cost_per_turn } = this.data.kpis;
    return html`
      <div>
        <div class="nh-between" style="margin-bottom:12px">
          <h2 style="margin:0">Tổng quan (Dashboard)</h2>
          <button class="nh-btn" @click=${() => this.load()}>Làm mới</button>
        </div>
        <div class="nh-grid-4">
          <div class="nh-card">
            <div class="nh-kpi-label">Tỉ lệ Cache Hit</div>
            <div class="nh-kpi-value">${cache_hit.hit_rate_pct}%</div>
            <div class="nh-kpi-sub">Tiết kiệm ${cache_hit.saved_vnd} đ · ${cache_hit.live_rpm} RPM</div>
          </div>
          <div class="nh-card">
            <div class="nh-kpi-label">Chi phí 24h</div>
            <div class="nh-kpi-value">${cost_today.actual_cost_vnd} đ</div>
            <div class="nh-kpi-sub">TB ${cost_today.cost_per_req_vnd} đ/req · ${cache_hit.total_requests} reqs</div>
          </div>
          <div class="nh-card">
            <div class="nh-kpi-label">Lỗi hệ thống 24h</div>
            <div class="nh-kpi-value">${errors_24h.error_rate_pct}%</div>
            <div class="nh-kpi-sub">5xx: ${errors_24h.errors_5xx} · Timeout: ${errors_24h.errors_timeout}</div>
          </div>
          <div class="nh-card">
            <div class="nh-kpi-label">Chi phí / Lượt prompt</div>
            <div class="nh-kpi-value">${cost_per_turn.avg_cost_per_turn_vnd} đ</div>
            <div class="nh-kpi-sub">${cost_per_turn.total_turns} lượt · Max ${cost_per_turn.max_turn_cost_vnd} đ</div>
          </div>
        </div>
        <div class="nh-card">
          <strong>Hoạt động gần đây</strong>
          <table class="nh-table" style="margin-top:8px">
            <thead><tr><th>Request</th><th>Client</th><th>Đường đi</th><th>Kết quả</th><th>Chi phí</th></tr></thead>
            <tbody>
              ${this.data.live_activity.requests.map(
                (r) => html`
                  <tr>
                    <td class="nh-mono">${String(r.request_id || "")}</td>
                    <td>${String(r.client_label || r.client_id || "")}</td>
                    <td class="nh-mono">${String(r.path_summary || "")}</td>
                    <td><span class="nh-badge ${r.outcome_category === "success" ? "nh-badge-ok" : "nh-badge-err"}">${String(r.outcome_category || "")}</span></td>
                    <td>${String(r.cost_vnd ?? 0)} đ</td>
                  </tr>
                `
              )}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }
}
