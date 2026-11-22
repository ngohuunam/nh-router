import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { formatNumber, formatPct, formatTokens } from "../../../lib/format-vi";
import { icons } from "../../../lib/icons";
import "../../common/badge";
import "../../common/button";
import "../../common/loading";
import "../path-cell";
import type { NhPathHop } from "../path-cell";
import "../tag-chip";

export interface NhTurnChildRequest {
  id: string;
  timeText: string;
  requestType: string;
  modelId: string;
  pathHops: NhPathHop[];
  finalError?: boolean;
  errorSnippet?: string;
  latencyMs: number;
  totalTokens: number;
  cachePct: number;
  status: "ok" | "error" | "recovered" | "gate_blocked";
}

let turnRowSeq = 0;

@customElement("nh-turn-row")
export class NhTurnRow extends LitElement {
  @property({ type: String, attribute: "session-id" }) sessionId = "";
  @property({ type: String, attribute: "turn-id" }) turnId = "";
  @property({ type: String, attribute: "turn-label" }) turnLabel = "Turn";
  @property({ type: String, attribute: "client-name" }) clientName = "";
  @property({ type: Number, attribute: "request-count" }) requestCount = 0;
  @property({ type: Number, attribute: "total-tokens" }) totalTokens = 0;
  @property({ type: Number, attribute: "cache-pct" }) cachePct = 0;
  @property({ type: Number, attribute: "latency-ms" }) latencyMs = 0;
  @property({ type: String }) status: "ok" | "error" | "recovered" | "gate_blocked" = "ok";
  @property({ attribute: false }) tags: string[] = [];
  @property({ attribute: false }) requests: NhTurnChildRequest[] = [];
  @property({ type: Number, attribute: "total-child-count" }) totalChildCount = 0;
  @property({ type: Boolean }) expanded = false;
  @property({ type: Boolean }) loading = false;

  @state() private _visibleLimit = 10;

  private readonly _uid = ++turnRowSeq;

  protected createRenderRoot() {
    return this;
  }

  private _toggle(): void {
    this.expanded = !this.expanded;
    this.dispatchEvent(
      new CustomEvent("nh-turn-toggle", {
        bubbles: true,
        detail: { sessionId: this.sessionId, turnId: this.turnId, expanded: this.expanded },
      }),
    );
  }

  private _loadMore(): void {
    const prevShown = Math.min(this.requests.length, this._visibleLimit);
    this._visibleLimit += 10;
    this.dispatchEvent(
      new CustomEvent("nh-turn-load-more", {
        bubbles: true,
        detail: { sessionId: this.sessionId, turnId: this.turnId, offset: prevShown, limit: 10 },
      }),
    );
  }

  private _statusMeta(s: NhTurnRow["status"]): { variant: "success" | "error" | "warning" | "neutral"; label: string } {
    if (s === "error") return { variant: "error", label: "Lỗi" };
    if (s === "recovered") return { variant: "warning", label: "Đã cứu" };
    if (s === "gate_blocked") return { variant: "neutral", label: "Cổng chặn" };
    return { variant: "success", label: "Thành công" };
  }

  render() {
    const regionId = `nh-turn-children-${this._uid}`;
    const totalExpected = Math.max(this.totalChildCount, this.requestCount, this.requests.length);
    const visibleChildren = this.requests.slice(0, this._visibleLimit);
    const remaining = Math.max(0, totalExpected - visibleChildren.length);
    const st = this._statusMeta(this.status);

    return html`<div class="nh-turn-row">
      <div class="nh-turn-row__summary">
        <div class="nh-turn-row__main">
          <button
            type="button"
            class="nh-turn-row__toggle"
            aria-expanded=${String(this.expanded)}
            aria-controls=${regionId}
            @click=${() => this._toggle()}
          >
            <span aria-hidden="true">${this.expanded ? icons.chevronDown(14) : icons.chevronRight(14)}</span>
            <span>${this.turnLabel}</span>
          </button>
          ${this.clientName ? html`<nh-badge size="sm" variant="info" label=${this.clientName}></nh-badge>` : nothing}
          <nh-badge size="sm" variant=${st.variant} label=${st.label}></nh-badge>
          ${this.tags.map((t) => html`<nh-tag-chip mode="chip" label=${t}></nh-tag-chip>`)}
        </div>
        <div class="nh-turn-row__metrics">
          <span>${formatNumber(this.requestCount || totalExpected)} req</span>
          <span>${formatTokens(this.totalTokens)} tok</span>
          <span>Cache ${formatPct(this.cachePct, 0)}</span>
          <span>${formatNumber(this.latencyMs)} ms</span>
        </div>
      </div>

      ${this.expanded
        ? html`<div id=${regionId} class="nh-turn-row__children">
            ${this.loading && this.requests.length === 0
              ? html`<nh-loading variant="skeleton" preset="table-row" rows="3" delay-ms="0"></nh-loading>`
              : visibleChildren.map((c) => {
                  const cs = this._statusMeta(c.status);
                  return html`<button
                    type="button"
                    class="nh-turn-row__child-btn"
                    @click=${() => this.dispatchEvent(new CustomEvent("nh-turn-request-select", { bubbles: true, detail: { requestId: c.id } }))}
                  >
                    <span class="nh-turn-row__main">
                      <span>${c.timeText}</span>
                      <nh-badge size="xs" variant="neutral" label=${c.requestType}></nh-badge>
                      <code>${c.modelId}</code>
                      <nh-path-cell .hops=${c.pathHops} ?final-error=${Boolean(c.finalError)} error-snippet=${c.errorSnippet || ""}></nh-path-cell>
                    </span>
                    <span class="nh-turn-row__metrics">
                      <span>${formatTokens(c.totalTokens)} tok</span>
                      <span>Cache ${formatPct(c.cachePct, 0)}</span>
                      <span>${formatNumber(c.latencyMs)} ms</span>
                      <nh-badge size="xs" variant=${cs.variant} label=${cs.label}></nh-badge>
                    </span>
                  </button>`;
                })}
            ${remaining > 0
              ? html`<div class="nh-turn-row__more">
                  <nh-button
                    size="sm"
                    variant="secondary"
                    label=${`Hiện thêm 10 (còn ${remaining})`}
                    ?loading=${this.loading}
                    @nh-click=${() => this._loadMore()}
                  ></nh-button>
                </div>`
              : nothing}
          </div>`
        : nothing}
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-turn-row": NhTurnRow;
  }
}
