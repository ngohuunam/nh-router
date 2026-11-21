import { LitElement, html } from "lit";
import { customElement, property, state } from "lit/decorators.js";

const ERROR_CLASSES = ["5xx", "429", "timeout", "stream_error", "key_exhausted", "4xx"] as const;
const ACTIONS = ["retry", "switch_key", "next_leg", "stop"] as const;

@customElement("nh-error-script-dialog")
export class NhErrorScriptDialog extends LitElement {
  @property({ type: Boolean }) open = false;
  @property({ type: String }) legId = "";
  @property({ type: Object }) script: Record<string, Array<{ action: string; times?: number }>> = {};
  @state() private draftScript: Record<string, Array<{ action: string; times?: number }>> = {};

  protected createRenderRoot() {
    return this;
  }

  protected updated(changed: Map<string, unknown>) {
    if (changed.has("script") || changed.has("open")) {
      this.draftScript = JSON.parse(JSON.stringify(this.script || {}));
    }
  }

  private setAction(errClass: string, action: string) {
    const next = { ...this.draftScript };
    next[errClass] = action === "retry" ? [{ action: "retry", times: 1 }, { action: "next_leg" }] : [{ action }];
    this.draftScript = next;
  }

  private save() {
    this.dispatchEvent(new CustomEvent("save-script", { detail: { legId: this.legId, script: this.draftScript }, bubbles: true }));
  }

  render() {
    if (!this.open) return html``;
    return html`
      <div class="nh-dialog-backdrop" @click=${(e: Event) => e.target === e.currentTarget && this.dispatchEvent(new CustomEvent("close"))}>
        <div class="nh-dialog" role="dialog" aria-label="Kịch bản xử lý lỗi 6 lớp">
          <div class="nh-between" style="margin-bottom:12px">
            <strong>Kịch bản lỗi 6 lớp — ${this.legId}</strong>
            <button class="nh-btn" @click=${() => this.dispatchEvent(new CustomEvent("close"))}>Đóng</button>
          </div>
          <table class="nh-table">
            <thead><tr><th>Lớp lỗi</th><th>Hành động</th></tr></thead>
            <tbody>
              ${ERROR_CLASSES.map((ec) => {
                const cur = this.draftScript[ec]?.[0]?.action || "next_leg";
                return html`
                  <tr>
                    <td class="nh-mono">${ec}</td>
                    <td>
                      <select class="nh-select" .value=${cur} @change=${(e: Event) => this.setAction(ec, (e.target as HTMLSelectElement).value)}>
                        ${ACTIONS.map((a) => html`<option value=${a} ?selected=${cur === a}>${a}</option>`)}
                      </select>
                    </td>
                  </tr>
                `;
              })}
            </tbody>
          </table>
          <div class="nh-row" style="justify-content:flex-end;margin-top:12px">
            <button class="nh-btn nh-btn-primary" @click=${() => this.save()}>Lưu kịch bản vào nháp</button>
          </div>
        </div>
      </div>
    `;
  }
}
