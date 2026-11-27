import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiDelete, apiGet, apiPost } from "../../../api/client";
import { clearEmptyActiveDraft, getActiveDraft, setActiveDraft } from "../../../lib/draft-store";
import { commandShortcutHint } from "../../../lib/format-vi";
import { icons } from "../../../lib/icons";
import "../../common/button";
import "../../common/dialog";
import type { NhDialog } from "../../common/dialog";
import "../../common/loading";
import "../../common/note-box";
import { ensureCommandPaletteStyles } from "./nh-command-palette.styles";
import {
  filterLocalActions,
  renderAiResultCard,
  type AskResult,
  type LocalPaletteAction,
  type SimResult,
} from "./nh-command-palette.views";

ensureCommandPaletteStyles();

@customElement("nh-command-palette")
export class NhCommandPalette extends LitElement {
  @property({ type: Boolean }) open = false;

  @state() private prompt = "";
  @state() private loading = false;
  @state() private result: AskResult | null = null;
  @state() private simResult: SimResult | null = null;
  @state() private error = "";

  protected createRenderRoot() {
    return this;
  }

  protected override async getUpdateComplete(): Promise<boolean> {
    const res = await super.getUpdateComplete();
    const dlg = this.querySelector<NhDialog>("nh-dialog");
    if (dlg) await dlg.updateComplete;
    return res;
  }

  protected updated(changed: PropertyValues<this>): void {
    if (changed.has("open")) {
      const dlg = this.querySelector<NhDialog>("nh-dialog");
      if (!dlg) return;
      const syncOpen = () => {
        if (this.open) {
          dlg.show();
          queueMicrotask(() => this.querySelector<HTMLInputElement>(".nh-cp__input")?.focus());
        } else {
          dlg.close();
        }
      };
      if (dlg.hasUpdated) syncOpen();
      else void dlg.updateComplete.then(syncOpen);
    }
  }

  private _close(): void {
    if (!this.open) return;
    this.open = false;
    this.dispatchEvent(new CustomEvent("close", { bubbles: true }));
    this.dispatchEvent(new CustomEvent("nh-close", { bubbles: true }));
  }

  private _runLocalAction(act: LocalPaletteAction): void {
    if (act.type === "navigate") {
      this.dispatchEvent(new CustomEvent("nh-palette-navigate", {
        bubbles: true,
        detail: {
          tab: act.target,
          ...(act.logView ? { logView: act.logView } : {}),
          ...(act.logFilter ? { logFilter: act.logFilter } : {}),
        },
      }));
    } else {
      this.dispatchEvent(new CustomEvent("nh-palette-action", { bubbles: true, detail: { action: act.target } }));
    }
    this._close();
  }

  private async _submitAi(): Promise<void> {
    if (!this.prompt.trim() || this.loading) return;
    this.loading = true;
    this.error = "";
    this.simResult = null;
    try {
      this.result = await apiPost<AskResult>("/api/assistant/ask", { prompt: this.prompt.trim() });
    } catch (e) {
      this.error = e instanceof Error ? e.message : String(e);
    } finally {
      this.loading = false;
    }
  }

  private async _simulateDraft(): Promise<void> {
    if (!this.result?.draft_id || this.loading) return;
    this.loading = true;
    this.error = "";
    try {
      const affectedClient = this.result.diff?.affected_clients?.[0];
      let affectedTpl = this.result.diff?.affected_templates?.[0];
      if (!affectedClient && !affectedTpl) {
        try {
          const st = await apiGet<{ templates?: Array<{ id?: string; name?: string }> }>("/api/routing/state");
          affectedTpl = st.templates?.[0]?.id || st.templates?.[0]?.name || "Chuẩn";
        } catch {
          affectedTpl = "Chuẩn";
        }
      }
      const encDraft = encodeURIComponent(this.result.draft_id);
      this.simResult = await apiPost<SimResult>(`/api/routing/drafts/${encDraft}/simulate`, {
        ...(affectedClient ? { client: affectedClient } : { template_id: affectedTpl || "Chuẩn" }),
        request_type: "TEXT_TOOL",
      });
    } catch (e) {
      this.error = e instanceof Error ? e.message : String(e);
    } finally {
      this.loading = false;
    }
  }

  private async _commitDraft(): Promise<void> {
    if (!this.result?.draft_id || this.loading) return;
    this.loading = true;
    this.error = "";
    try {
      const encDraft = encodeURIComponent(this.result.draft_id);
      await apiPost(`/api/routing/drafts/${encDraft}/commit`, {
        base_version: this.result.base_version,
        ...(this.result.draft_revision != null ? { draft_revision: this.result.draft_revision } : {}),
        summary: `⌘K: ${this.result.message}`,
      });
      if (getActiveDraft()?.draft_id === this.result.draft_id) setActiveDraft(null);
      else clearEmptyActiveDraft();
      this.dispatchEvent(new CustomEvent("committed", { bubbles: true }));
      this.result = null;
      this.simResult = null;
      this.prompt = "";
      this._close();
    } catch (e) {
      this.error = e instanceof Error ? e.message : String(e);
    } finally {
      this.loading = false;
    }
  }

  private async _discardDraft(): Promise<void> {
    if (!this.result?.draft_id || this.loading) return;
    this.loading = true;
    try {
      await apiDelete(`/api/routing/drafts/${encodeURIComponent(this.result.draft_id)}`);
      this.result = null;
      this.simResult = null;
    } catch (e) {
      this.error = e instanceof Error ? e.message : String(e);
    } finally {
      this.loading = false;
    }
  }

  private _onKeyDown(e: KeyboardEvent): void {
    if (e.isComposing) return;
    if (e.key === "Enter") {
      e.preventDefault();
      void this._submitAi();
    }
  }

  render() {
    const matched = filterLocalActions(this.prompt);
    const body = html`<div class="nh-cp">
      <search class="nh-cp__search">
        <span class="nh-cp__search-icon" aria-hidden="true">${icons.search(15)}</span>
        <input
          type="search"
          class="nh-cp__input"
          placeholder="Tìm trang nhanh hoặc gõ lệnh tiếng Việt (vd: Thêm leg A-1 vào Chuẩn)..."
          aria-label="Tìm lệnh hoặc nhập yêu cầu AI"
          .value=${this.prompt}
          autocorrect="off"
          autocapitalize="none"
          spellcheck="false"
          @input=${(e: Event) => { this.prompt = (e.target as HTMLInputElement).value; }}
          @keydown=${(e: KeyboardEvent) => this._onKeyDown(e)}
        />
        <nh-button
          size="sm"
          variant="primary"
          label="Hỏi AI"
          .icon=${icons.sparkles(13)}
          ?loading=${this.loading}
          ?disabled=${!this.prompt.trim()}
          @nh-click=${() => void this._submitAi()}
        ></nh-button>
      </search>

      ${this.loading ? html`<nh-loading variant="skeleton" preset="text" rows="2" delay-ms="0" label="Đang phân tích lệnh…"></nh-loading>` : nothing}
      ${this.error ? html`<nh-note-box variant="error" message=${this.error}></nh-note-box>` : nothing}

      ${this.result
        ? renderAiResultCard(this.result, this.simResult, this.loading, {
            onClarify: (opt) => { this.prompt = opt; void this._submitAi(); },
            onSimulate: () => void this._simulateDraft(),
            onCommit: () => void this._commitDraft(),
            onDiscard: () => void this._discardDraft(),
          })
        : nothing}

      <div>
        <div class="nh-cp__section-label">Điều hướng & Thao tác nhanh</div>
        <div class="nh-cp__list">
          ${this.prompt.trim()
            ? html`<button type="button" class="nh-cp__item nh-cp__item--ai" @click=${() => void this._submitAi()}>
                <span class="nh-cp__item-left">${icons.sparkles(14)} <span>Xử lý lệnh bằng AI: "${this.prompt.trim()}"</span></span>
                <span class="nh-cp__item-hint">Enter</span>
              </button>`
            : nothing}
          ${matched.map(
            (act) => html`<button type="button" class="nh-cp__item" @click=${() => this._runLocalAction(act)}>
              <span class="nh-cp__item-left">${icons.arrowRight(13)} <span>${act.label}</span></span>
              <span class="nh-cp__item-hint">${act.hint}</span>
            </button>`,
          )}
        </div>
      </div>
    </div>`;

    const footer = html`<nh-button variant="secondary" label="Đóng (Esc)" @nh-click=${() => this._close()}></nh-button>`;

    return html`<nh-dialog
      size="wide"
      closedby="any"
      heading=${`Hộp lệnh nhanh (${commandShortcutHint()})`}
      .body=${body}
      .footer=${footer}
      @nh-dialog-close=${() => this._close()}
    ></nh-dialog>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-command-palette": NhCommandPalette;
  }
}
