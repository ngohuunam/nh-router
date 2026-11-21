import { LitElement, html } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiPost } from "../../../api/client";

interface AskResult {
  kind: "query_answer" | "clarification" | "draft_proposal";
  message: string;
  options?: string[];
  draft_id?: string;
  base_version?: number;
  validation?: { ok: boolean; errors: string[]; warnings: string[] };
  diff?: { summary?: string[] };
}

@customElement("nh-command-palette")
export class NhCommandPalette extends LitElement {
  @property({ type: Boolean }) open = false;
  @state() private prompt = "";
  @state() private loading = false;
  @state() private result: AskResult | null = null;
  @state() private error = "";

  protected createRenderRoot() {
    return this;
  }

  private close() {
    this.dispatchEvent(new CustomEvent("close", { bubbles: true }));
  }

  private async submit() {
    if (!this.prompt.trim() || this.loading) return;
    this.loading = true;
    this.error = "";
    try {
      this.result = await apiPost<AskResult>("/api/assistant/ask", { prompt: this.prompt });
    } catch (e) {
      this.error = String(e);
    } finally {
      this.loading = false;
    }
  }

  private async commitDraft() {
    if (!this.result?.draft_id) return;
    this.loading = true;
    try {
      await apiPost(`/api/routing/drafts/${this.result.draft_id}/commit`, {
        base_version: this.result.base_version,
        summary: `⌘K: ${this.result.message}`,
      });
      this.dispatchEvent(new CustomEvent("committed", { bubbles: true }));
      this.result = null;
      this.prompt = "";
      this.close();
    } catch (e) {
      this.error = String(e);
    } finally {
      this.loading = false;
    }
  }

  private onKeyDown(e: KeyboardEvent) {
    if (e.isComposing) return;
    if (e.key === "Escape") {
      e.preventDefault();
      this.close();
    } else if (e.key === "Enter") {
      e.preventDefault();
      void this.submit();
    }
  }

  render() {
    if (!this.open) return html``;
    return html`
      <div class="nh-dialog-backdrop" @click=${(e: Event) => e.target === e.currentTarget && this.close()}>
        <div class="nh-dialog" role="dialog" aria-label="Hộp lệnh nhanh">
          <div class="nh-between" style="margin-bottom:10px">
            <strong>Hộp lệnh tiếng Việt (⌘K)</strong>
            <button class="nh-btn" @click=${() => this.close()}>Đóng (Esc)</button>
          </div>
          <div class="nh-row">
            <input
              class="nh-input"
              style="flex:1"
              placeholder="Ví dụ: Trạng thái hiện tại, hoặc Thêm leg A-1 vào Chuẩn..."
              .value=${this.prompt}
              @input=${(e: Event) => (this.prompt = (e.target as HTMLInputElement).value)}
              @keydown=${(e: KeyboardEvent) => this.onKeyDown(e)}
            />
            <button class="nh-btn nh-btn-primary" ?disabled=${this.loading} @click=${() => this.submit()}>
              ${this.loading ? "Đang xử lý..." : "Chạy"}
            </button>
          </div>
          ${this.error ? html`<p style="color:#dc2626">${this.error}</p>` : ""}
          ${this.result
            ? html`
                <div class="nh-card" style="margin-top:12px">
                  <div class="nh-between">
                    <span class="nh-badge">${this.result.kind}</span>
                  </div>
                  <p style="margin:8px 0">${this.result.message}</p>
                  ${this.result.options?.length
                    ? html`<div class="nh-row">
                        ${this.result.options.map(
                          (opt) => html`<button class="nh-btn" @click=${() => { this.prompt = opt; void this.submit(); }}>${opt}</button>`
                        )}
                      </div>`
                    : ""}
                  ${this.result.kind === "draft_proposal"
                    ? html`
                        <div class="nh-row" style="margin-top:10px">
                          <button class="nh-btn nh-btn-primary" @click=${() => this.commitDraft()}>
                            Xác nhận áp dụng nháp
                          </button>
                        </div>
                      `
                    : ""}
                </div>
              `
            : ""}
        </div>
      </div>
    `;
  }
}
