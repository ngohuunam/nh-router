import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { chainLabelForType, chainVariantForType, formatBridgeBadge, formatDurationCompact, formatNumber, formatPct, formatTokenBreakdown, formatTokens, formatVnd } from "../../../lib/format-vi";
import { icons } from "../../../lib/icons";
import { renderLimitPill, shortSessionId, type LimitUsageEntry } from "../../../lib/limit-usage";
import "../../common/badge";
import "../../common/button";
import { writeClipboardText } from "../../providers/masked-secret/nh-masked-secret.helpers";
import "../path-cell";
import type { NhPathHop } from "../path-cell";
import "../tag-chip";

export interface NhTurnChildRequest {
  id: string;
  timeText: string;
  timeTitle?: string;
  requestType: string;
  modelId: string;
  pathHops: NhPathHop[];
  finalError?: boolean;
  errorSnippet?: string;
  latencyMs: number;
  totalTokens: number;
  cachePct: number;
  status: "ok" | "error" | "recovered" | "gate_blocked";
  inputTokens?: number;
  outputTokens?: number;
  cachedTokens?: number;
  costVnd?: number;
  srcProto?: string;
  protocol?: string;
  errorStageLabel?: string;
  errorStageVariant?: "error" | "warning" | "neutral" | "info";
  driftCount?: number;
  gateBlocked?: boolean;
  limitUsage?: LimitUsageEntry[];
}

let turnRowSeq = 0;

@customElement("nh-turn-row")
export class NhTurnRow extends LitElement {
  @property({ type: String, attribute: "session-id" }) sessionId = "";
  @property({ type: String, attribute: "turn-id" }) turnId = "";
  @property({ type: String, attribute: "turn-label" }) turnLabel = "Turn";
  @property({ type: String, attribute: "time-text" }) timeText = "";
  @property({ type: String, attribute: "time-title" }) timeTitle = "";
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
  @property({ attribute: false }) requestTypes: string[] = [];
  @property({ type: String, attribute: "src-proto" }) srcProto = "";
  @property({ type: String }) protocol = "";
  @property({ type: Number, attribute: "input-tokens" }) inputTokens = 0;
  @property({ type: Number, attribute: "output-tokens" }) outputTokens = 0;
  @property({ type: Number, attribute: "cached-tokens" }) cachedTokens = 0;
  @property({ type: Number, attribute: "cost-vnd" }) costVnd: number | null = null;
  @property({ type: String, attribute: "error-stage-label" }) errorStageLabel = "";
  @property({ type: String, attribute: "error-stage-variant" }) errorStageVariant: "error" | "warning" | "neutral" | "info" = "error";
  @property({ type: String, attribute: "error-stage-title" }) errorStageTitle = "";
  @property({ type: Number, attribute: "drift-count" }) driftCount = 0;
  @property({ attribute: false }) limitUsage: LimitUsageEntry[] = [];
  @property({ type: Boolean, attribute: "hide-session" }) hideSession = false;

  @state() private _visibleLimit = 10;
  @state() private _copiedTurnId = false;
  private readonly _uid = ++turnRowSeq;
  private _copyTimer: ReturnType<typeof setTimeout> | null = null;

  protected createRenderRoot() { return this; }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    if (this._copyTimer) { clearTimeout(this._copyTimer); this._copyTimer = null; }
  }

  protected override willUpdate(changed: Map<PropertyKey, unknown>): void {
    if (changed.has("sessionId") || changed.has("turnId")) {
      this._visibleLimit = 10;
      this._copiedTurnId = false;
      if (this._copyTimer) { clearTimeout(this._copyTimer); this._copyTimer = null; }
    }
  }

  private async _copyTurnId(): Promise<void> {
    const id = this.turnId.trim();
    if (!id || !(await writeClipboardText(id))) return;
    this._copiedTurnId = true;
    this.dispatchEvent(new CustomEvent("nh-turn-id-copy", { bubbles: true, detail: { sessionId: this.sessionId, turnId: id } }));
    if (this._copyTimer) clearTimeout(this._copyTimer);
    this._copyTimer = setTimeout(() => { this._copiedTurnId = false; this._copyTimer = null; }, 1800);
  }

  private _toggle(): void {
    const next = !this.expanded;
    this.dispatchEvent(new CustomEvent("nh-turn-toggle", { bubbles: true, detail: { sessionId: this.sessionId, turnId: this.turnId, expanded: next } }));
    this.expanded = next;
  }

  private _loadMore(): void {
    const prevShown = Math.min(this.requests.length, this._visibleLimit);
    this._visibleLimit += 10;
    this.dispatchEvent(new CustomEvent("nh-turn-load-more", { bubbles: true, detail: { sessionId: this.sessionId, turnId: this.turnId, offset: prevShown, limit: 10 } }));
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
    const isInitialLoading = this.loading && this.requests.length === 0;
    const expectedSkeletonRows = Math.min(this._visibleLimit, Math.max(1, totalExpected));
    const showLoadingMore = isInitialLoading && totalExpected > this._visibleLimit;
    const showRealMore = !isInitialLoading && visibleChildren.length > 0 && remaining > 0;
    const st = this._statusMeta(this.status);
    const pb = formatBridgeBadge(this.srcProto, this.protocol);
    const hasBd = this.inputTokens > 0 || this.outputTokens > 0 || this.cachedTokens > 0;
    const tb = hasBd ? formatTokenBreakdown(this.inputTokens, this.outputTokens, this.cachedTokens, this.cachePct) : null;
    const reqCnt = this.requestCount || totalExpected;

    return html`<div class="nh-turn-row">
      <div class="nh-turn-row__summary">
        <div class="nh-turn-row__main">
          <span class="nh-turn-row__id-group">
            <button type="button" class="nh-turn-row__toggle" aria-expanded=${String(this.expanded)} aria-controls=${regionId} title=${this.turnId ? `Turn: ${this.turnId}` : this.turnLabel} @click=${() => this._toggle()}>
              <span aria-hidden="true">${this.expanded ? icons.chevronDown(13) : icons.chevronRight(13)}</span>
              <span class="nh-turn-row__label">${this.turnLabel}</span>
            </button>
            ${this.turnId.trim()
              ? html`<button type="button" class=${`nh-turn-row__copy-btn${this._copiedTurnId ? " nh-turn-row__copy-btn--copied" : ""}`} title=${this._copiedTurnId ? `Đã copy ${this.turnId}` : `Copy Turn ID: ${this.turnId}`} aria-label=${`Copy Turn ID ${this.turnId}`} @click=${(e: Event) => { e.stopPropagation(); void this._copyTurnId(); }}><span aria-hidden="true">${this._copiedTurnId ? icons.check(12) : icons.copy(12)}</span></button>`
              : nothing}
          </span>
          ${this.timeText ? html`<span class="nh-ts-inline nh-dense-ts" title=${this.timeTitle || this.timeText}>${this.timeText}</span>` : nothing}
          ${this.clientName ? html`<nh-badge size="xs" variant="info" label=${this.clientName}></nh-badge>` : nothing}
          ${!this.hideSession && shortSessionId(this.sessionId)
            ? html`<button type="button" class="nh-sess-chip" title=${`Lọc theo Session: ${this.sessionId}`} @click=${(e: Event) => { e.stopPropagation(); this.dispatchEvent(new CustomEvent("nh-turn-session-click", { bubbles: true, detail: { sessionId: this.sessionId } })); }}>#${shortSessionId(this.sessionId)}</button>`
            : nothing}
          ${this.requestTypes.map((rt) => html`<nh-badge size="xs" variant=${chainVariantForType(rt)} label=${chainLabelForType(rt)}></nh-badge>`)}
          ${pb ? html`<span title=${pb.title}><nh-badge size="xs" variant=${pb.bridged ? "info" : "neutral"} label=${pb.label}></nh-badge></span>` : nothing}
          <nh-badge size="xs" variant=${st.variant} label=${st.label}></nh-badge>
          ${this.errorStageLabel && this.errorStageLabel !== st.label ? html`<span title=${this.errorStageTitle}><nh-badge size="xs" variant=${this.errorStageVariant} label=${this.errorStageLabel}></nh-badge></span>` : nothing}
          ${this.driftCount > 0 ? html`<nh-badge size="xs" variant="warning" label=${`⚠ Wire (${this.driftCount})`}></nh-badge>` : nothing}
          ${this.tags.map((t) => html`<nh-tag-chip mode="chip" label=${t}></nh-tag-chip>`)}
        </div>
        <div class="nh-turn-row__metrics">
          <span title=${`${formatNumber(reqCnt)} request`}>${formatNumber(reqCnt)}r</span>
          ${renderLimitPill(this.limitUsage)}
          ${tb
            ? html`<span class="nh-tok-cell" title=${tb.title}><span class="nh-tok-in">In ${tb.inputText}</span> <span class="nh-tok-sep">|</span> <span class="nh-tok-out">Out ${tb.outputText}</span> <span class="nh-tok-sep">|</span> <span class=${`nh-tok-cache${tb.hasCache ? " nh-tok-cache--hit" : ""}`}>${tb.hasCache ? "⚡" : ""}${tb.pctText}</span></span>`
            : html`<span>${formatTokens(this.totalTokens)} tok</span><span>Cache ${formatPct(this.cachePct, 0)}</span>`}
          <span title=${`${formatNumber(this.latencyMs)} ms`}>${formatDurationCompact(this.latencyMs)}</span>
          ${this.costVnd !== null ? html`<strong class="nh-turn-row__cost">${formatVnd(this.costVnd)}</strong>` : nothing}
        </div>
      </div>

      ${this.expanded
        ? html`<div id=${regionId} class="nh-turn-row__children">
            ${isInitialLoading
              ? html`<span class="sr-only" role="status">Đang tải dữ liệu</span>${Array.from(
                  { length: expectedSkeletonRows },
                  () => html`<div class="nh-skeleton nh-turn-row__child-skeleton" aria-hidden="true"></div>`,
                )}`
              : visibleChildren.length === 0
                ? html`<p class="nh-kpi-sub" style="margin:0.25rem 0;">Chưa có request nào khớp bộ lọc trong lượt này.</p>`
                : visibleChildren.map((c) => {
                    const cs = this._statusMeta(c.status);
                    const cpb = formatBridgeBadge(c.srcProto, c.protocol);
                    const hasChildBd = c.inputTokens !== undefined || c.outputTokens !== undefined || c.cachedTokens !== undefined;
                    const ctb = hasChildBd ? formatTokenBreakdown(c.inputTokens, c.outputTokens, c.cachedTokens, c.cachePct) : null;
                    return html`<div
                      role="button"
                      tabindex="0"
                      class="nh-turn-row__child-btn"
                      @click=${() => this.dispatchEvent(new CustomEvent("nh-turn-request-select", { bubbles: true, detail: { requestId: c.id } }))}
                      @keydown=${(e: KeyboardEvent) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          this.dispatchEvent(new CustomEvent("nh-turn-request-select", { bubbles: true, detail: { requestId: c.id } }));
                        }
                      }}
                    >
                      <span class="nh-turn-row__main">
                        <span class="nh-ts-inline" title=${c.timeTitle || c.timeText}>${c.timeText}</span>
                        <nh-badge size="xs" variant=${chainVariantForType(c.requestType)} label=${chainLabelForType(c.requestType)}></nh-badge>
                        <code class="nh-turn-row__model" title=${c.modelId}>${c.modelId}</code>
                        ${cpb ? html`<span title=${cpb.title}><nh-badge size="xs" variant=${cpb.bridged ? "info" : "neutral"} label=${cpb.label}></nh-badge></span>` : nothing}
                        <nh-path-cell .hops=${c.pathHops} ?gate-blocked=${Boolean(c.gateBlocked || c.status === "gate_blocked")} ?final-error=${Boolean(c.finalError)} error-snippet=${c.errorSnippet || ""}></nh-path-cell>
                        ${renderLimitPill(c.limitUsage)}
                        ${c.errorStageLabel && c.errorStageLabel !== cs.label ? html`<nh-badge size="xs" variant=${c.errorStageVariant ?? "error"} label=${c.errorStageLabel}></nh-badge>` : nothing}
                        ${(c.driftCount ?? 0) > 0 ? html`<nh-badge size="xs" variant="warning" label=${`⚠ Wire (${c.driftCount})`}></nh-badge>` : nothing}
                      </span>
                      <span class="nh-turn-row__metrics">
                        ${ctb
                          ? html`<span class="nh-tok-cell" title=${ctb.title}><span class="nh-tok-in">In ${ctb.inputText}</span> <span class="nh-tok-sep">|</span> <span class="nh-tok-out">Out ${ctb.outputText}</span> <span class="nh-tok-sep">|</span> <span class=${`nh-tok-cache${ctb.hasCache ? " nh-tok-cache--hit" : ""}`}>${ctb.hasCache ? "⚡" : ""}${ctb.pctText}</span></span>`
                          : html`<span>${formatTokens(c.totalTokens)} tok</span><span>Cache ${formatPct(c.cachePct, 0)}</span>`}
                        <span title=${`${formatNumber(c.latencyMs)} ms`}>${formatDurationCompact(c.latencyMs)}</span>
                        ${typeof c.costVnd === "number" ? html`<strong class="nh-turn-row__cost">${formatVnd(c.costVnd)}</strong>` : nothing}
                        <nh-badge size="xs" variant=${cs.variant} label=${cs.label}></nh-badge>
                      </span>
                    </div>`;
                  })}
            ${showLoadingMore
              ? html`<div class="nh-turn-row__more"><div class="nh-skeleton nh-turn-row__more-skeleton" aria-hidden="true"></div></div>`
              : showRealMore
                ? html`<div class="nh-turn-row__more"><nh-button size="sm" variant="secondary" label=${`Hiện thêm 10 (còn ${remaining})`} ?loading=${this.loading} @nh-click=${() => this._loadMore()}></nh-button></div>`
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
