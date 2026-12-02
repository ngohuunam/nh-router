import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import "../../common/badge";
import "../../common/button";
import { ensureAntigravitySyncStyles } from "./nh-antigravity-sync-card.styles";

export interface AntigravitySurfaceInfo {
  path?: string;
  exists?: boolean;
  synced?: boolean;
  error?: string | null;
}

export interface AntigravitySyncStatus {
  router_base_url?: string;
  client_id?: string;
  unlock_orchestrator?: boolean;
  model_prefix?: string;
  exported_count?: number;
  exported_models?: Array<{ alias: string; displayName: string }>;
  surfaces?: {
    ide?: AntigravitySurfaceInfo;
    cli?: AntigravitySurfaceInfo;
    desktop?: AntigravitySurfaceInfo;
  };
}

@customElement("nh-antigravity-sync-card")
export class NhAntigravitySyncCard extends LitElement {
  @property({ type: Object }) status: AntigravitySyncStatus | null = null;
  @property({ type: Array }) clients: Array<{ id: string; name: string }> = [];
  @property({ type: Boolean }) busy = false;
  @property({ type: Boolean }) unlockOrchestrator = false;
  @property({ type: String }) modelPrefix = "";
  @property({ type: String }) clientId = "";

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    ensureAntigravitySyncStyles();
  }

  private _emit(name: string, detail?: unknown) {
    this.dispatchEvent(new CustomEvent(name, { detail, bubbles: true, composed: true }));
  }

  render() {
    const surfaces = this.status?.surfaces;
    const exportedCount = Number(this.status?.exported_count ?? 0);
    const curClientId = this.clientId || this.status?.client_id || "cli-antigravity-byom";
    const curPrefix = this.modelPrefix ?? this.status?.model_prefix ?? "";
    const unlock = this.unlockOrchestrator;

    const surfacePill = (label: string, info?: AntigravitySurfaceInfo) => {
      const ok = Boolean(info?.synced);
      return html`<nh-badge
        size="xs"
        variant=${ok ? "success" : "neutral"}
        label=${`${label}: ${ok ? "Đã đồng bộ" : "Chưa sync"}`}
      ></nh-badge>`;
    };

    return html`<section class="nh-agy-sync" aria-label="Google Antigravity BYOM" aria-busy=${this.busy ? "true" : "false"}>
      <div class="nh-agy-sync__head">
        <div class="nh-agy-sync__title-row">
          <h3 class="nh-agy-sync__title">Google Antigravity (BYOM)</h3>
          <nh-badge size="xs" variant=${exportedCount > 0 ? "info" : "neutral"} label=${`${exportedCount} model BYOM`}></nh-badge>
        </div>
        <div class="nh-agy-sync__surfaces">
          ${surfacePill("Desktop", surfaces?.desktop)}
          ${surfacePill("IDE", surfaces?.ide)}
          ${surfacePill("CLI", surfaces?.cli)}
        </div>
      </div>

      <div class="nh-agy-sync__controls">
        <label class="nh-agy-sync__field">
          <span>Client BYOM</span>
          <select
            class="nh-agy-sync__select"
            aria-label="Client BYOM cho Antigravity"
            .value=${curClientId}
            @change=${(e: Event) => this._emit("nh-agy-client-change", { clientId: (e.currentTarget as HTMLSelectElement).value })}
          >
            <option value="cli-antigravity-byom" ?selected=${curClientId === "cli-antigravity-byom"}>cli-antigravity-byom (Mặc định)</option>
            ${this.clients
              .filter((c) => c.id !== "cli-antigravity-byom")
              .map((c) => html`<option value=${c.id} ?selected=${curClientId === c.id}>${c.name} (${c.id})</option>`)}
          </select>
        </label>

        <label class="nh-agy-sync__field">
          <span>Tiền tố hiển thị</span>
          <input
            class="nh-agy-sync__input"
            type="text"
            placeholder="Ví dụ: [BYOM]"
            aria-label="Tiền tố hiển thị model BYOM"
            .value=${curPrefix}
            @input=${(e: Event) => this._emit("nh-agy-prefix-change", { modelPrefix: (e.currentTarget as HTMLInputElement).value })}
          />
        </label>

        <label class="nh-agy-sync__check" title="Bơm gemini-pro-orchestrator vào picker (cần cho gói Free)">
          <input
            type="checkbox"
            .checked=${unlock}
            @change=${(e: Event) => this._emit("nh-agy-toggle-unlock", { unlock: (e.currentTarget as HTMLInputElement).checked })}
          />
          <span>Mở khóa Orchestrator (--unlock-orchestrator)</span>
        </label>

        <div class="nh-agy-sync__actions">
          <nh-button
            size="sm"
            variant="primary"
            label=${this.busy ? "Đang đồng bộ..." : "Đồng bộ Antigravity"}
            ?disabled=${this.busy}
            @nh-click=${() => this._emit("nh-agy-sync")}
          ></nh-button>
          <nh-button
            size="sm"
            variant="ghost"
            label="Gỡ đồng bộ"
            ?disabled=${this.busy}
            @nh-click=${() => this._emit("nh-agy-unsync")}
          ></nh-button>
        </div>
      </div>

      ${this.status?.exported_models?.length
        ? html`<div class="nh-muted" style="margin-top:0.5rem;font-size:0.78rem;">
            Model đang export: ${this.status.exported_models.map((m) => m.alias).join(", ")}
          </div>`
        : nothing}
    </section>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-antigravity-sync-card": NhAntigravitySyncCard;
  }
}
