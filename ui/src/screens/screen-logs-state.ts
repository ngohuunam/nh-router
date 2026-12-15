import type { NhPathHop } from "../components/logs/path-cell";
import {
  createEmptyLogsFilter,
  filterToQueryRecord,
  queryRecordToFilter,
  type LogFacetsData,
  type LogsFilterState,
} from "../components/logs/filter-bar";
import type { LimitUsageEntry } from "../lib/limit-usage";
import type { LogViewMode } from "../lib/toast-bus";
import { ALL_USERS_ID, getActiveUserId, patchUserUiState, readUserUiState } from "../lib/ui-state";

export interface LogRequestItem {
  request_id: string;
  trace_id?: string;
  session_id: string;
  turn_id: string;
  timestamp: number;
  client_id: string;
  client_label: string;
  provider_id?: string;
  leg_id?: string;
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
  config_version?: number;
  key_fingerprint?: string;
  route_reason?: string;
  tags?: Array<{ tag: string }>;
  limit_usage?: LimitUsageEntry[];
  attempts?: Array<{
    attempt_no: number;
    leg_id: string;
    provider_id?: string;
    model_id?: string;
    dst_proto?: string;
    key_masked?: string;
    status_code?: number;
    attempt_kind?: string;
    error_class?: string;
    latency_ms?: number;
    script_action?: string;
    gate_reason?: string;
    error_message?: string;
  }>;
}

export interface LogTurnItem {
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
  limit_usage?: LimitUsageEntry[];
}

export interface LogSessionItem {
  session_id: string;
  session_source?: string;
  started_at: number;
  last_at?: number;
  client_id: string;
  client_label: string;
  turn_count: number;
  request_count: number;
  ok_request_count?: number;
  request_types?: string[];
  providers?: string[];
  legs?: string[];
  src_proto?: string;
  protocol?: string;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  total_tokens?: number;
  latency_ms?: number;
  cost_vnd: number;
  cache_pct: number | null;
  session_status: "ok" | "error";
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
  limit_usage?: LimitUsageEntry[];
}

export interface WireAnomalyItem {
  stage?: string;
  code: string;
  detail: string;
  healed?: boolean;
}

export interface WireStageSummary {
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

export interface WireTraceShape {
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

export interface DiagnosticEventItem {
  id?: number;
  ts_utc?: string;
  timestamp?: number;
  severity?: string;
  category?: string;
  event_code: string;
  source?: string;
  request_id?: string;
  trace_id?: string;
  leg_id?: string;
  provider_id?: string;
  client_id?: string;
  session_id?: string;
  turn_id?: string;
  field?: string;
  spec_ref?: string;
  message_redacted?: string;
  wire_shape?: WireTraceShape | string | null;
  context?: unknown;
}

export interface SystemEventItem {
  id?: number;
  ts_utc?: string;
  timestamp?: number;
  severity?: string;
  category?: string;
  component?: string;
  event_code: string;
  message_redacted?: string;
  details_json?: string | Record<string, unknown>;
}

export interface LogDiagnosticsResponse {
  request_id: string;
  trace_id?: string;
  diagnostics?: DiagnosticEventItem[];
  summary?: Record<string, unknown>;
}

export interface DiagFilterState {
  q: string;
  minSeverity: string;
  severity: string;
  category: string;
  eventCode: string;
  source: string;
  requestId: string;
  traceId: string;
  legId: string;
  providerId: string;
  clientId: string;
  since: string;
  until: string;
}

export interface SystemFilterState {
  q: string;
  minSeverity: string;
  severity: string;
  category: string;
  eventCode: string;
  component: string;
  since: string;
  until: string;
}

export const EMPTY_DIAG_FILTER: DiagFilterState = {
  q: "", minSeverity: "", severity: "", category: "", eventCode: "", source: "",
  requestId: "", traceId: "", legId: "", providerId: "", clientId: "", since: "1h", until: "",
};

export const EMPTY_SYS_FILTER: SystemFilterState = {
  q: "", minSeverity: "", severity: "", category: "", eventCode: "", component: "", since: "1h", until: "",
};

export function parseHops(summary: string, finalErr: boolean): NhPathHop[] {
  const parts = (summary || "").split("->").map((s) => s.trim()).filter(Boolean);
  return parts.map((legId, idx) => ({
    legId,
    status: legId.includes("(gate)")
      ? "gate-blocked"
      : (finalErr || idx < parts.length - 1 ? "error" : "ok"),
  }));
}

export function diagFilterToRecord(f: DiagFilterState): Record<string, string> {
  const out: Record<string, string> = {};
  const set = (k: string, v: string) => { const s = v.trim(); if (s) out[k] = s; };
  set("q", f.q);
  set("min_severity", f.minSeverity);
  set("severity", f.severity);
  set("category", f.category);
  set("event_code", f.eventCode);
  set("source", f.source);
  set("request_id", f.requestId);
  set("trace_id", f.traceId);
  set("leg_id", f.legId);
  set("provider_id", f.providerId);
  set("client_id", f.clientId);
  set("since", f.since);
  set("until", f.until);
  return out;
}

export function sysFilterToRecord(f: SystemFilterState): Record<string, string> {
  const out: Record<string, string> = {};
  const set = (k: string, v: string) => { const s = v.trim(); if (s) out[k] = s; };
  set("q", f.q);
  set("min_severity", f.minSeverity);
  set("severity", f.severity);
  set("category", f.category);
  set("event_code", f.eventCode);
  set("component", f.component);
  set("since", f.since);
  set("until", f.until);
  return out;
}

const SESSION_KEY = "nh_logs_view_state_v1";

export interface PersistedLogsState {
  viewMode: LogViewMode;
  pageSize: number;
  filter: LogsFilterState;
  diagFilter: DiagFilterState;
  sysFilter: SystemFilterState;
}

export function saveLogsSessionState(st: PersistedLogsState): void {
  patchUserUiState({ logs: st as unknown as Record<string, unknown> });
  if (typeof sessionStorage !== "undefined" && getActiveUserId() === ALL_USERS_ID) {
    try {
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(st));
    } catch {
      // ignore storage errors
    }
  }
}

export function loadLogsSessionState(): Partial<PersistedLogsState> | null {
  const fromLocal = readUserUiState().logs;
  if (fromLocal && typeof fromLocal === "object") {
    return fromLocal as Partial<PersistedLogsState>;
  }
  if (getActiveUserId() !== ALL_USERS_ID || typeof sessionStorage === "undefined") return null;
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<PersistedLogsState>;
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

export function buildLogsHash(
  viewMode: LogViewMode,
  filter: LogsFilterState,
  diagFilter: DiagFilterState,
  sysFilter: SystemFilterState,
): string {
  const qs = new URLSearchParams();
  if (viewMode !== "requests") qs.set("view", viewMode);
  const rec = viewMode === "diagnostics"
    ? diagFilterToRecord(diagFilter)
    : viewMode === "system"
      ? sysFilterToRecord(sysFilter)
      : filterToQueryRecord(filter);
  for (const [k, v] of Object.entries(rec)) {
    if (v) qs.set(k, v);
  }
  const s = qs.toString();
  return s ? `#logs?${s}` : "#logs";
}

export function parseLogsHash(hash: string): {
  viewMode: LogViewMode;
  filterMap: Record<string, string>;
} | null {
  const clean = (hash || "").trim();
  if (!clean.startsWith("#logs")) return null;
  const qIdx = clean.indexOf("?");
  if (qIdx < 0) return { viewMode: "requests", filterMap: {} };
  const qs = new URLSearchParams(clean.slice(qIdx + 1));
  const rawView = (qs.get("view") || "").trim();
  const viewMode: LogViewMode =
    rawView === "turns" || rawView === "sessions" || rawView === "diagnostics" || rawView === "system" ? rawView : "requests";
  const filterMap: Record<string, string> = {};
  qs.forEach((v, k) => {
    if (k !== "view" && v.trim()) filterMap[k] = v.trim();
  });
  return { viewMode, filterMap };
}

export function applyFilterRecord(
  base: LogsFilterState,
  rec: Record<string, string | undefined>,
): LogsFilterState {
  const parsed = queryRecordToFilter({ ...filterToQueryRecord(base), ...rec });
  return parsed;
}

function splitCsv(raw: string): string[] {
  return raw.split(",").map((x) => x.trim()).filter(Boolean);
}

function matchStatusToken(code: number, tokens: string[]): boolean {
  for (const t of tokens) {
    const low = t.toLowerCase();
    if (low === "2xx" && code >= 200 && code < 300) return true;
    if (low === "4xx" && code >= 400 && code < 500) return true;
    if (low === "5xx" && code >= 500 && code < 600) return true;
    if (Number(t) === code) return true;
  }
  return false;
}

export function matchesSseLogEvent(data: unknown, f: LogsFilterState): boolean {
  if (!data || typeof data !== "object") return true;
  const raw = data as Record<string, unknown>;
  // Bundle payload (schema v1): flat metadata mirrors nested request; prefer nested.
  const nested = raw.request;
  const d: Record<string, unknown> =
    nested && typeof nested === "object" ? { ...raw, ...(nested as Record<string, unknown>) } : raw;
  if (Object.keys(d).length === 0) return true;

  const str = (k: string) => String(d[k] ?? "").trim();
  const num = (k: string) => (typeof d[k] === "number" ? (d[k] as number) : Number.NaN);

  const oc = str("outcome_category");
  const statusCode = num("status_code");
  const errClass = str("final_error_class");

  if (f.outcomes.length > 0 && oc) {
    const matched = f.outcomes.some((want) => {
      if (want === "all") return true;
      if (want === "200" || want === "success") return oc === "success" || statusCode === 200;
      if (want === "gate_blocked_only") return oc === "gate_blocked_all" || oc === "gate_blocked_only";
      return oc === want;
    });
    if (!matched) return false;
  }
  if (f.clientId && str("client_id") && !splitCsv(f.clientId).includes(str("client_id"))) return false;
  if (f.excludeClientId && str("client_id") && splitCsv(f.excludeClientId).includes(str("client_id"))) return false;
  if (f.providerId && str("provider_id") && !splitCsv(f.providerId).includes(str("provider_id"))) return false;
  if (f.legId && str("leg_id") && !splitCsv(f.legId).includes(str("leg_id"))) return false;
  if (f.excludeLegId && str("leg_id") && splitCsv(f.excludeLegId).includes(str("leg_id"))) return false;
  if (f.modelId && str("model_id") && !splitCsv(f.modelId).includes(str("model_id"))) return false;
  if (f.requestType && str("request_type") && !splitCsv(f.requestType).includes(str("request_type"))) return false;
  if (f.srcProto && str("src_proto") && !splitCsv(f.srcProto).includes(str("src_proto"))) return false;
  if (f.dstProto && str("protocol") && !splitCsv(f.dstProto).includes(str("protocol"))) return false;
  if (f.errorClass && errClass && !splitCsv(f.errorClass).includes(errClass)) return false;
  if (f.errorClass && !errClass && oc === "success") return false;
  if (f.excludeErrorClass && errClass && splitCsv(f.excludeErrorClass).includes(errClass)) return false;
  if (f.statusCode && Number.isFinite(statusCode) && !matchStatusToken(statusCode, splitCsv(f.statusCode))) return false;
  if (f.excludeStatusCode && Number.isFinite(statusCode) && matchStatusToken(statusCode, splitCsv(f.excludeStatusCode))) return false;
  if (f.configVersion && d.config_version != null && !splitCsv(f.configVersion).includes(String(d.config_version))) return false;
  if (f.sessionId && str("session_id") && !splitCsv(f.sessionId).includes(str("session_id"))) return false;
  if (f.turnId && str("turn_id") && !splitCsv(f.turnId).includes(str("turn_id"))) return false;
  if (f.traceId && str("trace_id") && !splitCsv(f.traceId).includes(str("trace_id"))) return false;

  const drift = num("drift_count");
  if (f.hasDrift && Number.isFinite(drift) && drift <= 0) return false;
  const warn = num("warning_count");
  if (f.hasWarnings && Number.isFinite(warn) && warn <= 0) return false;
  if (f.hasTurnLimit && errClass !== "turn_limit") return false;
  if (f.protocolBridged && str("src_proto") && str("protocol") && str("src_proto") === str("protocol")) return false;
  if (f.excludeDisconnected && (errClass === "client_disconnected" || oc === "client_disconnected" || statusCode === 499)) return false;

  const lat = num("latency_ms");
  if (f.minLatencyMs && Number.isFinite(lat) && lat < Number(f.minLatencyMs)) return false;
  if (f.maxLatencyMs && Number.isFinite(lat) && lat > Number(f.maxLatencyMs)) return false;
  const cost = num("cost_vnd");
  if (f.minCostVnd && Number.isFinite(cost) && cost < Number(f.minCostVnd)) return false;
  if (f.maxCostVnd && Number.isFinite(cost) && cost > Number(f.maxCostVnd)) return false;

  return true;
}

export interface SseTagEntry {
  tag: string;
  color_index?: number;
}

export interface SseLimitEntry {
  level: string;
  scope: string;
  target_id: string;
  target_label?: string;
  used: number;
  allow: number;
  max: number;
  exceeded?: boolean;
}

export interface SseRequestRow {
  id?: number;
  request_id: string;
  trace_id?: string;
  session_id: string;
  turn_id: string;
  session_source?: string;
  turn_source?: string;
  timestamp: number;
  client_id: string;
  client_label?: string;
  provider_id?: string;
  leg_id?: string;
  model_id?: string;
  request_type?: string;
  src_proto?: string;
  protocol?: string;
  path_summary?: string;
  config_version?: number;
  status_code?: number;
  outcome_category?: string;
  final_error_class?: string;
  final_error_message?: string;
  input_tokens?: number;
  output_tokens?: number;
  cached_tokens?: number;
  cache_write_tokens?: number;
  reasoning_tokens?: number;
  total_tokens?: number;
  cache_pct?: number | null;
  billing_certainty?: string;
  cost_vnd?: number;
  official_cost_vnd?: number;
  saved_vnd?: number;
  latency_ms?: number;
  warning_count?: number;
  drift_count?: number;
  limit_usage?: SseLimitEntry[];
  tags?: SseTagEntry[];
  revision?: number;
  primary_limit?: SseLimitEntry | null;
}

export interface SseGroupRow {
  session_id: string;
  started_at?: number;
  last_at?: number;
  client_id?: string;
  client_label?: string;
  request_count?: number;
  request_types?: string[];
  src_proto?: string;
  protocol?: string;
  input_tokens?: number;
  cached_tokens?: number;
  cache_write_tokens?: number;
  reasoning_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
  cost_vnd?: number;
  latency_ms?: number;
  warning_count?: number;
  drift_count?: number;
  error_classes?: string[];
  recovered_count?: number;
  gate_blocked_count?: number;
  client_4xx_count?: number;
  unassigned_count?: number;
  client_disabled_count?: number;
  disconnected_count?: number;
  cache_pct?: number | null;
  limit_usage?: SseLimitEntry[];
  models?: string[];
  providers?: string[];
  legs?: string[];
  tags?: SseTagEntry[];
  revision?: number;
  primary_limit?: SseLimitEntry | null;
  turn_id?: string;
  turn_status?: string;
  turn_count?: number;
  ok_request_count?: number;
  session_source?: string;
  session_status?: string;
}

export interface SseLoggedBundle {
  schema_version?: number;
  request?: SseRequestRow;
  prompt?: SseGroupRow | null;
  session?: SseGroupRow | null;
  [key: string]: unknown;
}

export function parseSseLoggedBundle(data: unknown): SseLoggedBundle | null {
  if (!data || typeof data !== "object") return null;
  const d = data as Record<string, unknown>;
  const req = d.request;
  if (!req || typeof req !== "object") return null;
  const r = req as SseRequestRow;
  if (!r.request_id) return null;
  const prompt = d.prompt && typeof d.prompt === "object" ? (d.prompt as SseGroupRow) : null;
  const session = d.session && typeof d.session === "object" ? (d.session as SseGroupRow) : null;
  return { ...(d as SseLoggedBundle), request: r, prompt, session };
}

function toLimitEntries(raw: SseLimitEntry[] | undefined): LimitUsageEntry[] | undefined {
  if (!Array.isArray(raw)) return undefined;
  return raw.map((e) => ({
    level: (e.level === "provider" || e.level === "leg" || e.level === "credential" ? e.level : "leg") as LimitUsageEntry["level"],
    scope: (e.scope === "session" ? "session" : "turn") as LimitUsageEntry["scope"],
    target_id: String(e.target_id ?? ""),
    target_label: e.target_label,
    used: Number(e.used ?? 0),
    allow: Number(e.allow ?? 0),
    max: Number(e.max ?? 0),
    exceeded: Boolean(e.exceeded),
  }));
}

export function sseRequestToLogItem(r: SseRequestRow): LogRequestItem {
  const input = Number(r.input_tokens ?? 0);
  const output = Number(r.output_tokens ?? 0);
  return {
    request_id: r.request_id,
    trace_id: r.trace_id ?? "",
    session_id: r.session_id ?? "",
    turn_id: r.turn_id ?? "",
    timestamp: Number(r.timestamp ?? 0),
    client_id: r.client_id ?? "",
    client_label: r.client_label ?? "",
    provider_id: r.provider_id ?? "",
    leg_id: r.leg_id ?? "",
    request_type: r.request_type ?? "",
    model_id: r.model_id ?? "",
    src_proto: r.src_proto ?? "",
    protocol: r.protocol ?? "",
    path_summary: r.path_summary ?? "",
    outcome_category: r.outcome_category ?? "",
    status_code: Number(r.status_code ?? 0),
    latency_ms: Number(r.latency_ms ?? 0),
    input_tokens: input,
    cached_tokens: Number(r.cached_tokens ?? 0),
    output_tokens: output,
    total_tokens: Number(r.total_tokens ?? input + output),
    cost_vnd: Number(r.cost_vnd ?? 0),
    cache_pct: r.cache_pct ?? null,
    final_error_class: r.final_error_class ?? "",
    final_error_message: r.final_error_message ?? "",
    warning_count: Number(r.warning_count ?? 0),
    drift_count: Number(r.drift_count ?? 0),
    config_version: Number(r.config_version ?? 0),
    tags: (r.tags ?? []).map((t) => ({ tag: String(t.tag ?? "") })),
    limit_usage: toLimitEntries(r.limit_usage),
  };
}

export function sseGroupToTurnItem(g: SseGroupRow): LogTurnItem {
  return {
    session_id: g.session_id ?? "",
    turn_id: g.turn_id ?? "",
    started_at: Number(g.started_at ?? 0),
    client_id: g.client_id ?? "",
    client_label: g.client_label ?? "",
    request_count: Number(g.request_count ?? 0),
    request_types: g.request_types ?? [],
    src_proto: g.src_proto ?? "",
    protocol: g.protocol ?? "",
    input_tokens: Number(g.input_tokens ?? 0),
    cached_tokens: Number(g.cached_tokens ?? 0),
    output_tokens: Number(g.output_tokens ?? 0),
    total_tokens: Number(g.total_tokens ?? (Number(g.input_tokens ?? 0) + Number(g.output_tokens ?? 0))),
    latency_ms: Number(g.latency_ms ?? 0),
    cost_vnd: Number(g.cost_vnd ?? 0),
    cache_pct: g.cache_pct ?? null,
    turn_status: g.turn_status === "error" ? "error" : "ok",
    recovered_count: Number(g.recovered_count ?? 0),
    warning_count: Number(g.warning_count ?? 0),
    drift_count: Number(g.drift_count ?? 0),
    error_classes: g.error_classes ?? [],
    gate_blocked_count: Number(g.gate_blocked_count ?? 0),
    client_4xx_count: Number(g.client_4xx_count ?? 0),
    unassigned_count: Number(g.unassigned_count ?? 0),
    client_disabled_count: Number(g.client_disabled_count ?? 0),
    disconnected_count: Number(g.disconnected_count ?? 0),
    tags: (g.tags ?? []).map((t) => ({ tag: String(t.tag ?? "") })),
    limit_usage: toLimitEntries(g.limit_usage),
  };
}

export function sseGroupToSessionItem(g: SseGroupRow): LogSessionItem {
  return {
    session_id: g.session_id ?? "",
    session_source: g.session_source,
    started_at: Number(g.started_at ?? 0),
    last_at: Number(g.last_at ?? g.started_at ?? 0),
    client_id: g.client_id ?? "",
    client_label: g.client_label ?? "",
    turn_count: Number(g.turn_count ?? 0),
    request_count: Number(g.request_count ?? 0),
    ok_request_count: Number(g.ok_request_count ?? 0),
    request_types: g.request_types ?? [],
    providers: g.providers ?? [],
    legs: g.legs ?? [],
    src_proto: g.src_proto ?? "",
    protocol: g.protocol ?? "",
    input_tokens: Number(g.input_tokens ?? 0),
    cached_tokens: Number(g.cached_tokens ?? 0),
    output_tokens: Number(g.output_tokens ?? 0),
    total_tokens: Number(g.total_tokens ?? (Number(g.input_tokens ?? 0) + Number(g.output_tokens ?? 0))),
    latency_ms: Number(g.latency_ms ?? 0),
    cost_vnd: Number(g.cost_vnd ?? 0),
    cache_pct: g.cache_pct ?? null,
    session_status: g.session_status === "error" ? "error" : "ok",
    recovered_count: Number(g.recovered_count ?? 0),
    warning_count: Number(g.warning_count ?? 0),
    drift_count: Number(g.drift_count ?? 0),
    error_classes: g.error_classes ?? [],
    gate_blocked_count: Number(g.gate_blocked_count ?? 0),
    client_4xx_count: Number(g.client_4xx_count ?? 0),
    unassigned_count: Number(g.unassigned_count ?? 0),
    client_disabled_count: Number(g.client_disabled_count ?? 0),
    disconnected_count: Number(g.disconnected_count ?? 0),
    tags: (g.tags ?? []).map((t) => ({ tag: String(t.tag ?? "") })),
    limit_usage: toLimitEntries(g.limit_usage),
  };
}

export type { LogFacetsData };
export { createEmptyLogsFilter };
