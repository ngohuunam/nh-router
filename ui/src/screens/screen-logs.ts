import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { apiDelete, apiDownloadUrl, apiGet, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import "../components/common/dialog";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/loading";
import "../components/common/quick-filter";
import "../components/common/segmented";
import "../components/common/select";
import "../components/common/table";
import "../components/logs/attempt-list";
import type { NhAttemptItem } from "../components/logs/attempt-list";
import "../components/logs/pagination";
import "../components/logs/path-cell";
import type { NhPathHop } from "../components/logs/path-cell";
import "../components/logs/tag-chip";
import "../components/logs/turn-row";
import type { NhTurnChildRequest } from "../components/logs/turn-row";
import {
  calcCachePct,
  chainLabelForType,
  chainVariantForType,
  formatBridgeBadge,
  formatDate,
  formatDateTime,
  formatErrorStageBadge,
  formatNumber,
  formatPct,
  formatTime,
  formatTokenBreakdown,
  formatTurnErrorStageBadge,
  formatVnd,
  truncateMiddle,
} from "../lib/format-vi";
import { icons } from "../lib/icons";
import { navigateTo, pushToast } from "../lib/toast-bus";
import { writeClipboardText } from "../components/providers/masked-secret/nh-masked-secret.helpers";

interface LogRequestItem {
  request_id: string;
  session_id: string;
  turn_id: string;
  timestamp: number;
  client_id: string;
  client_label: string;
  request_type: string;
  model_id: string;
  src_proto?: string;
  protocol?: string;
  path_summary: string;
  outcome_category: string;
  status_code: number;
  latency_ms: number;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_vnd: number;
  cache_pct: number | null;
  final_error_class?: string;
  final_error_message: string;
  warning_count?: number;
  drift_count?: number;
  route_reason?: string;
  tags?: Array<{ tag: string }>;
  attempts?: Array<{ attempt_no: number; leg_id: string; provider_id?: string; model_id?: string; dst_proto?: string; key_masked?: string; status_code?: number; attempt_kind?: string; error_class?: string; latency_ms?: number; script_action?: string; gate_reason?: string; error_message?: string }>;
}

interface LogTurnItem {
  session_id: string;
  turn_id: string;
  started_at: number;
  client_id: string;
  client_label: string;
  request_count: number;
  request_types?: string[];
  src_proto?: string;
  protocol?: string;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  total_tokens?: number;
  latency_ms?: number;
  cost_vnd: number;
  cache_pct: number | null;
  turn_status: "ok" | "error";
  recovered_count: number;
  warning_count?: number;
  drift_count?: number;
  error_classes?: string[];
  gate_blocked_count?: number;
  client_4xx_count?: number;
  unassigned_count?: number;
  client_disabled_count?: number;
  disconnected_count?: number;
  tags?: Array<{ tag: string }>;
}

interface WireAnomalyItem {
  stage?: string;
  code: string;
  detail: string;
  healed?: boolean;
}

interface WireStageSummary {
  protocol?: string;
  kind?: string;
  skipped?: boolean;
  schema_ok?: boolean;
  top_keys?: string[];
  message_count?: number;
  input_item_count?: number;
  content_count?: number;
  tool_count?: number;
  has_thinking_cfg?: boolean;
  stream?: boolean | null;
  frame_count?: number;
  timeline?: Array<{ ev: string; count: number }>;
  terminal_seen?: boolean;
  status_code?: number;
  error_class?: string;
  choice_count?: number;
  stop_reason?: string;
  status?: string;
  candidate_count?: number;
  anomalies?: WireAnomalyItem[];
}

interface WireTraceShape {
  mode?: "stream_sse" | "json";
  src_proto?: string;
  dst_proto?: string;
  error_stage?: { code?: string; label?: string; source?: string };
  stages?: {
    client_req?: WireStageSummary;
    upstream_req?: WireStageSummary;
    upstream_res?: WireStageSummary;
    client_res?: WireStageSummary;
  };
  anomalies?: WireAnomalyItem[];
  healed_frames?: number;
  ok?: boolean;
}

interface DiagnosticEventItem {
  id?: number;
  ts_utc?: string;
  severity?: string;
  category?: string;
  event_code: string;
  source?: string;
  field?: string;
  spec_ref?: string;
  message_redacted?: string;
  wire_shape?: WireTraceShape | string | null;
}

interface LogDiagnosticsResponse {
  request_id: string;
  trace_id?: string;
  diagnostics?: DiagnosticEventItem[];
  summary?: Record<string, unknown>;
}

function parseHops(summary: string, finalErr: boolean): NhPathHop[] {
  const parts = (summary || "").split("->").map((s) => s.trim()).filter(Boolean);
  return parts.map((legId, idx) => ({
    legId,
    status: legId.includes("(gate)")
      ? "gate-blocked"
      : (finalErr || idx < parts.length - 1 ? "error" : "ok"),
  }));
}

@customElement("nh-screen-logs")
export class NhScreenLogs extends LitElement {
  @property({ type: String }) initialLegId = "";
  @property({ type: String }) initialFilter = "";
  @property({ type: String }) initialView: "requests" | "turns" | "" = "";
  @property({ type: String }) openRequestId = "";
  @property({ type: String }) openTurnKey = "";
  @property({ type: Number }) refreshTick = 0;

  @state() private viewMode: "requests" | "turns" = "requests";
  @state() private q = "";
  @state() private outcome = "";
  @state() private legId = "";
  @state() private cacheStatus = "";
  @state() private requestType = "";
  @state() private page = 1;
  @state() private pageSize = 50;
  @state() private total = 0;
  @state() private summary: Record<string, number> = {};
  @state() private requests: LogRequestItem[] = [];
  @state() private turns: LogTurnItem[] = [];
  @state() private allTags: string[] = [];
  @state() private loading = true;
  @state() private error = "";
  @state() private newRowsCount = 0;
  @state() private detail: LogRequestItem | null = null;
  @state() private diagnostics: LogDiagnosticsResponse | null = null;
  @state() private copiedReqId = "";
  @state() private turnChildren: Record<string, { items: NhTurnChildRequest[]; total: number; loading: boolean }> = {};
  @state() private expandedTurns: Record<string, boolean> = {};

  private _pendingOpenRequestId = "";
  private _pendingOpenTurnKey = "";
  private _lastConsumedReqId = "";
  private _lastConsumedTurnKey = "";
  private _reloadAfterUpdate = false;
  private _loadSeq = 0;
  private _detailSeq = 0;
  private _nextTurnChildSeq = 0;
  private _turnChildSeq: Record<string, number> = {};
  private _reqCopyTimer: ReturnType<typeof setTimeout> | null = null;

  protected createRenderRoot() { return this; }

  connectedCallback() {
    super.connectedCallback();
    if (this.initialLegId) this.legId = this.initialLegId;
    if (this.initialFilter) this.outcome = this.initialFilter;
    if (this.initialView === "requests" || this.initialView === "turns") this.viewMode = this.initialView;
    else if (this.openTurnKey) this.viewMode = "turns";
    if (this.openRequestId && this.openRequestId !== this._lastConsumedReqId) {
      this._pendingOpenRequestId = this.openRequestId;
    }
    if (this.openTurnKey && this.openTurnKey !== this._lastConsumedTurnKey) {
      this._pendingOpenTurnKey = this.openTurnKey;
    }
    window.addEventListener("nh-sse-event", this._onSse);
    void this._load(true);
    void apiGet<{ tags: Array<{ tag: string }> }>("/api/logs/tags").then((r) => { this.allTags = (r.tags ?? []).map((t) => t.tag); }).catch(() => undefined);
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._loadSeq += 1;
    this._detailSeq += 1;
    this._turnChildSeq = {};
    if (this._reqCopyTimer) {
      clearTimeout(this._reqCopyTimer);
      this._reqCopyTimer = null;
    }
    window.removeEventListener("nh-sse-event", this._onSse);
  }

  protected willUpdate(changed: PropertyValues<this>) {
    if (!this.hasUpdated) return;
    if (changed.has("initialView") && (this.initialView === "requests" || this.initialView === "turns") && this.viewMode !== this.initialView) {
      this.viewMode = this.initialView;
      this.page = 1;
      if (this.viewMode !== "turns") {
        this._turnChildSeq = {};
        if (Object.keys(this.turnChildren).length > 0) this.turnChildren = {};
      }
      this._reloadAfterUpdate = true;
    }
    if (changed.has("initialLegId") && this.legId !== this.initialLegId) {
      this.legId = this.initialLegId;
      this.page = 1;
      this._reloadAfterUpdate = true;
    }
    if (changed.has("initialFilter") && this.outcome !== this.initialFilter) {
      this.outcome = this.initialFilter;
      this.page = 1;
      this._reloadAfterUpdate = true;
    }
    if (changed.has("openRequestId") && this.openRequestId && this.openRequestId !== this._lastConsumedReqId) {
      this._pendingOpenRequestId = this.openRequestId;
    }
    if (changed.has("openTurnKey") && this.openTurnKey && this.openTurnKey !== this._lastConsumedTurnKey) {
      this._pendingOpenTurnKey = this.openTurnKey;
      if (!this.initialView && this.viewMode !== "turns") {
        this.viewMode = "turns";
        this.page = 1;
        this._reloadAfterUpdate = true;
      }
    }
  }

  protected updated(changed: PropertyValues<this>) {
    const reload = this._reloadAfterUpdate;
    this._reloadAfterUpdate = false;
    if (reload || (changed.has("refreshTick") && changed.get("refreshTick") !== undefined)) {
      void this.updateComplete.then(() => this._load(reload));
    } else if (!this.loading && (this._pendingOpenRequestId || this._pendingOpenTurnKey)) {
      void this.updateComplete.then(() => this._consumePendingDeepLinks());
    }
  }

  private _refreshTurnChildrenOnSse(): void {
    if (this.viewMode !== "turns") {
      this._turnChildSeq = {};
      if (Object.keys(this.turnChildren).length > 0) this.turnChildren = {};
      return;
    }
    const next: typeof this.turnChildren = {};
    const toReload: Array<[string, string]> = [];
    for (const [key, isExpanded] of Object.entries(this.expandedTurns)) {
      if (!isExpanded) continue;
      if (this.turnChildren[key]) next[key] = this.turnChildren[key];
      const sepIdx = key.indexOf("::");
      const sid = sepIdx >= 0 ? key.slice(0, sepIdx) : "";
      const tid = sepIdx >= 0 ? key.slice(sepIdx + 2) : "";
      if (sid && tid) toReload.push([sid, tid]);
    }
    this._turnChildSeq = {};
    this.turnChildren = next;
    for (const [sid, tid] of toReload) {
      void this._loadTurnChildren(sid, tid, 0);
    }
  }

  private _onSse = (e: Event) => {
    if ((e as CustomEvent<{ ev: string }>).detail?.ev === "request_logged") {
      if (this.page === 1) void this._load(false);
      else this.newRowsCount += 1;
      this._refreshTurnChildrenOnSse();
    }
  };

  private _filterParams(): Record<string, string> {
    return {
      q: this.q.trim(),
      outcome: this.outcome,
      leg_id: this.legId.trim(),
      cache_status: this.cacheStatus,
      request_type: this.requestType,
    };
  }

  private async _load(showSkeleton: boolean): Promise<void> {
    const seq = ++this._loadSeq;
    const targetView = this.viewMode;
    if (showSkeleton) this.loading = true;
    this.error = "";
    let loadedOk = false;
    try {
      const qs = new URLSearchParams({ page: String(this.page), page_size: String(this.pageSize) });
      for (const [k, v] of Object.entries(this._filterParams())) if (v) qs.set(k, v);
      const endpoint = targetView === "requests" ? `/api/logs/requests?${qs}` : `/api/logs/turns?${qs}`;
      const res = await apiGet<{ total: number; summary: Record<string, number>; items: unknown[] }>(endpoint);
      if (seq !== this._loadSeq || targetView !== this.viewMode) return;
      this.total = res.total ?? 0;
      this.summary = res.summary ?? {};
      if (targetView === "requests") this.requests = (res.items ?? []) as LogRequestItem[];
      else {
        this.turns = (res.items ?? []) as LogTurnItem[];
        for (const t of this.turns) {
          const key = `${t.session_id}::${t.turn_id}`;
          if (this.expandedTurns[key] && !this.turnChildren[key]) {
            void this._loadTurnChildren(t.session_id, t.turn_id, 0);
          }
        }
      }
      this.newRowsCount = 0;
      loadedOk = true;
    } catch (err) {
      if (seq !== this._loadSeq || targetView !== this.viewMode) return;
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      if (seq === this._loadSeq) this.loading = false;
    }
    if (loadedOk && seq === this._loadSeq && targetView === this.viewMode) {
      await this.updateComplete;
      if (seq === this._loadSeq && targetView === this.viewMode) {
        await this._consumePendingDeepLinks();
      }
    }
  }

  private async _consumePendingDeepLinks(): Promise<void> {
    const reqId = this._pendingOpenRequestId;
    const turnKey = this._pendingOpenTurnKey;
    if (!reqId && !turnKey) return;
    this._pendingOpenRequestId = "";
    this._pendingOpenTurnKey = "";
    if (reqId) this._lastConsumedReqId = reqId;
    if (turnKey) this._lastConsumedTurnKey = turnKey;
    this.dispatchEvent(new CustomEvent("nh-logs-nav-consumed", { bubbles: true }));
    if (reqId) {
      await this._openDetail(reqId);
    } else if (turnKey) {
      const sepIdx = turnKey.indexOf("::");
      const sid = sepIdx >= 0 ? turnKey.slice(0, sepIdx) : "";
      const tid = sepIdx >= 0 ? turnKey.slice(sepIdx + 2) : turnKey;
      if (sid && tid) {
        this.expandedTurns = { ...this.expandedTurns, [turnKey]: true };
        await this._loadTurnChildren(sid, tid, 0);
      }
    }
  }

  private async _openDetail(requestId: string): Promise<void> {
    const seq = ++this._detailSeq;
    this.diagnostics = null;
    this.copiedReqId = "";
    if (this._reqCopyTimer) {
      clearTimeout(this._reqCopyTimer);
      this._reqCopyTimer = null;
    }
    try {
      const encId = encodeURIComponent(requestId);
      const [detRes, diagRes] = await Promise.allSettled([
        apiGet<LogRequestItem>(`/api/logs/requests/${encId}`),
        apiGet<LogDiagnosticsResponse>(`/api/logs/requests/${encId}/diagnostics`),
      ]);
      if (seq !== this._detailSeq) return;
      if (detRes.status === "rejected") throw detRes.reason;
      this.detail = detRes.value;
      this.diagnostics = diagRes.status === "fulfilled" ? diagRes.value : null;
      const dlg = this.querySelector<NhDialog>("#logs-detail-dlg");
      if (dlg) { if (dlg.hasUpdated) dlg.show(); else void dlg.updateComplete.then(() => dlg.show()); }
    } catch (err) {
      if (seq !== this._detailSeq) return;
      pushToast({ variant: "error", title: "Không đọc được chi tiết", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _copyRequestId(requestId: string): Promise<void> {
    const id = requestId.trim();
    if (!id) return;
    if (!(await writeClipboardText(id))) {
      pushToast({ variant: "error", title: "Không sao chép được Request ID" });
      return;
    }
    this.copiedReqId = id;
    pushToast({ variant: "success", title: "Đã sao chép Request ID", description: id });
    if (this._reqCopyTimer) clearTimeout(this._reqCopyTimer);
    this._reqCopyTimer = setTimeout(() => {
      this.copiedReqId = "";
      this._reqCopyTimer = null;
    }, 1800);
  }

  private async _loadTurnChildren(sessionId: string, turnId: string, offset = 0): Promise<void> {
    if (this.viewMode !== "turns") return;
    const key = `${sessionId}::${turnId}`;
    const seq = (this._turnChildSeq[key] = ++this._nextTurnChildSeq);
    const prev = this.turnChildren[key]?.items ?? [];
    this.turnChildren = { ...this.turnChildren, [key]: { items: prev, total: this.turnChildren[key]?.total ?? 0, loading: true } };
    try {
      const res = await apiGet<{ items: LogRequestItem[]; turn_totals?: { cnt?: number } }>(
        `/api/logs/turns/${encodeURIComponent(sessionId)}/${encodeURIComponent(turnId)}/requests?offset=${offset}&limit=10`,
      );
      if (seq !== this._turnChildSeq[key] || this.viewMode !== "turns") return;
      const mapped: NhTurnChildRequest[] = (res.items ?? []).map((r) => {
        const stBadge = formatErrorStageBadge(r);
        const childStatus: NhTurnChildRequest["status"] =
          r.outcome_category === "gate_blocked_all"
            ? "gate_blocked"
            : r.outcome_category === "recovered"
              ? "recovered"
              : (r.outcome_category === "final_error" || r.outcome_category === "client_4xx" || r.outcome_category === "unassigned_type" || r.outcome_category === "client_disabled" || (r.status_code ?? 200) >= 400)
                ? "error"
                : "ok";
        return {
          id: r.request_id,
          timeText: formatDateTime(r.timestamp),
          requestType: r.request_type,
          modelId: r.model_id,
          pathHops: parseHops(r.path_summary, r.outcome_category === "final_error"),
          finalError: r.outcome_category === "final_error",
          errorSnippet: r.final_error_message,
          latencyMs: r.latency_ms,
          totalTokens: r.total_tokens,
          inputTokens: r.input_tokens,
          outputTokens: r.output_tokens,
          cachedTokens: r.cached_tokens,
          costVnd: r.cost_vnd,
          srcProto: r.src_proto,
          protocol: r.protocol,
          errorStageLabel: stBadge?.label,
          errorStageVariant: stBadge?.variant,
          driftCount: r.drift_count ?? 0,
          gateBlocked: r.outcome_category === "gate_blocked_all",
          cachePct: r.cache_pct ?? calcCachePct(r.input_tokens, r.cached_tokens) ?? 0,
          status: childStatus,
        };
      });
      this.turnChildren = {
        ...this.turnChildren,
        [key]: { items: offset === 0 ? mapped : [...prev, ...mapped], total: res.turn_totals?.cnt ?? mapped.length, loading: false },
      };
    } catch {
      if (seq !== this._turnChildSeq[key] || this.viewMode !== "turns") return;
      this.turnChildren = { ...this.turnChildren, [key]: { items: prev, total: prev.length, loading: false } };
    }
  }

  private async _toggleTag(reqId: string, tag: string, add: boolean): Promise<void> {
    try {
      if (add) await apiPost(`/api/logs/requests/${encodeURIComponent(reqId)}/tags`, { tag });
      else await apiDelete(`/api/logs/requests/${encodeURIComponent(reqId)}/tags/${encodeURIComponent(tag)}`);
      if (!this.allTags.includes(tag) && add) this.allTags = [...this.allTags, tag];
      await this._openDetail(reqId);
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật tag thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private _renderWireStageCard(title: string, stage: WireStageSummary | undefined) {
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
    return html`<div class=${`nh-wire-stage${isErr ? " nh-wire-stage--err" : ""}`}>
      <div class="nh-wire-stage-top">
        <span>${title} ${stage.protocol ? html`<code>${stage.protocol}</code>` : nothing}</span>
        ${stBadge}
      </div>
      ${metaParts.length ? html`<div class="nh-wire-stage-meta">${metaParts.join(" · ")}</div>` : nothing}
      ${stage.timeline?.length
        ? html`<div class="nh-wire-timeline">${stage.timeline.map((t) => html`<span class="nh-wire-chip">${t.ev}${t.count > 1 ? ` ×${t.count}` : ""}</span>`)}</div>`
        : nothing}
    </div>`;
  }

  private _renderWireTracePanel() {
    const events = this.diagnostics?.diagnostics ?? [];
    const wireEv = events.find((e) => e.event_code === "NH_WIRE_ANOMALY" || e.event_code === "NH_WIRE_TRACE");
    const otherDiags = events.filter((e) => e.event_code !== "NH_WIRE_TRACE" && e.event_code !== "NH_WIRE_ANOMALY");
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
              ${this._renderWireStageCard("1. Client Req", ws.stages?.client_req)}
              ${this._renderWireStageCard("2. Upstream Req", ws.stages?.upstream_req)}
              ${this._renderWireStageCard("3. Upstream Res", ws.stages?.upstream_res)}
              ${this._renderWireStageCard("4. Client Res", ws.stages?.client_res)}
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

  render() {
    const csvUrl = apiDownloadUrl("/api/logs/export", { ...this._filterParams(), format: "csv", view: this.viewMode });
    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Nhật ký (Logs)</h1>
          <p class="nh-page-subtitle">${this.viewMode === "requests"
            ? `Tổng ${formatNumber(this.total)} dòng · Cache ${formatPct(this.summary.cache_hit_pct ?? 0)} · Chi phí ${formatVnd(this.summary.total_cost_vnd ?? 0)}`
            : `Tổng ${formatNumber(this.total)} lượt · Cache TB ${formatPct(this.summary.avg_cache_pct ?? 0)} · TB ${formatVnd(this.summary.avg_cost_per_turn_vnd ?? 0)}/lượt`}</p>
        </div>
        <div class="nh-toolbar">
          <nh-segmented
            size="sm"
            label="Chế độ xem logs"
            .options=${[{ value: "requests", label: "Theo Request" }, { value: "turns", label: "Theo Lượt prompt" }]}
            .value=${this.viewMode}
            @nh-change=${(e: CustomEvent<{ value: string }>) => {
              this.viewMode = e.detail.value as "requests" | "turns";
              this.page = 1;
              if (this.viewMode !== "turns") {
                this._turnChildSeq = {};
                if (Object.keys(this.turnChildren).length > 0) this.turnChildren = {};
              }
              void this._load(true);
            }}
          ></nh-segmented>
          <a class="nh-nav-tab" style="border:1px solid var(--border);display:inline-flex;align-items:center;gap:0.25rem;text-decoration:none;" href=${csvUrl} download="nh-router-logs.csv">${icons.download(13)} CSV</a>
        </div>
      </div>

      <nh-quick-filter
        placeholder="Tìm request_id, session, prompt hoặc leg..."
        .query=${this.q}
        .activeChip=${this.outcome || "all"}
        .chips=${[{ value: "all", label: "Tất cả" }, { value: "200", label: "Thành công" }, { value: "recovered", label: "Đã cứu" }, { value: "final_error", label: "Lỗi cuối" }, { value: "gate_blocked_only", label: "Cổng chặn" }]}
        shown-count=${this.viewMode === "requests" ? this.requests.length : this.turns.length}
        total-count=${this.total}
        unit="dòng"
        @nh-filter-change=${(e: CustomEvent<{ query: string; chip: string }>) => {
          this.q = e.detail.query;
          this.outcome = e.detail.chip === "all" ? "" : e.detail.chip;
          this.page = 1;
          void this._load(true);
        }}
        @nh-filter-reset=${() => { this.q = ""; this.outcome = ""; this.legId = ""; this.cacheStatus = ""; this.requestType = ""; this.page = 1; }}
      ></nh-quick-filter>

      <nh-collapsible
        variant="details"
        heading="Bộ lọc nâng cao"
        .body=${html`<div class="nh-grid-4">
          <nh-form-field label="Lọc theo Leg ID" placeholder="vd: A-1" .value=${this.legId} @nh-change=${(e: CustomEvent) => { this.legId = e.detail.value; this.page = 1; void this._load(true); }}></nh-form-field>
          <nh-select label="Trạng thái Cache" empty-label="— Tất cả —" .options=${[{ value: "hit", label: "Cache Hit (>0)" }, { value: "miss", label: "Cache Miss (=0)" }]} .value=${this.cacheStatus} @nh-change=${(e: CustomEvent) => { this.cacheStatus = e.detail.value; this.page = 1; void this._load(true); }}></nh-select>
          <nh-select label="Loại request" empty-label="— Tất cả —" .options=${["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"].map((x) => ({ value: x, label: x }))} .value=${this.requestType} @nh-change=${(e: CustomEvent) => { this.requestType = e.detail.value; this.page = 1; void this._load(true); }}></nh-select>
        </div>`}
      ></nh-collapsible>

      ${this.loading ? html`<nh-loading variant="skeleton" preset="table-row" rows="5" delay-ms="0"></nh-loading>` : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${!this.loading && this.viewMode === "requests"
        ? (this.requests.length === 0
            ? html`<nh-empty-state heading="Chưa có request nào khớp bộ lọc" description="Thử nới lỏng điều kiện lọc hoặc gửi request qua gateway."></nh-empty-state>`
            : html`<div class="nh-card">
                <nh-table
                  caption="Nhật ký theo từng Request"
                  clickable
                  .columns=${[
                    {
                      key: "timestamp",
                      label: "Thời gian",
                      rowHeader: true,
                      render: (r: LogRequestItem) => html`<span class="nh-ts-stack" title=${formatDateTime(r.timestamp)}>
                        <span class="nh-ts-stack__time">${formatTime(r.timestamp)} </span>
                        <span class="nh-ts-stack__date">${formatDate(r.timestamp)}</span>
                      </span>`,
                    },
                    { key: "request_type", label: "Loại", render: (r: LogRequestItem) => html`<nh-badge size="xs" variant=${chainVariantForType(r.request_type)} label=${chainLabelForType(r.request_type)}></nh-badge>` },
                    {
                      key: "client_label",
                      label: "Client",
                      render: (r: LogRequestItem) => {
                        const full = r.client_label || r.client_id;
                        return html`<span title=${full}><nh-badge size="xs" variant="info" label=${truncateMiddle(full, 16, 7, 5)}></nh-badge></span>`;
                      },
                    },
                    { key: "model_id", label: "Model", render: (r: LogRequestItem) => html`<code class="nh-logs-model">${r.model_id || "—"}</code>` },
                    {
                      key: "protocol",
                      label: "Giao thức",
                      render: (r: LogRequestItem) => {
                        const pb = formatBridgeBadge(r.src_proto, r.protocol);
                        return pb
                          ? html`<span title=${pb.title}><nh-badge size="xs" variant=${pb.bridged ? "info" : "neutral"} label=${pb.label}></nh-badge></span>`
                          : html`<span class="nh-kpi-sub">—</span>`;
                      },
                    },
                    {
                      key: "path",
                      label: "Đường đi / Nguồn lỗi",
                      render: (r: LogRequestItem) => {
                        const st = formatErrorStageBadge(r);
                        return html`<div class="nh-logs-path-stack">
                          <nh-path-cell .hops=${parseHops(r.path_summary, r.outcome_category === "final_error")} ?gate-blocked=${r.outcome_category === "gate_blocked_all"} ?final-error=${r.outcome_category === "final_error"} error-snippet=${r.final_error_message || ""}></nh-path-cell>
                          ${st || (r.drift_count ?? 0) > 0
                            ? html`<div class="nh-row-wrap" style="gap:0.25rem;">
                                ${st ? html`<span title=${st.title}><nh-badge size="xs" variant=${st.variant} label=${st.label}></nh-badge></span>` : nothing}
                                ${(r.drift_count ?? 0) > 0 ? html`<nh-badge size="xs" variant="warning" label=${`⚠ Wire (${r.drift_count})`}></nh-badge>` : nothing}
                              </div>`
                            : nothing}
                        </div>`;
                      },
                    },
                    {
                      key: "tokens",
                      label: "Tokens / Cache",
                      numeric: true,
                      render: (r: LogRequestItem) => {
                        const tb = formatTokenBreakdown(r.input_tokens, r.output_tokens, r.cached_tokens, r.cache_pct);
                        return html`<span class="nh-tok-cell" title=${tb.title}><span class="nh-tok-in">In ${tb.inputText}</span> <span class="nh-tok-sep">|</span> <span class="nh-tok-out">Out ${tb.outputText}</span> <span class="nh-tok-sep">|</span> <span class=${`nh-tok-cache${tb.hasCache ? " nh-tok-cache--hit" : ""}`}>Cache ${tb.cacheText} <span class="nh-tok-sep">|</span> ${tb.pctText}</span></span>`;
                      },
                    },
                    { key: "latency_ms", label: "Độ trễ", numeric: true, render: (r: LogRequestItem) => `${formatNumber(r.latency_ms)} ms` },
                    { key: "cost_vnd", label: "Chi phí", numeric: true, render: (r: LogRequestItem) => formatVnd(r.cost_vnd) },
                    { key: "tags", label: "Tags", render: (r: LogRequestItem) => html`${(r.tags ?? []).map((t) => html`<nh-tag-chip mode="chip" label=${t.tag}></nh-tag-chip>`)}` },
                  ]}
                  .rows=${this.requests}
                  @nh-row-click=${(e: CustomEvent<{ row: LogRequestItem }>) => void this._openDetail(e.detail.row.request_id)}
                ></nh-table>
              </div>`)
        : nothing}

      ${!this.loading && this.viewMode === "turns"
        ? (this.turns.length === 0
            ? html`<nh-empty-state heading="Chưa có Lượt prompt nào" description="Mỗi nhóm session + turn_id sẽ được gộp thành một hàng." ></nh-empty-state>`
            : html`<div class="nh-stack">
                ${this.turns.map((t) => {
                  const key = `${t.session_id}::${t.turn_id}`;
                  const ch = this.turnChildren[key];
                  const turnErr = formatTurnErrorStageBadge(t);
                  return html`<nh-turn-row
                    session-id=${t.session_id}
                    turn-id=${t.turn_id}
                    turn-label=${`${t.turn_id} (${formatDateTime(t.started_at)})`}
                    client-name=${truncateMiddle(t.client_label || t.client_id, 16, 7, 5)}
                    .requestTypes=${t.request_types ?? []}
                    src-proto=${t.src_proto ?? ""}
                    protocol=${t.protocol ?? ""}
                    request-count=${t.request_count}
                    input-tokens=${t.input_tokens ?? 0}
                    output-tokens=${t.output_tokens ?? 0}
                    cached-tokens=${t.cached_tokens ?? 0}
                    cost-vnd=${t.cost_vnd ?? 0}
                    total-tokens=${t.total_tokens ?? (t.input_tokens + t.output_tokens)}
                    latency-ms=${Math.round(t.latency_ms ?? 0)}
                    cache-pct=${t.cache_pct ?? 0}
                    drift-count=${t.drift_count ?? 0}
                    error-stage-label=${turnErr?.label ?? ""}
                    error-stage-variant=${turnErr?.variant ?? "error"}
                    error-stage-title=${turnErr?.title ?? ""}
                    status=${t.turn_status === "error" ? "error" : t.recovered_count > 0 ? "recovered" : "ok"}
                    .tags=${(t.tags ?? []).map((x) => x.tag)}
                    .requests=${ch?.items ?? []}
                    total-child-count=${ch?.total ?? t.request_count}
                    ?expanded=${Boolean(this.expandedTurns[key])}
                    ?loading=${Boolean(ch?.loading)}
                    @nh-turn-toggle=${(e: CustomEvent<{ expanded: boolean }>) => {
                      this.expandedTurns = { ...this.expandedTurns, [key]: e.detail.expanded };
                      if (e.detail.expanded && !ch) void this._loadTurnChildren(t.session_id, t.turn_id, 0);
                    }}
                    @nh-turn-load-more=${(e: CustomEvent<{ offset: number }>) => void this._loadTurnChildren(t.session_id, t.turn_id, e.detail.offset)}
                    @nh-turn-request-select=${(e: CustomEvent<{ requestId: string }>) => void this._openDetail(e.detail.requestId)}
                    @nh-turn-id-copy=${(e: CustomEvent<{ turnId: string }>) => pushToast({ variant: "success", title: "Đã sao chép Turn ID", description: e.detail.turnId })}
                  ></nh-turn-row>`;
                })}
              </div>`)
        : nothing}

      <nh-pagination
        page=${this.page}
        page-size=${this.pageSize}
        total=${this.total}
        new-rows-count=${this.newRowsCount}
        @nh-page-change=${(e: CustomEvent<{ page: number }>) => { this.page = e.detail.page; void this._load(true); }}
        @nh-page-size-change=${(e: CustomEvent<{ pageSize: number }>) => { this.pageSize = e.detail.pageSize; this.page = 1; void this._load(true); }}
        @nh-page-jump-new=${() => { this.page = 1; this.newRowsCount = 0; void this._load(true); }}
      ></nh-pagination>

      <nh-dialog
        id="logs-detail-dlg"
        size="wide"
        closedby="any"
        heading=${this.detail ? `Chi tiết Request ${this.detail.request_id}` : "Chi tiết Request"}
        .headerActions=${this.detail
          ? html`<button
              type="button"
              class=${`nh-copy-id-btn${this.copiedReqId === this.detail.request_id ? " nh-copy-id-btn--copied" : ""}`}
              title=${`Copy Request ID: ${this.detail.request_id}`}
              aria-label=${`Copy Request ID ${this.detail.request_id}`}
              @click=${() => this.detail && void this._copyRequestId(this.detail.request_id)}
            >
              <span aria-hidden="true">${this.copiedReqId === this.detail.request_id ? icons.check(13) : icons.copy(13)}</span>
              <span>${this.copiedReqId === this.detail.request_id ? "Đã copy" : "Copy ID"}</span>
            </button>`
          : null}
        .body=${this.detail
          ? (() => {
              const d = this.detail;
              const pb = formatBridgeBadge(d.src_proto, d.protocol);
              const detStage = formatErrorStageBadge(d);
              const tb = formatTokenBreakdown(d.input_tokens, d.output_tokens, d.cached_tokens, d.cache_pct);
              return html`<div class="nh-stack">
                <div class="nh-between">
                  <span class="nh-row-wrap" style="gap:0.375rem;">
                    <nh-badge size="xs" variant=${chainVariantForType(d.request_type)} label=${chainLabelForType(d.request_type)}></nh-badge>
                    <span class="nh-kpi-sub">${formatDateTime(d.timestamp)}</span>
                    <span>${d.client_label || d.client_id}</span>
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
                <nh-tag-chip
                  mode="bar"
                  .tags=${(d.tags ?? []).map((t) => t.tag)}
                  .availableTags=${this.allTags}
                  @nh-tag-add=${(e: CustomEvent<{ tag: string }>) => this.detail && void this._toggleTag(this.detail.request_id, e.detail.tag, true)}
                  @nh-tag-remove=${(e: CustomEvent<{ tag: string }>) => this.detail && void this._toggleTag(this.detail.request_id, e.detail.tag, false)}
                ></nh-tag-chip>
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
                @nh-attempt-filter-leg=${(e: CustomEvent<{ legId: string }>) => {
                  this.legId = e.detail.legId;
                  this.page = 1;
                  this.querySelector<NhDialog>("#logs-detail-dlg")?.close();
                  void this._load(true);
                }}
                @nh-attempt-open-leg=${(e: CustomEvent<{ legId: string }>) => {
                  this.querySelector<NhDialog>("#logs-detail-dlg")?.close();
                  navigateTo({ tab: "studio", legId: e.detail.legId });
                }}
              ></nh-attempt-list>
              ${this._renderWireTracePanel()}
            </div>`;
            })()
          : nothing}
        .footer=${html`<nh-button variant="secondary" label="Đóng" @nh-click=${() => this.querySelector<NhDialog>("#logs-detail-dlg")?.close()}></nh-button>`}
      ></nh-dialog>
    </div>`;
  }
}
