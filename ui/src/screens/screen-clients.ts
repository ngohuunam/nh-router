import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPatch, apiPost } from "../api/client";

interface ClientItem {
  id: string;
  name: string;
  token: string;
  token_masked: string;
  enabled: boolean;
  is_internal: boolean;
  assignments: Record<string, string | null>;
}

@customElement("nh-screen-clients")
export class NhScreenClients extends LitElement {
  @state() private clients: ClientItem[] = [];
  @state() private templates: Array<{ id: string; name: string }> = [];
  @state() private newName = "";
  @state() private showToken: Record<string, boolean> = {};

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    void this.load();
  }

  async load() {
    const [c, st] = await Promise.all([
      apiGet<{ clients: ClientItem[] }>("/api/clients"),
      apiGet<{ templates: Array<{ id: string; name: string }> }>("/api/routing/state"),
    ]);
    this.clients = c.clients || [];
    this.templates = st.templates || [];
  }

  private async addClient() {
    if (!this.newName.trim()) return;
    await apiPost("/api/clients", { name: this.newName, text_tool_template: this.templates[0]?.id || "tpl-chuan" });
    this.newName = "";
    await this.load();
  }

  private async toggleClient(c: ClientItem) {
    await apiPatch(`/api/clients/${c.id}`, { enabled: !c.enabled });
    await this.load();
  }

  private async rotateToken(cid: string) {
    await apiPost(`/api/clients/${cid}/rotate-token`, {});
    await this.load();
  }

  render() {
    return html`
      <div>
        <h2 style="margin:0 0 12px">Clients & Token</h2>
        <div class="nh-card" style="margin-bottom:14px">
          <div class="nh-row">
            <input class="nh-input" placeholder="Tên Client (vd: Cursor, OpenClaw)" .value=${this.newName} @input=${(e: Event) => (this.newName = (e.target as HTMLInputElement).value)} />
            <button class="nh-btn nh-btn-primary" @click=${() => this.addClient()}>+ Tạo Client</button>
          </div>
        </div>
        <div class="nh-card">
          <table class="nh-table">
            <thead><tr><th>Tên</th><th>Token</th><th>TEXT_TOOL (Bắt buộc)</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
            <tbody>
              ${this.clients.map(
                (c) => html`
                  <tr style=${c.enabled ? "" : "opacity:0.6"}>
                    <td><strong>${c.name}</strong> ${c.is_internal ? html`<span class="nh-badge">Nội bộ</span>` : ""}</td>
                    <td class="nh-mono">
                      ${this.showToken[c.id] ? c.token : c.token_masked}
                      <button class="nh-btn" @click=${() => (this.showToken = { ...this.showToken, [c.id]: !this.showToken[c.id] })}>
                        ${this.showToken[c.id] ? "Ẩn" : "Xem"}
                      </button>
                      <button class="nh-btn" @click=${() => navigator.clipboard?.writeText(c.token)}>Copy</button>
                    </td>
                    <td>${c.assignments?.TEXT_TOOL || "tpl-chuan"}</td>
                    <td><span class="nh-badge ${c.enabled ? "nh-badge-ok" : "nh-badge-err"}">${c.enabled ? "Bật" : "Tắt"}</span></td>
                    <td class="nh-row">
                      <button class="nh-btn" ?disabled=${c.is_internal} @click=${() => this.toggleClient(c)}>${c.enabled ? "Tắt" : "Bật"}</button>
                      <button class="nh-btn" ?disabled=${!c.enabled || c.is_internal} @click=${() => this.rotateToken(c.id)}>Xoay Token</button>
                      <button class="nh-btn nh-btn-danger" ?disabled=${c.is_internal} @click=${() => apiDelete(`/api/clients/${c.id}`).then(() => this.load())}>Xoá</button>
                    </td>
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
