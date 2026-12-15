import { html, nothing } from "lit";
import { apiDownloadUrl } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/popover";
import "../components/common/select";
import "../components/common/table";
import "../components/logs/attempt-list";
import type { NhAttemptItem } from "../components/logs/attempt-list";
import "../components/logs/tag-chip";
import {
  chainLabelForType,
  chainVariantForType,
  formatBridgeBadge,
  formatDateTime,
  formatErrorStageBadge,
  formatNumber,
  formatTokenBreakdown,
  formatVnd,
  truncateMiddle,
} from "../lib/format-vi";
import { icons } from "../lib/icons";
import { continuitySteps, isContinuityEvent, renderContinuityPanel, renderSkippedLegs } from "./screen-logs-continuity";
import { renderLimitBreakdownCard, shortSessionId } from "../lib/limit-usage";
import type { LogViewMode } from "../lib/toast-bus";
import type { LogsFilterState } from "../components/logs/filter-bar";
import type {
  DiagFilterState,
  DiagnosticEventItem,
  LogDiagnosticsResponse,
  LogRequestItem,
  SystemEventItem,
  SystemFilterState,
  WireStageSummary,
  WireTraceShape,
} from "./screen-logs-state";

const WIRE_TIMELINE_COMPACT_THRESHOLD = 12;

function aggregateWireTimeline(
  timeline: Array<{ ev: string; count: number }>,
): Array<{ ev: string; count: number }> {
  const counts = new Map<string, number>();
  for (const item of timeline) {
    const key = String(item.ev || "");
    const step = typeof item.count === "number" && item.count > 0 ? item.count : 1;
    counts.set(key, (counts.get(key) ?? 0) + step);
  }
  return Array.from(counts, ([ev, count]) => ({ ev, count }));
}

function renderWireStageCard(title: string, stage: WireStageSummary | undefined) {
  if (!stage) return nothing;
  const isErr = stage.schema_ok === false || (stage.anomalies?.length ?? 0) > 0;
  const stBadge = stage.skipped
    ? html`<nh-badge size="xs" variant="neutral" label="Bỏ qua"></nh-badge>`
    : isErr
      ? html`<nh-badge size="xs" variant="warning" label="Cảnh báo"></nh-badge>`
      : html`<nh-badge size="xs" variant="success" label="Hợp lệ"></nh-badge>`;
  const metaParts: string[] = [];
  if (typeof stage.message_count === "number") metaParts.push(`msgs=${stage.message_count}`);
  if (typeof stage.input_item_count === "number") metaParts.push(`inputs=${stage.input_item_count}`);
  if (typeof stage.content_count === "number") metaParts.push(`contents=${stage.content_count}`);
  if (typeof stage.tool_count === "number" && stage.tool_count > 0) metaParts.push(`tools=${stage.tool_count}`);
  if (stage.has_thinking_cfg) metaParts.push("thinking=on");
  if (typeof stage.frame_count === "number") metaParts.push(`frames=${stage.frame_count}`);
  if (typeof stage.terminal_seen === "boolean") metaParts.push(stage.terminal_seen ? "terminal=OK" : "thiếu terminal");
  if (typeof stage.status_code === "number" && stage.status_code > 0) metaParts.push(`HTTP ${stage.status_code}`);
  if (stage.error_class) metaParts.push(`err=${stage.error_class}`);
  if (typeof stage.choice_count === "number") metaParts.push(`choices=${stage.choice_count}`);
  if (typeof stage.candidate_count === "number") metaParts.push(`candidates=${stage.candidate_count}`);
  if (stage.stop_reason) metaParts.push(`stop=${stage.stop_reason}`);
  if (stage.status) metaParts.push(`status=${stage.status}`);
  if (stage.top_keys?.length) metaParts.push(`keys: ${stage.top_keys.slice(0, 6).join(", ")}`);
  const rawTimeline = stage.timeline ?? [];
  const primaryTimeline =
    rawTimeline.length > WIRE_TIMELINE_COMPACT_THRESHOLD ? aggregateWireTimeline(rawTimeline) : rawTimeline;
  const isGrouped = rawTimeline.length > WIRE_TIMELINE_COMPACT_THRESHOLD && primaryTimeline.length < rawTimeline.length;
  return html`<div class=${`nh-wire-stage${isErr ? " nh-wire-stage--err" : ""}`}>
    <div class="nh-wire-stage-top">
      <span>${title} ${stage.protocol ? html`<code>${stage.protocol}</code>` : nothing}</span>
      ${stBadge}
    </div>
    ${metaParts.length ? html`<div class="nh-wire-stage-meta">${metaParts.join(" · ")}</div>` : nothing}
    ${rawTimeline.length
      ? html`<div class="nh-wire-timeline">${primaryTimeline.map((t) => html`<span class="nh-wire-chip">${t.ev}${t.count > 1 ? ` ×${t.count}` : ""}</span>`)}</div>
          ${isGrouped
            ? html`<details class="nh-wire-timeline-raw">
                <summary>Gộp ${primaryTimeline.length} loại · Xem chuỗi gốc (${rawTimeline.length} bước)</summary>
                <div class="nh-wire-timeline nh-wire-timeline--raw">
                  ${rawTimeline.map((t) => html`<span class="nh-wire-chip">${t.ev}${t.count > 1 ? ` ×${t.count}` : ""}</span>`)}
                </div>
              </details>`
            : nothing}`
      : nothing}
  </div>`;
}

export function renderWireTracePanel(diagnostics: LogDiagnosticsResponse | null) {
  const events = diagnostics?.diagnostics ?? [];
  const wireEv = events.find((e) => e.event_code === "NH_WIRE_ANOMALY" || e.event_code === "NH_WIRE_TRACE");
  const otherDiags = events.filter((e) =>
    e.event_code !== "NH_WIRE_TRACE" && e.event_code !== "NH_WIRE_ANOMALY" && !isContinuityEvent(e));
  let ws: WireTraceShape | null = null;
  if (wireEv?.wire_shape) {
    if (typeof wireEv.wire_shape === "string") {
      try { ws = JSON.parse(wireEv.wire_shape) as WireTraceShape; } catch { ws = null; }
    } else {
      ws = wireEv.wire_shape;
    }
  }
  const anomCount = ws?.anomalies?.length ?? 0;
  const healedCount = ws?.healed_frames ?? 0;
  const isWireClean = Boolean(ws && ws.ok !== false && anomCount === 0 && healedCount === 0);

  return html`<div class="nh-stack">
    ${ws
      ? html`<div class="nh-wire-panel">
          <div class="nh-wire-head">
            <div class="nh-row-wrap" style="gap:0.375rem;">
              <strong>Kiểm tra Wire 4 chặng (Zero-Content)</strong>
              <nh-badge size="xs" variant="neutral" label=${ws.mode === "stream_sse" ? "SSE Stream" : "JSON"}></nh-badge>
              ${ws.error_stage?.label && ws.error_stage.code !== "ok"
                ? html`<nh-badge size="xs" variant="error" label=${ws.error_stage.label}></nh-badge>`
                : nothing}
            </div>
            <nh-badge
              size="xs"
              variant=${isWireClean ? "success" : "warning"}
              label=${isWireClean ? "Chuẩn Wire" : `⚠ ${anomCount} bất thường${healedCount > 0 ? ` · Tự vá ${healedCount} khung` : ""}`}
            ></nh-badge>
          </div>
          <div class="nh-wire-stages">
            ${renderWireStageCard("1. Client Req", ws.stages?.client_req)}
            ${renderWireStageCard("2. Upstream Req", ws.stages?.upstream_req)}
            ${renderWireStageCard("3. Upstream Res", ws.stages?.upstream_res)}
            ${renderWireStageCard("4. Client Res", ws.stages?.client_res)}
          </div>
          ${anomCount > 0
            ? html`<div class="nh-wire-anomalies">${(ws.anomalies ?? []).map((a) => html`<div><code>${a.stage || "wire"}</code>: <strong>${a.code}</strong> — ${a.detail}${a.healed ? " (Đã tự vá)" : ""}</div>`)}</div>`
            : nothing}
        </div>`
      : html`<p class="nh-kpi-sub">Chưa có bản ghi Wire Trace 4 chặng cho request này.</p>`}
    ${otherDiags.length > 0
      ? html`<nh-collapsible
          variant="details"
          heading=${`Sự kiện chẩn đoán khác (${otherDiags.length})`}
          .body=${html`<div class="nh-stack">${otherDiags.map((d) => html`<div class="nh-between"><span><code>${d.event_code}</code> · ${d.message_redacted || d.field || ""}</span><nh-badge size="xs" variant=${d.severity === "ERROR" ? "error" : d.severity === "WARNING" ? "warning" : "neutral"} label=${d.severity || "INFO"}></nh-badge></div>`)}</div>`}
        ></nh-collapsible>`
      : nothing}
  </div>`;
}

export function renderDetailDialogBody(opts: {
  detail: LogRequestItem;
  diagnostics: LogDiagnosticsResponse | null;
  allTags: string[];
  onToggleTag: (reqId: string, tag: string, add: boolean) => void;
  onQuickFilter: (patch: Partial<LogsFilterState>, desc: string) => void;
  onOpenLegInStudio: (legId: string) => void;
}) {
  const { detail: d, diagnostics, allTags, onToggleTag, onQuickFilter, onOpenLegInStudio } = opts;
  const pb = formatBridgeBadge(d.src_proto, d.protocol);
  const detStage = formatErrorStageBadge(d);
  const tb = formatTokenBreakdown(d.input_tokens, d.output_tokens, d.cached_tokens, d.cache_pct);
  const traceId = d.trace_id || diagnostics?.trace_id || "";
  const provId = d.provider_id || d.attempts?.[0]?.provider_id || "";
  const sessShort = shortSessionId(d.session_id);
  const events = continuitySteps(d.request_id, diagnostics);

  return html`<div class="nh-stack">
    <div class="nh-between">
      <span class="nh-row-wrap" style="gap:0.375rem;">
        <nh-badge size="xs" variant=${chainVariantForType(d.request_type)} label=${chainLabelForType(d.request_type)}></nh-badge>
        <span class="nh-kpi-sub">${formatDateTime(d.timestamp)}</span>
        <span>${d.client_label || d.client_id}</span>
        ${sessShort ? html`<code class="nh-sess-code" title=${`Session: ${d.session_id}`}>sess:${sessShort}</code>` : nothing}
        <code>${d.model_id}</code>
        ${pb ? html`<span title=${pb.title}><nh-badge size="xs" variant=${pb.bridged ? "info" : "neutral"} label=${pb.label}></nh-badge></span>` : nothing}
        <span>HTTP ${d.status_code}</span>
        ${detStage ? html`<span title=${detStage.title}><nh-badge size="xs" variant=${detStage.variant} label=${detStage.label}></nh-badge></span>` : nothing}
      </span>
      <span class="nh-row-wrap" style="gap:0.5rem;">
        <span class="nh-tok-cell" title=${tb.title}><span class="nh-tok-in">In ${tb.inputText}</span> <span class="nh-tok-sep">|</span> <span class="nh-tok-out">Out ${tb.outputText}</span> <span class="nh-tok-sep">|</span> <span class=${`nh-tok-cache${tb.hasCache ? " nh-tok-cache--hit" : ""}`}>Cache ${tb.cacheText} <span class="nh-tok-sep">|</span> ${tb.pctText}</span></span>
        <span>${formatVnd(d.cost_vnd)} · ${formatNumber(d.latency_ms)} ms</span>
      </span>
    </div>

    ${renderLimitBreakdownCard(d.limit_usage)}

    <div class="nh-logs-detail-actions" role="group" aria-label="Lọc nhanh từ request này">
      ${d.session_id ? html`<nh-button size="sm" variant="ghost" label="Lọc theo Session" @nh-click=${() => onQuickFilter({ sessionId: d.session_id }, `Session ${truncateMiddle(d.session_id, 14, 6, 4)}`)}></nh-button>` : nothing}
      ${d.turn_id ? html`<nh-button size="sm" variant="ghost" label="Lọc theo Turn" @nh-click=${() => onQuickFilter({ sessionId: d.session_id, turnId: d.turn_id }, `Turn ${truncateMiddle(d.turn_id, 14, 6, 4)}`)}></nh-button>` : nothing}
      ${traceId ? html`<nh-button size="sm" variant="ghost" label="Lọc theo Trace ID" @nh-click=${() => onQuickFilter({ traceId }, `Trace ${truncateMiddle(traceId, 14, 6, 4)}`)}></nh-button>` : nothing}
      ${d.client_id ? html`<nh-button size="sm" variant="ghost" label="Lọc theo Client" @nh-click=${() => onQuickFilter({ clientId: d.client_id }, `Client ${d.client_label || d.client_id}`)}></nh-button>` : nothing}
      ${provId ? html`<nh-button size="sm" variant="ghost" label="Lọc theo Provider" @nh-click=${() => onQuickFilter({ providerId: provId }, `Provider ${provId}`)}></nh-button>` : nothing}
      ${d.final_error_class ? html`<nh-button size="sm" variant="ghost" label="Lọc lỗi giống vậy" @nh-click=${() => onQuickFilter({ errorClass: d.final_error_class! }, `Lớp lỗi ${d.final_error_class}`)}></nh-button>` : nothing}
    </div>

    <nh-tag-chip
      mode="bar"
      .tags=${(d.tags ?? []).map((t) => t.tag)}
      .availableTags=${allTags}
      @nh-tag-add=${(e: CustomEvent<{ tag: string }>) => onToggleTag(d.request_id, e.detail.tag, true)}
      @nh-tag-remove=${(e: CustomEvent<{ tag: string }>) => onToggleTag(d.request_id, e.detail.tag, false)}
    ></nh-tag-chip>

    ${renderSkippedLegs(events)}
    <nh-attempt-list
      route-reason=${d.route_reason || ""}
      .attempts=${(d.attempts ?? []).map((a): NhAttemptItem => ({
        attemptNo: a.attempt_no,
        legId: a.leg_id,
        providerName: a.provider_id,
        modelId: a.model_id,
        srcProto: d.src_proto,
        dstProto: a.dst_proto,
        maskedKey: a.key_masked,
        statusCode: a.status_code,
        outcome: a.attempt_kind === "gate_blocked"
          ? "gate_blocked"
          : ((a.status_code && a.status_code >= 400) || Boolean(a.error_class) || Boolean(a.error_message) ? "error" : "ok"),
        latencyMs: a.latency_ms,
        scriptAction: a.script_action,
        gateReason: a.gate_reason,
        errorMessage: a.error_message,
        errorClass: a.error_class,
        attemptKind: a.attempt_kind,
      }))}
      @nh-attempt-filter-leg=${(e: CustomEvent<{ legId: string }>) => onQuickFilter({ legId: e.detail.legId }, `Leg ${e.detail.legId}`)}
      @nh-attempt-open-leg=${(e: CustomEvent<{ legId: string }>) => onOpenLegInStudio(e.detail.legId)}
    ></nh-attempt-list>
    ${renderContinuityPanel(events)}
    ${renderWireTracePanel(diagnostics)}
  </div>`;
}

export function renderExportDropdown(opts: {
  viewMode: LogViewMode;
  params: Record<string, string>;
  total: number;
}) {
  const { viewMode, params, total } = opts;
  const urlFor = (fmt: "jsonl" | "csv" | "json") =>
    apiDownloadUrl("/api/logs/export", { ...params, format: fmt, view: viewMode });

  const body = html`<div class="nh-logs-export-menu">
    <div class="nh-logs-export-menu__meta">Xuất theo bộ lọc (${formatNumber(total)} mục · ${viewMode})</div>
    <a class="nh-logs-export-menu__item" href=${urlFor("jsonl")} download=${`nh-router-logs-${viewMode}.jsonl`}>
      ${icons.download(13)} <span><strong>JSONL</strong> — Tối ưu cho AI Agent</span>
    </a>
    <a class="nh-logs-export-menu__item" href=${urlFor("csv")} download=${`nh-router-logs-${viewMode}.csv`}>
      ${icons.download(13)} <span><strong>CSV</strong> — Bảng tính Excel</span>
    </a>
    <a class="nh-logs-export-menu__item" href=${urlFor("json")} download=${`nh-router-logs-${viewMode}.json`}>
      ${icons.download(13)} <span><strong>JSON</strong> — Mảng JSON đầy đủ</span>
    </a>
  </div>`;

  return html`<nh-popover
    mode="dropdown"
    trigger-label="Xuất"
    trigger-size="sm"
    placement="bottom-end"
    .body=${body}
  ></nh-popover>`;
}

const SEV_OPTIONS = [
  { value: "DEBUG", label: "DEBUG" },
  { value: "INFO", label: "INFO" },
  { value: "WARNING", label: "WARNING" },
  { value: "ERROR", label: "ERROR" },
];

export function renderDiagnosticsView(opts: {
  filter: DiagFilterState;
  items: DiagnosticEventItem[];
  loading: boolean;
  onPatch: (p: Partial<DiagFilterState>) => void;
  onReset: () => void;
  onOpenRequest: (reqId: string) => void;
}) {
  const { filter: f, items, loading, onPatch, onReset, onOpenRequest } = opts;
  const hasAny = Object.entries(f).some(([k, v]) => String(v).trim() !== (k === "since" ? "1h" : ""));
  const set = (k: keyof DiagFilterState) => (e: CustomEvent<{ value: string }>) => onPatch({ [k]: e.detail.value } as Partial<DiagFilterState>);

  return html`<div class="nh-stack">
    <search class="nh-card nh-logs-subfilter" aria-label="Bộ lọc sự kiện chẩn đoán">
      <div class="nh-grid-4">
        <nh-form-field label="Tìm nhanh (q)" placeholder="event_code, message, field..." .value=${f.q} @nh-change=${set("q")}></nh-form-field>
        <nh-select label="Mức độ tối thiểu" empty-label="— Tất cả —" .options=${SEV_OPTIONS} .value=${f.minSeverity} @nh-change=${set("minSeverity")}></nh-select>
        <nh-form-field label="Event Code" placeholder="vd: NH_WIRE_ANOMALY" .value=${f.eventCode} @nh-change=${set("eventCode")}></nh-form-field>
        <nh-form-field label="Category" placeholder="vd: bridge_drift, wire_trace" .value=${f.category} @nh-change=${set("category")}></nh-form-field>
        <nh-form-field label="Request ID" placeholder="request_id" .value=${f.requestId} @nh-change=${set("requestId")}></nh-form-field>
        <nh-form-field label="Trace ID" placeholder="trace_id" .value=${f.traceId} @nh-change=${set("traceId")}></nh-form-field>
        <nh-form-field label="Leg ID" placeholder="vd: A-1" .value=${f.legId} @nh-change=${set("legId")}></nh-form-field>
        <nh-form-field label="Từ (since)" placeholder="24h / 7d / ISO" .value=${f.since} @nh-change=${set("since")}></nh-form-field>
      </div>
      ${hasAny ? html`<div class="nh-row-wrap"><nh-button size="sm" variant="secondary" label="Đặt lại lọc chẩn đoán" @nh-click=${onReset}></nh-button></div>` : nothing}
    </search>

    ${loading && items.length === 0
      ? html`<nh-loading variant="skeleton" preset="table-row" rows="5"></nh-loading>`
      : !loading && items.length === 0
        ? html`<nh-empty-state heading="Không có sự kiện chẩn đoán nào" description="Thử nới lỏng mức độ hoặc khoảng thời gian."></nh-empty-state>`
        : html`<div class="nh-card">
          <nh-table
            caption="Sự kiện chẩn đoán (Diagnostics)"
            sticky-first-col
            .rowKey=${(d: DiagnosticEventItem, idx: number) => String(d.id ?? `${d.event_code}-${idx}`)}
            .columns=${[
              { key: "ts_utc", label: "Thời gian", rowHeader: true, render: (d: DiagnosticEventItem) => html`<span class="nh-kpi-sub">${d.ts_utc || formatDateTime(d.timestamp)}</span>` },
              { key: "severity", label: "Mức độ", render: (d: DiagnosticEventItem) => html`<nh-badge size="xs" variant=${d.severity === "ERROR" ? "error" : d.severity === "WARNING" ? "warning" : "neutral"} label=${d.severity || "INFO"}></nh-badge>` },
              { key: "event_code", label: "Event Code", render: (d: DiagnosticEventItem) => html`<button type="button" class="nh-logs-clickable-cell" @click=${() => onPatch({ eventCode: d.event_code })}><code>${d.event_code}</code></button>` },
              { key: "category", label: "Phân loại", render: (d: DiagnosticEventItem) => d.category || "—" },
              { key: "request_id", label: "Request / Leg", render: (d: DiagnosticEventItem) => html`<span class="nh-row-wrap" style="gap:0.25rem;">
                ${d.request_id ? html`<button type="button" class="nh-link-btn" @click=${() => onOpenRequest(d.request_id!)}>${truncateMiddle(d.request_id, 14, 6, 4)}</button>` : "—"}
                ${d.leg_id ? html`<nh-badge size="xs" variant="neutral" label=${d.leg_id}></nh-badge>` : nothing}
              </span>` },
              { key: "message_redacted", label: "Chi tiết (Redacted)", render: (d: DiagnosticEventItem) => html`<span class="nh-kpi-sub">${d.message_redacted || d.field || "—"}</span>` },
            ]}
            .rows=${items}
          ></nh-table>
        </div>`}
  </div>`;
}

export function renderSystemView(opts: {
  filter: SystemFilterState;
  items: SystemEventItem[];
  loading: boolean;
  onPatch: (p: Partial<SystemFilterState>) => void;
  onReset: () => void;
}) {
  const { filter: f, items, loading, onPatch, onReset } = opts;
  const hasAny = Object.entries(f).some(([k, v]) => String(v).trim() !== (k === "since" ? "1h" : ""));
  const set = (k: keyof SystemFilterState) => (e: CustomEvent<{ value: string }>) => onPatch({ [k]: e.detail.value } as Partial<SystemFilterState>);

  return html`<div class="nh-stack">
    <search class="nh-card nh-logs-subfilter" aria-label="Bộ lọc sự kiện hệ thống">
      <div class="nh-grid-4">
        <nh-form-field label="Tìm nhanh (q)" placeholder="event_code, message..." .value=${f.q} @nh-change=${set("q")}></nh-form-field>
        <nh-select label="Mức độ tối thiểu" empty-label="— Tất cả —" .options=${SEV_OPTIONS} .value=${f.minSeverity} @nh-change=${set("minSeverity")}></nh-select>
        <nh-form-field label="Component" placeholder="vd: tray, snapshot, key_pool" .value=${f.component} @nh-change=${set("component")}></nh-form-field>
        <nh-form-field label="Event Code" placeholder="event_code" .value=${f.eventCode} @nh-change=${set("eventCode")}></nh-form-field>
        <nh-form-field label="Category" placeholder="category" .value=${f.category} @nh-change=${set("category")}></nh-form-field>
        <nh-form-field label="Từ (since)" placeholder="24h / 7d / ISO" .value=${f.since} @nh-change=${set("since")}></nh-form-field>
        <nh-form-field label="Đến (until)" placeholder="ISO hoặc relative" .value=${f.until} @nh-change=${set("until")}></nh-form-field>
      </div>
      ${hasAny ? html`<div class="nh-row-wrap"><nh-button size="sm" variant="secondary" label="Đặt lại lọc hệ thống" @nh-click=${onReset}></nh-button></div>` : nothing}
    </search>

    ${loading && items.length === 0
      ? html`<nh-loading variant="skeleton" preset="table-row" rows="5"></nh-loading>`
      : !loading && items.length === 0
        ? html`<nh-empty-state heading="Chưa có sự kiện hệ thống nào" description="Các sự kiện khởi động, nạp snapshot và quản trị sẽ hiển thị ở đây."></nh-empty-state>`
        : html`<div class="nh-card">
          <nh-table
            caption="Sự kiện hệ thống (System Events)"
            sticky-first-col
            .rowKey=${(s: SystemEventItem, idx: number) => String(s.id ?? `${s.event_code}-${idx}`)}
            .columns=${[
              { key: "ts_utc", label: "Thời gian", rowHeader: true, render: (s: SystemEventItem) => html`<span class="nh-kpi-sub">${s.ts_utc || formatDateTime(s.timestamp)}</span>` },
              { key: "severity", label: "Mức độ", render: (s: SystemEventItem) => html`<nh-badge size="xs" variant=${s.severity === "ERROR" ? "error" : s.severity === "WARNING" ? "warning" : "neutral"} label=${s.severity || "INFO"}></nh-badge>` },
              { key: "component", label: "Thành phần", render: (s: SystemEventItem) => s.component ? html`<button type="button" class="nh-logs-clickable-cell" @click=${() => onPatch({ component: s.component! })}><nh-badge size="xs" variant="info" label=${s.component}></nh-badge></button>` : "—" },
              { key: "event_code", label: "Event Code", render: (s: SystemEventItem) => html`<button type="button" class="nh-logs-clickable-cell" @click=${() => onPatch({ eventCode: s.event_code })}><code>${s.event_code}</code></button>` },
              { key: "category", label: "Phân loại", render: (s: SystemEventItem) => s.category || "—" },
              { key: "message_redacted", label: "Thông điệp", render: (s: SystemEventItem) => html`<span class="nh-kpi-sub">${s.message_redacted || "—"}</span>` },
            ]}
            .rows=${items}
          ></nh-table>
        </div>`}
  </div>`;
}
