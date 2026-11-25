import { LitElement, html, nothing, svg } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { formatNumber, formatPct, formatTokens } from "../../../lib/format-vi";
import "../../common/empty-state";
import "../../common/loading";
import { supportsFocusGroup } from "../../common/popover/nh-popover.positioning";
import {
  BOTTOM_CHART_GEO,
  TOP_CHART_GEO,
  buildPolylinePath,
  niceCeiling,
  xForIndex,
  yForValue,
  type NhChartPoint,
} from "./nh-chart.geometry";

export type NhChartMode = "requests" | "tokens";

const MODES: Array<{ id: NhChartMode; label: string }> = [
  { id: "requests", label: "Request & Độ trễ" },
  { id: "tokens", label: "Token & Cache" },
];

@customElement("nh-chart")
export class NhChart extends LitElement {
  @property({ attribute: false }) series: NhChartPoint[] = [];
  @property({ type: String }) mode: NhChartMode = "requests";
  @property({ type: Boolean }) loading = false;
  @property({ type: String, attribute: "empty-text" }) emptyText = "Chưa ghi nhận request nào trong khoảng thời gian đã chọn.";

  @state() private _activeIdx: number | null = null;

  protected createRenderRoot() {
    return this;
  }

  private _selectMode(next: NhChartMode): void {
    this.mode = next;
    this.dispatchEvent(new CustomEvent("nh-chart-mode", { bubbles: true, detail: { mode: next } }));
  }

  private _onTabKeydown(e: KeyboardEvent, idx: number): void {
    if (supportsFocusGroup()) return;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const nextIdx = e.key === "ArrowRight" ? (idx + 1) % MODES.length : (idx - 1 + MODES.length) % MODES.length;
    this._selectMode(MODES[nextIdx].id);
    queueMicrotask(() => this.querySelectorAll<HTMLButtonElement>(".nh-chart__tab")[nextIdx]?.focus());
  }

  private _onBandKeydown(e: KeyboardEvent, idx: number, total: number): void {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = Math.min(total - 1, idx + 1);
      this._activeIdx = next;
      this.querySelectorAll<SVGElement>(".nh-chart__band")[next]?.focus();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const prev = Math.max(0, idx - 1);
      this._activeIdx = prev;
      this.querySelectorAll<SVGElement>(".nh-chart__band")[prev]?.focus();
    }
  }

  render() {
    if (this.loading) {
      return html`<nh-loading variant="skeleton" preset="chart" rows="1" delay-ms="0"></nh-loading>`;
    }
    if (!this.series || this.series.length === 0) {
      return html`<nh-empty-state heading="Chưa có dữ liệu biểu đồ" description=${this.emptyText}></nh-empty-state>`;
    }

    const useFg = supportsFocusGroup();
    const isTokens = this.mode === "tokens";
    const topPrimary = this.series.map((p) => (isTokens ? (p.inputTok ?? 0) + (p.outputTok ?? 0) : p.requests));
    const topErrors = this.series.map((p) => p.errors);
    const cachePcts = this.series.map((p) => p.cachePct);
    const topMax = niceCeiling(Math.max(...topPrimary, ...topErrors, 1));

    const botPrimary = this.series.map((p) => (isTokens ? p.cacheReadTok ?? 0 : p.p50Ms ?? 0));
    const botSecondary = this.series.map((p) => (isTokens ? p.outputTok ?? 0 : p.p95Ms ?? 0));
    const botMax = niceCeiling(Math.max(...botPrimary, ...botSecondary, 10));

    const bandWidth = (TOP_CHART_GEO.width - TOP_CHART_GEO.padLeft - TOP_CHART_GEO.padRight) / Math.max(1, this.series.length);
    const activeIdx = this._activeIdx !== null && this._activeIdx >= 0 && this._activeIdx < this.series.length
      ? this._activeIdx
      : null;
    const activePoint = activeIdx !== null ? this.series[activeIdx] : null;
    const activeX = activeIdx !== null ? xForIndex(activeIdx, this.series.length, TOP_CHART_GEO) : null;
    const totalReq = this.series.reduce((s, p) => s + p.requests, 0);
    const totalErr = this.series.reduce((s, p) => s + p.errors, 0);
    const avgCache = this.series.reduce((s, p) => s + p.cachePct, 0) / this.series.length;

    return html`<div class="nh-chart" @mouseleave=${() => { this._activeIdx = null; }}>
      <div class="nh-chart__head">
        <div class="nh-chart__legend">
          <span class="nh-chart__legend-item"><span class="nh-chart__swatch nh-chart__swatch--req"></span>${isTokens ? "Token I/O" : "Requests"}</span>
          <span class="nh-chart__legend-item"><span class="nh-chart__swatch nh-chart__swatch--err"></span>Lỗi</span>
          <span class="nh-chart__legend-item"><span class="nh-chart__swatch nh-chart__swatch--cache"></span>Cache % (trục phải)</span>
          <span class="nh-chart__legend-item"><span class="nh-chart__swatch nh-chart__swatch--p95"></span>${isTokens ? "Output token" : "p95 ms"}</span>
        </div>
        <div class="nh-chart__tabs" focusgroup="tablist nomemory" role=${ifDefined(useFg ? undefined : "tablist")} aria-label="Chế độ biểu đồ">
          ${MODES.map((m, idx) => html`<button
            type="button"
            class=${`nh-chart__tab ${this.mode === m.id ? "nh-chart__tab--active" : ""}`}
            role=${ifDefined(useFg ? undefined : "tab")}
            aria-selected=${String(this.mode === m.id)}
            @click=${() => this._selectMode(m.id)}
            @keydown=${(e: KeyboardEvent) => this._onTabKeydown(e, idx)}
          >${m.label}</button>`)}
        </div>
      </div>

      <div class="nh-chart__panels">
        <svg class="nh-chart__svg" viewBox=${`0 0 ${TOP_CHART_GEO.width} ${TOP_CHART_GEO.height}`} role="img" aria-label="Biểu đồ lưu lượng và tỷ lệ cache">
          <line class="nh-chart__grid" x1=${TOP_CHART_GEO.padLeft} x2=${TOP_CHART_GEO.width - TOP_CHART_GEO.padRight} y1=${TOP_CHART_GEO.padTop} y2=${TOP_CHART_GEO.padTop} />
          <line class="nh-chart__grid" x1=${TOP_CHART_GEO.padLeft} x2=${TOP_CHART_GEO.width - TOP_CHART_GEO.padRight} y1=${TOP_CHART_GEO.height - TOP_CHART_GEO.padBottom} y2=${TOP_CHART_GEO.height - TOP_CHART_GEO.padBottom} />
          <text class="nh-chart__axis-label" x="4" y="16">${isTokens ? formatTokens(topMax) : formatNumber(topMax)}</text>
          <text class="nh-chart__axis-label" x="4" y=${TOP_CHART_GEO.height - TOP_CHART_GEO.padBottom}>0</text>
          <text class="nh-chart__axis-label" x=${TOP_CHART_GEO.width - 36} y="16">100%</text>
          <text class="nh-chart__axis-label" x=${TOP_CHART_GEO.width - 30} y=${TOP_CHART_GEO.height - TOP_CHART_GEO.padBottom}>0%</text>
          <path class="nh-chart__line nh-chart__line--req" d=${buildPolylinePath(topPrimary, topMax, TOP_CHART_GEO)} />
          <path class="nh-chart__line nh-chart__line--err" d=${buildPolylinePath(topErrors, topMax, TOP_CHART_GEO)} />
          <path class="nh-chart__line nh-chart__line--cache" d=${buildPolylinePath(cachePcts, 100, TOP_CHART_GEO)} />
          ${activeX !== null ? svg`<line class="nh-chart__crosshair" x1=${activeX} x2=${activeX} y1=${TOP_CHART_GEO.padTop} y2=${TOP_CHART_GEO.height - TOP_CHART_GEO.padBottom} />` : nothing}
          ${this.series.map((p, idx) => {
            const cx = xForIndex(idx, this.series.length, TOP_CHART_GEO);
            return svg`<rect
              class="nh-chart__band"
              x=${cx - bandWidth / 2}
              y="0"
              width=${Math.max(8, bandWidth)}
              height=${TOP_CHART_GEO.height}
              tabindex="0"
              aria-label=${`${p.label}: ${formatNumber(p.requests)} requests, ${formatNumber(p.errors)} lỗi, Cache ${formatPct(p.cachePct, 0)}`}
              @pointerenter=${() => { this._activeIdx = idx; }}
              @focus=${() => { this._activeIdx = idx; }}
              @keydown=${(e: KeyboardEvent) => this._onBandKeydown(e, idx, this.series.length)}
            />`;
          })}
        </svg>

        <svg class="nh-chart__svg" viewBox=${`0 0 ${BOTTOM_CHART_GEO.width} ${BOTTOM_CHART_GEO.height}`} role="img" aria-label=${isTokens ? "Biểu đồ token đọc cache" : "Biểu đồ độ trễ p50 và p95"}>
          <line class="nh-chart__grid" x1=${BOTTOM_CHART_GEO.padLeft} x2=${BOTTOM_CHART_GEO.width - BOTTOM_CHART_GEO.padRight} y1=${BOTTOM_CHART_GEO.height - BOTTOM_CHART_GEO.padBottom} y2=${BOTTOM_CHART_GEO.height - BOTTOM_CHART_GEO.padBottom} />
          <text class="nh-chart__axis-label" x="4" y="14">${isTokens ? formatTokens(botMax) : `${formatNumber(botMax)}ms`}</text>
          <path class="nh-chart__line nh-chart__line--p50" d=${buildPolylinePath(botPrimary, botMax, BOTTOM_CHART_GEO)} />
          <path class="nh-chart__line nh-chart__line--p95" d=${buildPolylinePath(botSecondary, botMax, BOTTOM_CHART_GEO)} />
          ${activeX !== null ? svg`<line class="nh-chart__crosshair" x1=${activeX} x2=${activeX} y1=${BOTTOM_CHART_GEO.padTop} y2=${BOTTOM_CHART_GEO.height - BOTTOM_CHART_GEO.padBottom} />` : nothing}
          ${this.series.filter((_, i) => i === 0 || i === this.series.length - 1 || i === Math.floor(this.series.length / 2)).map((p) => {
            const i = this.series.indexOf(p);
            const x = xForIndex(i, this.series.length, BOTTOM_CHART_GEO);
            return svg`<text class="nh-chart__axis-label" x=${x} y=${BOTTOM_CHART_GEO.height - 5} text-anchor="middle">${p.label}</text>`;
          })}
        </svg>

        ${activePoint && activeX !== null
          ? html`<div class="nh-chart__tooltip" role="status" style=${activeX > TOP_CHART_GEO.width / 2 ? "left: 3rem;" : "right: 3rem;"}>
              <div><strong>${activePoint.label}</strong></div>
              <div>Requests: ${formatNumber(activePoint.requests)} · Lỗi: ${formatNumber(activePoint.errors)}</div>
              <div>Cache: ${formatPct(activePoint.cachePct, 0)}</div>
              <div>p50: ${formatNumber(activePoint.p50Ms ?? 0)} ms · p95: ${formatNumber(activePoint.p95Ms ?? 0)} ms</div>
            </div>`
          : nothing}
      </div>

      <p class="nh-chart__summary">
        Tổng ${formatNumber(totalReq)} request · ${formatNumber(totalErr)} lỗi · Cache TB ${formatPct(avgCache, 0)}
      </p>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-chart": NhChart;
  }
}
