import { html } from "lit";
import "../components/logs/path-cell";
import "../components/logs/turn-row";
import "../components/logs/attempt-list";
import "../components/logs/tag-chip";
import "../components/logs/pagination";
import "../components/clients/assign-cell";
import "../components/app/command-palette";
import "../components/dashboard/chart";
import { DEMO_CHART_SERIES, DEMO_TURN_CHILDREN, type ShowcaseCtx } from "./showcase-data";

export function renderLogsClientsDashboardStage(activeId: string, ctx: ShowcaseCtx) {
  if (activeId === "path-cell") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">ĐỐI LẬP — CHUỖI THƯỜNG / NÉN >3 CHẶNG / CỔNG CHẶN / FINAL ERROR</h3>
        <div class="sc-grid-2">
          <div class="sc-card" style="display:flex;flex-direction:column;gap:0.75rem;">
            <nh-path-cell .hops=${[{ legId: "A-1", status: "ok" }]}></nh-path-cell>
            <nh-path-cell .hops=${[{ legId: "A-1", status: "error" }, { legId: "B-1", status: "cooldown" }, { legId: "C-1", status: "ok" }, { legId: "D-1", status: "ok" }]}></nh-path-cell>
          </div>
          <div class="sc-card" style="display:flex;flex-direction:column;gap:0.75rem;">
            <nh-path-cell .hops=${[]} gate-blocked gate-reason="thiếu VISION"></nh-path-cell>
            <nh-path-cell .hops=${[{ legId: "A-1", status: "error" }, { legId: "B-1", status: "error" }]} final-error error-snippet="HTTP 502 Bad Gateway — hết leg dự phòng trong chuỗi"></nh-path-cell>
          </div>
        </div>
      </div>
    `;
  }

  if (activeId === "turn-row") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">TURN ROW — BUNG TRỰC TIẾP TRONG LUỒNG TRANG THEO LÔ 10 DÒNG</h3>
        <nh-turn-row
          session-id="sess-demo"
          turn-id="turn-12"
          turn-label="#12 · Tái cấu trúc bảng SQL"
          client-name="Claude Code"
          request-count="13"
          total-child-count="13"
          total-tokens="48200"
          cache-pct="46"
          latency-ms="3420"
          status="recovered"
          .tags=${["refactor", "cache-hit"]}
          .requests=${DEMO_TURN_CHILDREN}
          ?expanded=${ctx.turnExpanded}
          @nh-turn-toggle=${(e: CustomEvent) => ctx.updateState({ turnExpanded: e.detail.expanded })}
          @nh-turn-load-more=${(e: CustomEvent) => ctx.setLog(`nh-turn-load-more: offset=${e.detail.offset}`)}
          @nh-turn-request-select=${(e: CustomEvent) => ctx.setLog(`nh-turn-request-select: ${e.detail.requestId}`)}
        ></nh-turn-row>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "attempt-list") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">DANH SÁCH CHẶNG THỬ (ATTEMPTS) + COPY JSON</h3>
        <nh-attempt-list
          route-reason="Leg A-1 lỗi HTTP 502 — script Chuẩn chuyển tiếp sang Leg B-1."
          .attempts=${[
            { attemptNo: 1, legId: "A-1", providerName: "Anthropic Direct", modelId: "claude-sonnet-4", maskedKey: "sk-••1a2b", statusCode: 502, outcome: "error", latencyMs: 610, scriptAction: "next_leg", errorMessage: "upstream 502 Bad Gateway" },
            { attemptNo: 2, legId: "B-1", providerName: "OpenAI", modelId: "gpt-4o", maskedKey: "sk-••9z8x", statusCode: 200, outcome: "ok", latencyMs: 340 },
          ]}
          @nh-attempt-filter-leg=${(e: CustomEvent) => ctx.setLog(`nh-attempt-filter-leg: ${e.detail.legId}`)}
          @nh-attempt-open-leg=${(e: CustomEvent) => ctx.setLog(`nh-attempt-open-leg: ${e.detail.legId}`)}
        ></nh-attempt-list>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "tag-chip") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">ĐỐI LẬP — CHIP ĐƠN VS THANH GẮN TAG CÓ POPOVER THÊM/BỚT</h3>
        <div class="sc-grid-2">
          <div class="sc-card sc-row">
            <nh-tag-chip mode="chip" label="bug-502"></nh-tag-chip>
            <nh-tag-chip mode="chip" label="cache-hit"></nh-tag-chip>
            <nh-tag-chip mode="chip" label="slow-upstream"></nh-tag-chip>
          </div>
          <div class="sc-card">
            <nh-tag-chip
              mode="bar"
              .tags=${ctx.tagsDemo}
              .availableTags=${["bug-502", "cache-hit", "high-cost", "slow-upstream", "prod"]}
              @nh-tag-add=${(e: CustomEvent) => {
                const t = e.detail.tag as string;
                if (!ctx.tagsDemo.includes(t)) ctx.updateState({ tagsDemo: [...ctx.tagsDemo, t] });
                ctx.setLog(`nh-tag-add: ${t}`);
              }}
              @nh-tag-remove=${(e: CustomEvent) => {
                ctx.updateState({ tagsDemo: ctx.tagsDemo.filter((x) => x !== e.detail.tag) });
                ctx.setLog(`nh-tag-remove: ${e.detail.tag}`);
              }}
            ></nh-tag-chip>
          </div>
        </div>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "assign-cell") {
    const tpls = [
      { value: "tpl-std", label: "Chuẩn" },
      { value: "tpl-fast", label: "Tiết kiệm" },
      { value: "tpl-vis", label: "Vision Pro" },
    ];
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">ĐỐI LẬP — TEXT_TOOL BẮT BUỘC VS VISION TÙY CHỌN (CÓ/KHÔNG CHẤM NHÁP)</h3>
        <div class="sc-grid-2">
          <div class="sc-card">
            <div class="sc-caption" style="margin-bottom:0.375rem;">TEXT_TOOL của Cursor (CẤM "— chưa nối")</div>
            <nh-assign-cell client-id="c1" client-name="Cursor" request-type="TEXT_TOOL" .value=${ctx.assignReqVal} .options=${tpls} ?changed=${ctx.assignReqVal !== "tpl-std"} @nh-assign-change=${(e: CustomEvent) => { ctx.updateState({ assignReqVal: e.detail.templateId }); ctx.setLog(`assign TEXT_TOOL -> ${e.detail.templateId}`); }}></nh-assign-cell>
          </div>
          <div class="sc-card">
            <div class="sc-caption" style="margin-bottom:0.375rem;">VISION của Cursor (Cho phép "— chưa nối")</div>
            <nh-assign-cell client-id="c1" client-name="Cursor" request-type="VISION" .value=${ctx.assignOptVal} .options=${tpls} ?changed=${ctx.assignOptVal !== ""} @nh-assign-change=${(e: CustomEvent) => { ctx.updateState({ assignOptVal: e.detail.templateId }); ctx.setLog(`assign VISION -> ${e.detail.templateId || "(chưa nối)"}`); }}></nh-assign-cell>
          </div>
        </div>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "command-palette") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">HỘP LỆNH NHANH ⌘K (§AB — NATIVE DIALOG WIDE + IME SAFE)</h3>
        <nh-button variant="primary" label="Mở Hộp lệnh nhanh (⌘K)" @nh-click=${() => ctx.updateState({ paletteOpen: true })}></nh-button>
        <nh-command-palette
          ?open=${ctx.paletteOpen}
          @close=${() => ctx.updateState({ paletteOpen: false })}
          @nh-palette-navigate=${(e: CustomEvent) => ctx.setLog(`nh-palette-navigate: ${e.detail.tab}`)}
          @nh-palette-action=${(e: CustomEvent) => ctx.setLog(`nh-palette-action: ${e.detail.action}`)}
        ></nh-command-palette>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "pagination") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">PHÂN TRANG ĐẦY ĐỦ + PILL DÒNG MỚI (§AD)</h3>
        <div class="sc-card">
          <nh-pagination
            page=${ctx.pageDemo}
            page-size=${ctx.pageSizeDemo}
            total="1240"
            new-rows-count="6"
            @nh-page-change=${(e: CustomEvent) => { ctx.updateState({ pageDemo: e.detail.page }); ctx.setLog(`nh-page-change: trang ${e.detail.page}`); }}
            @nh-page-size-change=${(e: CustomEvent) => { ctx.updateState({ pageSizeDemo: e.detail.pageSize, pageDemo: 1 }); ctx.setLog(`nh-page-size-change: ${e.detail.pageSize}`); }}
          ></nh-pagination>
        </div>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">BIỂU ĐỒ 2 TẦNG ĐỒNG BỘ (§AF — HOVER / TAB TRÊN CÁC ĐIỂM)</h3>
      <div class="sc-card">
        <nh-chart .series=${DEMO_CHART_SERIES} .mode=${ctx.chartMode} @nh-chart-mode=${(e: CustomEvent) => ctx.updateState({ chartMode: e.detail.mode })}></nh-chart>
      </div>
    </div>
    <div class="sc-section">
      <h3 class="sc-section-title">TRẠNG THÁI ĐANG NẠP VS TRỐNG</h3>
      <div class="sc-grid-2">
        <div class="sc-card"><nh-chart loading></nh-chart></div>
        <div class="sc-card"><nh-chart .series=${[]}></nh-chart></div>
      </div>
    </div>
  `;
}
