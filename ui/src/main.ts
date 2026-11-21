import "./styles/app.css";
import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import { apiGet, connectSseWithTicket } from "./api/client";
import "./components/app/command-palette/nh-command-palette";
import "./screens/screen-dashboard";
import "./screens/screen-studio";
import "./screens/screen-providers";
import "./screens/screen-clients";
import "./screens/screen-logs";

type NavKey = "dashboard" | "studio" | "providers" | "clients" | "logs";

@customElement("nh-app")
export class NhApp extends LitElement {
  @state() private tab: NavKey = "dashboard";
  @state() private theme: "light" | "dark" = "light";
  @state() private paletteOpen = false;
  @state() private versionText = "v0.2.0";
  @state() private sseOnline = false;

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    window.addEventListener("keydown", this.onGlobalKey);
    void this.init();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener("keydown", this.onGlobalKey);
  }

  private async init() {
    try {
      const h = await apiGet<{ version: string; routing_version: number }>("/health");
      this.versionText = `v${h.version} · r${h.routing_version}`;
    } catch {
      // keep default
    }
    const es = await connectSseWithTicket((ev) => {
      if (ev === "connected") this.sseOnline = true;
    });
    if (es) this.sseOnline = true;
  }

  private onGlobalKey = (e: KeyboardEvent) => {
    if (e.isComposing) return;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      this.paletteOpen = !this.paletteOpen;
    }
  };

  private toggleTheme() {
    this.theme = this.theme === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", this.theme);
  }

  render() {
    const navItems: Array<{ key: NavKey; label: string }> = [
      { key: "dashboard", label: "Tổng quan" },
      { key: "studio", label: "Routing Studio" },
      { key: "providers", label: "Nhà cung cấp & Keys" },
      { key: "clients", label: "Clients & Token" },
      { key: "logs", label: "Nhật ký (Logs)" },
    ];
    return html`
      <div class="nh-shell">
        <header class="nh-topbar">
          <div class="nh-brand">
            <span>NH Router</span>
            <span class="nh-badge">${this.versionText}</span>
            <span class="nh-badge ${this.sseOnline ? "nh-badge-ok" : ""}">${this.sseOnline ? "Live SSE" : "Offline"}</span>
          </div>
          <div class="nh-row">
            <button class="nh-btn" @click=${() => (this.paletteOpen = true)}>Hộp lệnh (⌘K)</button>
            <button class="nh-btn" @click=${() => this.toggleTheme()}>${this.theme === "light" ? "Tối" : "Sáng"}</button>
          </div>
        </header>
        <nav class="nh-sidebar" aria-label="Điều hướng chính">
          ${navItems.map(
            (n) => html`
              <button
                class="nh-nav-btn"
                aria-current=${this.tab === n.key ? "page" : "false"}
                @click=${() => (this.tab = n.key)}
              >
                ${n.label}
              </button>
            `
          )}
        </nav>
        <main class="nh-main">
          ${this.tab === "dashboard" ? html`<nh-screen-dashboard></nh-screen-dashboard>` : ""}
          ${this.tab === "studio" ? html`<nh-screen-studio></nh-screen-studio>` : ""}
          ${this.tab === "providers" ? html`<nh-screen-providers></nh-screen-providers>` : ""}
          ${this.tab === "clients" ? html`<nh-screen-clients></nh-screen-clients>` : ""}
          ${this.tab === "logs" ? html`<nh-screen-logs></nh-screen-logs>` : ""}
        </main>
        <nh-command-palette
          .open=${this.paletteOpen}
          @close=${() => (this.paletteOpen = false)}
          @committed=${() => this.requestUpdate()}
        ></nh-command-palette>
      </div>
    `;
  }
}
