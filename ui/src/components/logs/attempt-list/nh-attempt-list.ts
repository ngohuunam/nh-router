import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { formatBridgeBadge, formatErrorStageBadge, formatNumber } from "../../../lib/format-vi";
import { icons } from "../../../lib/icons";
import "../../common/badge";
import "../../common/button";
import "../../common/note-box";
import { writeClipboardText } from "../../providers/masked-secret/nh-masked-secret.helpers";

export interface NhAttemptItem {
  attemptNo: number;
  legId: string;
  providerName?: string;
  modelId?: string;
  srcProto?: string;
  dstProto?: string;
  maskedKey?: string;
  statusCode?: number;
  outcome?: "ok" | "error" | "cooldown" | "gate_blocked" | "retried";
  latencyMs?: number;
  scriptAction?: string;
  gateReason?: string;
  errorMessage?: string;
  errorClass?: string;
  attemptKind?: string;
}

const CIRCLED = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩"];
let attemptSeq = 0;

@customElement("nh-attempt-list")
export class NhAttemptList extends LitElement {
  @property({ attribute: false }) attempts: NhAttemptItem[] = [];
  @property({ type: String, attribute: "route-reason" }) routeReason = "";
  @property({ type: String, attribute: "raw-json" }) rawJson = "";

  @state() private _copyVisible = false;
  @state() private _copyText = "";
  @state() private _copySeq = 0;

  private readonly _uid = ++attemptSeq;
  private _copyTimer: ReturnType<typeof setTimeout> | null = null;

  protected createRenderRoot() {
    return this;
  }

  connectedCallback(): void {
    super.connectedCallback();
    this.addEventListener("command", this._onHostCommand, true);
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this.removeEventListener("command", this._onHostCommand, true);
    if (this._copyTimer) clearTimeout(this._copyTimer);
  }

  private _payloadString(): string {
    return this.rawJson || JSON.stringify({ attempts: this.attempts, routeReason: this.routeReason }, null, 2);
  }

  private _onHostCommand = (e: Event): void => {
    const cmdEv = e as Event & { command?: string };
    const target = e.target as HTMLElement | null;
    if (cmdEv.command !== "--copy" || target?.id !== `nh-al-json-${this._uid}`) return;
    e.preventDefault();
    void this._performCopy();
  };

  private _onCopyClick = (): void => {
    const supportsInvoker =
      typeof window !== "undefined" &&
      "CommandEvent" in window &&
      typeof HTMLButtonElement !== "undefined" &&
      "commandForElement" in HTMLButtonElement.prototype;
    if (supportsInvoker) return;
    void this._performCopy();
  };

  private async _performCopy(): Promise<void> {
    await writeClipboardText(this._payloadString());
    this._copySeq += 1;
    this._copyText = this._copySeq % 2 === 1 ? "Đã sao chép JSON" : "Đã sao chép JSON\u00A0";
    this._copyVisible = true;
    if (this._copyTimer) clearTimeout(this._copyTimer);
    this._copyTimer = setTimeout(() => {
      this._copyVisible = false;
      this._copyTimer = null;
    }, 2000);
  }

  private _badgeVariant(a: NhAttemptItem): "success" | "warning" | "error" | "neutral" {
    if (a.outcome === "error") return "error";
    if (a.outcome === "cooldown" || a.outcome === "retried") return "warning";
    if (a.outcome === "gate_blocked") return "neutral";
    if (a.outcome === "ok" || (!a.outcome && a.statusCode && a.statusCode >= 200 && a.statusCode < 300)) return "success";
    return "error";
  }

  render() {
    const targetId = `nh-al-json-${this._uid}`;
    return html`<div class="nh-attempt-list">
      <div class="nh-attempt-list__header">
        <h4 class="nh-attempt-list__title">Chuỗi chặng thử (${this.attempts.length})</h4>
        <span class="nh-attempt-list__copy-wrap">
          <span id=${targetId} class="sr-only">${this._payloadString()}</span>
          <button
            type="button"
            class="nh-attempt-list__copy-btn"
            command="--copy"
            commandfor=${targetId}
            @click=${this._onCopyClick}
          >
            <span aria-hidden="true">${icons.copy(12)}</span>
            <span>Copy JSON</span>
          </button>
          <span
            role="status"
            class=${`nh-attempt-list__copy-status ${this._copyVisible ? "nh-attempt-list__copy-status--visible" : ""}`}
          >${this._copyText}</span>
        </span>
      </div>

      ${this.routeReason
        ? html`<nh-note-box variant="info" message=${`Lý do định tuyến: ${this.routeReason}`}></nh-note-box>`
        : nothing}

      ${this.attempts.length === 0
        ? html`<div class="nh-attempt-list__detail">Không có attempt chi tiết nào được ghi lại cho request này.</div>`
        : html`<ol class="nh-attempt-list__items">
            ${this.attempts.map((a, idx) => {
              const numLabel = CIRCLED[idx] ?? `${a.attemptNo || idx + 1}.`;
              const isErr = a.outcome === "error" || (typeof a.statusCode === "number" && a.statusCode >= 400);
              const pb = formatBridgeBadge(a.srcProto, a.dstProto);
              return html`<li class=${`nh-attempt-list__item ${isErr ? "nh-attempt-list__item--error" : ""}`}>
                <div class="nh-attempt-list__top">
                  <div class="nh-attempt-list__left">
                    <span class="nh-attempt-list__num">${numLabel}</span>
                    <span class="nh-attempt-list__leg">${a.legId}</span>
                    ${pb ? html`<span title=${pb.title}><nh-badge size="xs" variant=${pb.bridged ? "info" : "neutral"} label=${pb.label}></nh-badge></span>` : nothing}
                    ${a.providerName || a.modelId
                      ? html`<span class="nh-attempt-list__meta">${[a.providerName, a.modelId].filter(Boolean).join(" · ")}</span>`
                      : nothing}
                    ${a.maskedKey
                      ? html`<span class="nh-attempt-list__meta">${icons.keyRound(11)} <code>${a.maskedKey}</code></span>`
                      : nothing}
                  </div>
                  <div class="nh-attempt-list__left">
                    <nh-badge size="xs" variant=${this._badgeVariant(a)} label=${a.statusCode ? `HTTP ${a.statusCode}` : (a.outcome || "—")}></nh-badge>
                    ${(() => {
                      const isOk = a.outcome === "ok"
                        || (!a.outcome && typeof a.statusCode === "number" && a.statusCode >= 200 && a.statusCode < 300);
                      const stage = isOk
                        ? null
                        : formatErrorStageBadge({
                            outcome_category: a.attemptKind === "gate_blocked" || a.outcome === "gate_blocked"
                              ? "gate_blocked_all"
                              : (a.outcome === "retried" || a.outcome === "cooldown")
                                ? "recovered"
                                : "final_error",
                            status_code: a.statusCode,
                            final_error_class: a.errorClass,
                            final_error_message: a.gateReason || a.errorMessage,
                          });
                      return stage
                        ? html`<span title=${stage.title}><nh-badge size="xs" variant=${stage.variant} label=${stage.label}></nh-badge></span>`
                        : nothing;
                    })()}
                    ${typeof a.latencyMs === "number"
                      ? html`<span class="nh-attempt-list__latency">${formatNumber(a.latencyMs)} ms</span>`
                      : nothing}
                  </div>
                </div>
                ${a.scriptAction ? html`<div class="nh-attempt-list__detail">Kịch bản lỗi: <strong>${a.scriptAction}</strong></div>` : nothing}
                ${a.gateReason ? html`<div class="nh-attempt-list__detail">Cổng: ${a.gateReason}</div>` : nothing}
                ${a.errorMessage ? html`<div class="nh-attempt-list__error">${a.errorMessage}</div>` : nothing}
                <div class="nh-attempt-list__item-actions">
                  <nh-button
                    size="sm"
                    variant="ghost"
                    label="Lọc theo leg này"
                    @nh-click=${() => this.dispatchEvent(new CustomEvent("nh-attempt-filter-leg", { bubbles: true, detail: { legId: a.legId } }))}
                  ></nh-button>
                  <nh-button
                    size="sm"
                    variant="ghost"
                    label="Mở leg trong Studio"
                    @nh-click=${() => this.dispatchEvent(new CustomEvent("nh-attempt-open-leg", { bubbles: true, detail: { legId: a.legId } }))}
                  ></nh-button>
                </div>
              </li>`;
            })}
          </ol>`}
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-attempt-list": NhAttemptList;
  }
}
