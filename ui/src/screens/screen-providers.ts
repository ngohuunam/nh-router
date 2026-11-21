import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPost } from "../api/client";

interface Provider {
  id: string;
  name: string;
  prefix: string;
  base_url: string;
  protocol: string;
  billing_mode: string;
  quota_limit?: number;
}

interface Leg {
  id: string;
  provider_id: string;
  model_id: string;
  protocol: string;
}

interface Cred {
  id: string;
  leg_id: string;
  label: string;
  masked_value: string;
  status: string;
}

@customElement("nh-screen-providers")
export class NhScreenProviders extends LitElement {
  @state() private providers: Provider[] = [];
  @state() private legs: Leg[] = [];
  @state() private keysByLeg: Record<string, Cred[]> = {};
  @state() private newProv = { name: "", prefix: "", base_url: "https://api.openai.com/v1", protocol: "openai", billing_mode: "topup" };
  @state() private revealedSecret: { id: string; secret: string } | null = null;
  @state() private msg = "";

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    void this.load();
  }

  async load() {
    const [p, l] = await Promise.all([
      apiGet<{ providers: Provider[] }>("/api/providers"),
      apiGet<{ legs: Leg[] }>("/api/legs"),
    ]);
    this.providers = p.providers || [];
    this.legs = l.legs || [];
    const map: Record<string, Cred[]> = {};
    await Promise.all(
      this.legs.map(async (leg) => {
        const res = await apiGet<{ keys: Cred[] }>(`/api/legs/${leg.id}/keys`);
        map[leg.id] = res.keys || [];
      })
    );
    this.keysByLeg = map;
  }

  private async addProvider() {
    if (!this.newProv.name.trim()) return;
    await apiPost("/api/providers", { ...this.newProv, auth_mode: "api_key" });
    this.newProv = { name: "", prefix: "", base_url: "https://api.openai.com/v1", protocol: "openai", billing_mode: "topup" };
    await this.load();
  }

  private async addLeg(providerId: string) {
    const model = window.prompt("Nhập Model ID (ví dụ gpt-4o-mini):")?.trim();
    if (!model) return;
    await apiPost("/api/legs", { provider_id: providerId, model_id: model, protocol: "openai" });
    await this.load();
  }

  private async addKey(legId: string) {
    const secret = window.prompt("Nhập API Key:")?.trim();
    if (!secret) return;
    await apiPost(`/api/legs/${legId}/keys`, { label: "Key", secret, cred_type: "api_key" });
    await this.load();
  }

  private async revealKey(credId: string) {
    if (!window.confirm("Xác nhận mở khóa xem API key đầy đủ (sẽ ghi log kiểm toán)?")) return;
    const res = await apiPost<{ secret: string }>(`/api/keys/${credId}/reveal`, { confirmed: true });
    this.revealedSecret = { id: credId, secret: res.secret };
    window.setTimeout(() => {
      if (this.revealedSecret?.id === credId) this.revealedSecret = null;
    }, 30000);
  }

  private async probeProvider(pid: string) {
    const res = await apiPost<{ ok: boolean; error?: string }>(`/api/providers/${pid}/probe`, {});
    this.msg = res.ok ? `Probe ${pid}: OK` : `Probe ${pid}: ${res.error || "failed"}`;
  }

  render() {
    return html`
      <div>
        <h2 style="margin:0 0 12px">Nhà cung cấp & API Keys</h2>
        ${this.msg ? html`<p class="nh-badge">${this.msg}</p>` : ""}
        <div class="nh-card" style="margin-bottom:14px">
          <div class="nh-row">
            <input class="nh-input" placeholder="Tên nhà cung cấp" .value=${this.newProv.name} @input=${(e: Event) => (this.newProv = { ...this.newProv, name: (e.target as HTMLInputElement).value })} />
            <input class="nh-input" placeholder="Base URL" style="min-width:240px" .value=${this.newProv.base_url} @input=${(e: Event) => (this.newProv = { ...this.newProv, base_url: (e.target as HTMLInputElement).value })} />
            <select class="nh-select" .value=${this.newProv.billing_mode} @change=${(e: Event) => (this.newProv = { ...this.newProv, billing_mode: (e.target as HTMLSelectElement).value })}>
              <option value="topup">Nạp ví (Top-up)</option>
              <option value="subscription">Gói tháng (Subscription)</option>
            </select>
            <button class="nh-btn nh-btn-primary" @click=${() => this.addProvider()}>+ Thêm Provider</button>
          </div>
        </div>
        ${this.providers.map((p) => {
          const pLegs = this.legs.filter((l) => l.provider_id === p.id);
          return html`
            <div class="nh-card" style="margin-bottom:12px">
              <div class="nh-between">
                <div>
                  <strong>${p.name}</strong> <span class="nh-badge">${p.billing_mode}</span>
                  <div class="nh-mono" style="color:#64748b">${p.base_url}</div>
                </div>
                <div class="nh-row">
                  <button class="nh-btn" @click=${() => this.probeProvider(p.id)}>Probe ví & models</button>
                  <button class="nh-btn" @click=${() => this.addLeg(p.id)}>+ Thêm Leg</button>
                  <button class="nh-btn nh-btn-danger" @click=${() => apiDelete(`/api/providers/${p.id}`).then(() => this.load())}>Xoá</button>
                </div>
              </div>
              ${pLegs.map((leg) => {
                const creds = this.keysByLeg[leg.id] || [];
                return html`
                  <div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--border-subtle,#e2e8f0)">
                    <div class="nh-between">
                      <span><strong class="nh-mono">${leg.id}</strong> — ${leg.model_id}</span>
                      <button class="nh-btn" @click=${() => this.addKey(leg.id)}>+ Thêm Key</button>
                    </div>
                    ${creds.map(
                      (k) => html`
                        <div class="nh-row" style="margin-top:6px">
                          <span class="nh-mono">${this.revealedSecret?.id === k.id ? this.revealedSecret.secret : k.masked_value}</span>
                          <span class="nh-badge">${k.status}</span>
                          <button class="nh-btn" @click=${() => this.revealKey(k.id)}>Hiện 30s</button>
                          <button class="nh-btn nh-btn-danger" @click=${() => apiDelete(`/api/keys/${k.id}`).then(() => this.load())}>Xoá</button>
                        </div>
                      `
                    )}
                  </div>
                `;
              })}
            </div>
          `;
        })}
      </div>
    `;
  }
}
