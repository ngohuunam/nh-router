import "../styles/tokens.css";
import "../styles/animation.css";
import "./showcase.css";
import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import type { NhTableSortDirection } from "../components/common/table";
import type { NhToast, NhToastInput } from "../components/common/toast";
import { NhDialog } from "../components/common/dialog";
import type { ErrorPresetKey, NhErrorScriptMap } from "../components/studio/error-script-dialog";
import { INITIAL_INTERACTIVE_ROWS, REGISTRY, type DemoInteractiveRow, type ShowcaseCtx } from "./showcase-data";
import { renderCommonStage } from "./stages-common";
import { renderStudioProviderStage } from "./stages-studio-providers";
import { renderLogsClientsDashboardStage } from "./stages-logs-clients-dashboard";

const GROUPS: Array<{ key: string; title: string }> = [
  { key: "common", title: "Common Atoms (§A–§N, §AA, §AC, §AE)" },
  { key: "studio", title: "Studio (§O–§P)" },
  { key: "providers", title: "Providers (§Q–§U)" },
  { key: "logs", title: "Logs (§V–§Y, §AD)" },
  { key: "clients", title: "Clients (§Z)" },
  { key: "app", title: "App & Dashboard (§AB, §AF)" },
];

@customElement("nh-showcase")
export class NhShowcase extends LitElement {
  @state() private activeId = "button";
  @state() private theme: "light" | "dark" = "light";
  @state() private viewport: "desktop" | "mobile" = "desktop";
  @state() private simLoading = false;
  @state() private cooldownDemo = 42;
  @state() private segPeriod = "24h";
  @state() private segTextGate = "allow";
  @state() private segImageGate = "block";
  @state() private tableSortKey = "turns";
  @state() private tableSortDir: NhTableSortDirection = "desc";
  @state() private interactiveRows: DemoInteractiveRow[] = INITIAL_INTERACTIVE_ROWS.map((r) => ({ ...r }));
  @state() private interactiveSortKey = "name";
  @state() private interactiveSortDir: NhTableSortDirection = "asc";
  @state() private eventLog = "Chưa có sự kiện nào — bấm nút bất kỳ để kiểm tra.";
  @state() private dialogGuardMessage = "Đang sửa: thay đổi chưa lưu sẽ bị giữ lại nếu bấm Esc.";
  @state() private filterQuery = "";
  @state() private filterChip = "all";
  @state() private selectVal = "weighted";
  @state() private scriptDlgOpen = false;
  @state() private scriptPreset: ErrorPresetKey = "standard";
  @state() private scriptMap: NhErrorScriptMap = {};
  @state() private paletteOpen = false;
  @state() private tagsDemo = ["bug-502", "prod"];
  @state() private pageDemo = 2;
  @state() private pageSizeDemo = 50;
  @state() private turnExpanded = true;
  @state() private assignReqVal = "tpl-std";
  @state() private assignOptVal = "";
  @state() private chartMode: "requests" | "tokens" = "requests";

  protected createRenderRoot() {
    return this;
  }

  private setTheme(next: "light" | "dark") {
    this.theme = next;
    document.documentElement.setAttribute("data-theme", next);
  }

  private _ctx(): ShowcaseCtx {
    return {
      simLoading: this.simLoading,
      cooldownDemo: this.cooldownDemo,
      segPeriod: this.segPeriod,
      segTextGate: this.segTextGate,
      segImageGate: this.segImageGate,
      tableSortKey: this.tableSortKey,
      tableSortDir: this.tableSortDir,
      interactiveRows: this.interactiveRows,
      interactiveSortKey: this.interactiveSortKey,
      interactiveSortDir: this.interactiveSortDir,
      eventLog: this.eventLog,
      dialogGuardMessage: this.dialogGuardMessage,
      filterQuery: this.filterQuery,
      filterChip: this.filterChip,
      selectVal: this.selectVal,
      scriptDlgOpen: this.scriptDlgOpen,
      scriptPreset: this.scriptPreset,
      scriptMap: this.scriptMap,
      paletteOpen: this.paletteOpen,
      tagsDemo: this.tagsDemo,
      pageDemo: this.pageDemo,
      pageSizeDemo: this.pageSizeDemo,
      turnExpanded: this.turnExpanded,
      assignReqVal: this.assignReqVal,
      assignOptVal: this.assignOptVal,
      chartMode: this.chartMode,
      setLog: (msg: string) => {
        this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] ${msg}`;
      },
      pushToast: (t: NhToastInput) => {
        this.querySelector<NhToast>("#sc-toast")?.push(t);
      },
      showDialog: (id: string) => {
        const d = this.querySelector(`#${id}`);
        if (d instanceof NhDialog) d.show();
      },
      closeDialog: (id: string, ret = "") => {
        const d = this.querySelector(`#${id}`);
        if (d instanceof NhDialog) d.close(ret);
      },
      updateState: (patch: Partial<ShowcaseCtx>) => {
        Object.assign(this, patch);
      },
    };
  }

  private _renderStage(activeId: string, group: string) {
    const ctx = this._ctx();
    if (group === "common") return renderCommonStage(activeId, ctx);
    if (group === "studio" || group === "providers") return renderStudioProviderStage(activeId, ctx);
    return renderLogsClientsDashboardStage(activeId, ctx);
  }

  render() {
    const active = REGISTRY.find((item) => item.id === this.activeId) ?? REGISTRY[0];

    return html`
      <div class="sc-shell">
        <header class="sc-topbar">
          <div class="sc-brand">
            <span>NH Router</span>
            <span class="sc-status-pill sc-status-pill--tested">Component Showcase (${REGISTRY.length}/30)</span>
          </div>
          <div class="sc-controls">
            <button type="button" class="sc-ctrl-btn" aria-pressed=${String(this.theme === "light")} @click=${() => this.setTheme("light")}>Light</button>
            <button type="button" class="sc-ctrl-btn" aria-pressed=${String(this.theme === "dark")} @click=${() => this.setTheme("dark")}>Dark</button>
            <button type="button" class="sc-ctrl-btn" aria-pressed=${String(this.viewport === "desktop")} @click=${() => (this.viewport = "desktop")}>Desktop</button>
            <button type="button" class="sc-ctrl-btn" aria-pressed=${String(this.viewport === "mobile")} @click=${() => (this.viewport = "mobile")}>Mobile (390px)</button>
          </div>
        </header>

        <div class="sc-body">
          <aside class="sc-sidebar" aria-label="Danh sách component">
            ${GROUPS.map((g) => html`
              <div class="sc-nav-group">
                <div class="sc-nav-title">${g.title}</div>
                ${REGISTRY.filter((item) => item.group === g.key).map(
                  (item) => html`
                    <button
                      type="button"
                      class="sc-nav-item"
                      data-component-id=${item.id}
                      aria-current=${item.id === this.activeId ? "page" : "false"}
                      @click=${() => (this.activeId = item.id)}
                    >
                      <span>${item.section} · ${item.name}</span>
                      <span class="sc-status-pill sc-status-pill--${item.status.toLowerCase()}">${item.status}</span>
                    </button>
                  `,
                )}
              </div>
            `)}
          </aside>

          <main class="sc-main">
            <section class="sc-stage sc-stage--${this.viewport}">
              <div class="sc-stage-header">
                <h1 class="sc-stage-title">${active.section} · ${active.name} (${active.tag})</h1>
                <span class="sc-stage-meta">Trạng thái: ${active.status}</span>
              </div>
              ${this._renderStage(active.id, active.group)}
            </section>
          </main>
        </div>
        <nh-toast id="sc-toast"></nh-toast>
      </div>
    `;
  }
}

export { REGISTRY };
