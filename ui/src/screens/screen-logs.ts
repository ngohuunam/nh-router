import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import { apiGet, apiPost } from "../api/client";

@customElement("nh-screen-logs")
export class NhScreenLogs extends LitElement {
  @state() private view: "requests" | "turns" = "requests";
  @state() private items: Array<Record<string, unknown>> = [];
  @state() private page = 1;
  @state() private pageSize = 25;
  @state() private search = "";
  @state() private detail: Record<string, unknown> | null = null;

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    void this.load();
  }

  async load() {
    const ep = this.view === "turns" ? "/api/logs/turns" : "/api/logs/requests";
    const qs = new URLSearchParams({ page: String(this.page), page_size: String(this.pageSize) });
    if (this.search.trim()) qs.set("q", this.search.trim());
    const res = await apiGet<{ items: Array<Record<string, unknown>> }>(`${ep}?${qs.toString()}`);
    this.items = res.items || [];
  }

  private async openDetail(reqId: string) {
    this.detail = await apiGet<Record<string, unknown>>(`/api/logs/requests/${reqId}`);
  }

  private async addTag(reqId: string) {
    const tag = window.prompt("Nhập tag cho request:")?.trim();
    if (!tag) return;
    await apiPost(`/api/logs/requests/${reqId}/tags`, { tag });
    await this.openDetail(reqId);
  }

  render() {
    return html`
      <div>
        <div class="nh-between" style="margin-bottom:12px">
          <div class="nh-row">
            <h2 style="margin:0">Nhật ký (Logs)</h2>
            <button class="nh-btn ${this.view === "requests" ? "nh-btn-primary" : ""}" @click=${() => { this.view = "requests"; void this.load(); }}>Requests</button>
            <button class="nh-btn ${this.view === "turns" ? "nh-btn-primary" : ""}" @click=${() => { this.view = "turns"; void this.load(); }}>Lượt prompt (Turns)</button>
          </div>
          <div class="nh-row">
            <input class="nh-input" placeholder="Tìm prompt / model / request_id..." .value=${this.search} @input=${(e: Event) => (this.search = (e.target as HTMLInputElement).value)} />
            <button class="nh-btn" @click=${() => void this.load()}>Lọc</button>
            <a class="nh-btn" href="/api/logs/export?format=jsonl" download="logs.jsonl">Xuất JSONL</a>
            <a class="nh-btn" href="/api/logs/export?format=csv" download="logs.csv">Xuất CSV</a>
          </div>
        </div>
        <div class="nh-card">
          <table class="nh-table">
            <thead>
              <tr>
                <th>${this.view === "turns" ? "Turn ID" : "Request ID"}</th>
                <th>Client</th>
                <th>Đường đi / Prompt</th>
                <th>Tokens</th>
                <th>Chi phí</th>
                <th>Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              ${this.items.map(
                (item) => html`
                  <tr style="cursor:pointer" @click=${() => item.request_id && void this.openDetail(String(item.request_id))}>
                    <td class="nh-mono">${String(item.request_id || item.turn_id || "")}</td>
                    <td>${String(item.client_label || item.client_id || "")}</td>
                    <td class="nh-mono">${String(item.path_summary || item.user_prompt || "")}</td>
                    <td>${String(item.total_tokens ?? item.input_tokens ?? 0)}</td>
                    <td>${String(item.cost_vnd ?? 0)} đ</td>
                    <td><span class="nh-badge">${String(item.outcome_category || `${item.request_count ?? 1} reqs`)}</span></td>
                  </tr>
                `
              )}
            </tbody>
          </table>
          <div class="nh-between" style="margin-top:10px">
            <select class="nh-select" .value=${String(this.pageSize)} @change=${(e: Event) => { this.pageSize = Number((e.target as HTMLSelectElement).value); void this.load(); }}>
              <option value="25">25 / trang</option>
              <option value="50">50 / trang</option>
              <option value="100">100 / trang</option>
            </select>
            <div class="nh-row">
              <button class="nh-btn" ?disabled=${this.page <= 1} @click=${() => { this.page -= 1; void this.load(); }}>Trước</button>
              <span>Trang ${this.page}</span>
              <button class="nh-btn" ?disabled=${this.items.length < this.pageSize} @click=${() => { this.page += 1; void this.load(); }}>Sau</button>
            </div>
          </div>
        </div>
        ${this.detail
          ? html`
              <div class="nh-dialog-backdrop" @click=${(e: Event) => e.target === e.currentTarget && (this.detail = null)}>
                <div class="nh-dialog">
                  <div class="nh-between">
                    <strong class="nh-mono">${String(this.detail.request_id || "")}</strong>
                    <div class="nh-row">
                      <button class="nh-btn" @click=${() => void this.addTag(String(this.detail?.request_id || ""))}>+ Tag</button>
                      <button class="nh-btn" @click=${() => (this.detail = null)}>Đóng</button>
                    </div>
                  </div>
                  <pre class="nh-mono" style="white-space:pre-wrap;margin-top:10px">${JSON.stringify(this.detail, null, 2)}</pre>
                </div>
              </div>
            `
          : ""}
      </div>
    `;
  }
}
