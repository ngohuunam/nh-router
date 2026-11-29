import { getUserStorageKey } from "../../../lib/ui-state";

export type LogsFilterViewMode = "requests" | "turns" | "sessions";

export interface LogsFilterState {
  q: string;
  since: string;
  until: string;
  outcomes: string[];
  legId: string;
  excludeLegId: string;
  clientId: string;
  excludeClientId: string;
  providerId: string;
  modelId: string;
  templateId: string;
  tag: string;
  excludeTag: string;
  errorClass: string;
  excludeErrorClass: string;
  statusCode: string;
  excludeStatusCode: string;
  requestType: string;
  cacheStatus: string;
  srcProto: string;
  dstProto: string;
  warningCode: string;
  configVersion: string;
  sessionId: string;
  turnId: string;
  traceId: string;
  keyFingerprint: string;
  minLatencyMs: string;
  maxLatencyMs: string;
  minCostVnd: string;
  maxCostVnd: string;
  minTokens: string;
  maxTokens: string;
  hasFailover: boolean;
  hasDrift: boolean;
  hasWarnings: boolean;
  hasTurnLimit: boolean;
  hasRc11Recovery: boolean;
  protocolBridged: boolean;
  excludeDisconnected: boolean;
  attemptKind: string;
  gateReason: string;
  scriptAction: string;
  errorCode: string;
  turnScope: "requests" | "turns";
  minTurnRequests: string;
  minTurnCostVnd: string;
  sortBy: string;
  sortDir: "desc" | "asc";
}

export interface LogFacetBucket {
  value: string;
  count: number;
  label?: string;
}

export interface LogFacetsData {
  total?: number;
  outcomes?: LogFacetBucket[];
  clients?: LogFacetBucket[];
  providers?: LogFacetBucket[];
  models?: LogFacetBucket[];
  legs?: LogFacetBucket[];
  templates?: LogFacetBucket[];
  error_classes?: LogFacetBucket[];
  status_codes?: LogFacetBucket[];
  src_protos?: LogFacetBucket[];
  dst_protos?: LogFacetBucket[];
  warning_codes?: LogFacetBucket[];
  tags?: LogFacetBucket[];
  config_versions?: LogFacetBucket[];
  counters?: {
    has_failover?: number;
    has_drift?: number;
    has_warnings?: number;
    has_turn_limit?: number;
    has_rc11_recovery?: number;
    protocol_bridged?: number;
    disconnected?: number;
  };
}

export interface LogsCatalogOptions {
  clients: Array<{ value: string; label: string }>;
  providers: Array<{ value: string; label: string }>;
  legs: Array<{ value: string; label: string }>;
  models: string[];
  tags: string[];
}

export interface LogsFilterPreset {
  id: string;
  name: string;
  description?: string;
  builtin?: boolean;
  patch: Partial<LogsFilterState>;
}

export interface ActiveFilterPill {
  id: string;
  key: keyof LogsFilterState;
  value?: string;
  label: string;
  tone?: "default" | "exclude" | "triage";
}

export const DEFAULT_LOGS_FILTER: LogsFilterState = {
  q: "",
  since: "1h",
  until: "",
  outcomes: [],
  legId: "",
  excludeLegId: "",
  clientId: "",
  excludeClientId: "",
  providerId: "",
  modelId: "",
  templateId: "",
  tag: "",
  excludeTag: "",
  errorClass: "",
  excludeErrorClass: "",
  statusCode: "",
  excludeStatusCode: "",
  requestType: "",
  cacheStatus: "",
  srcProto: "",
  dstProto: "",
  warningCode: "",
  configVersion: "",
  sessionId: "",
  turnId: "",
  traceId: "",
  keyFingerprint: "",
  minLatencyMs: "",
  maxLatencyMs: "",
  minCostVnd: "",
  maxCostVnd: "",
  minTokens: "",
  maxTokens: "",
  hasFailover: false,
  hasDrift: false,
  hasWarnings: false,
  hasTurnLimit: false,
  hasRc11Recovery: false,
  protocolBridged: false,
  excludeDisconnected: false,
  attemptKind: "",
  gateReason: "",
  scriptAction: "",
  errorCode: "",
  turnScope: "requests",
  minTurnRequests: "",
  minTurnCostVnd: "",
  sortBy: "timestamp",
  sortDir: "desc",
};

export function createEmptyLogsFilter(): LogsFilterState {
  return { ...DEFAULT_LOGS_FILTER, outcomes: [] };
}

export const TIME_PRESETS = [
  { value: "1h", label: "1H" },
  { value: "24h", label: "24H" },
  { value: "7d", label: "7N" },
  { value: "30d", label: "30N" },
  { value: "60d", label: "60N" },
  { value: "", label: "Tất cả" },
];

export const OUTCOME_CHIPS = [
  { value: "all", label: "Tất cả" },
  { value: "200", label: "Thành công" },
  { value: "recovered", label: "Đã cứu" },
  { value: "final_error", label: "Lỗi cuối" },
  { value: "gate_blocked_only", label: "Cổng chặn" },
];

export const DOMAIN_TOGGLES: Array<{
  key: "hasFailover" | "hasDrift" | "hasWarnings" | "hasTurnLimit" | "hasRc11Recovery" | "protocolBridged" | "excludeDisconnected";
  label: string;
  counterKey: keyof NonNullable<LogFacetsData["counters"]>;
}> = [
  { key: "hasFailover", label: "Có Failover", counterKey: "has_failover" },
  { key: "hasDrift", label: "Có Drift", counterKey: "has_drift" },
  { key: "hasWarnings", label: "Có Cảnh báo", counterKey: "has_warnings" },
  { key: "hasTurnLimit", label: "Hết lượt", counterKey: "has_turn_limit" },
  { key: "hasRc11Recovery", label: "RC11 Cứu", counterKey: "has_rc11_recovery" },
  { key: "protocolBridged", label: "Dịch giao thức", counterKey: "protocol_bridged" },
  { key: "excludeDisconnected", label: "Ẩn 499", counterKey: "disconnected" },
];

export const BUILTIN_TRIAGE_PRESETS: LogsFilterPreset[] = [
  { id: "err-24h", name: "Lỗi thật 24h", description: "Lỗi cuối trong 24 giờ qua", builtin: true, patch: { since: "24h", outcomes: ["final_error"], excludeDisconnected: true } },
  { id: "failover-ok", name: "Failover đã cứu", description: "Request có failover / thử lại nhiều chặng", builtin: true, patch: { hasFailover: true } },
  { id: "wire-drift", name: "Wire Drift", description: "Có bất thường giao thức / Wire Anomaly", builtin: true, patch: { hasDrift: true } },
  { id: "turn-limit", name: "Hết lượt prompt", description: "Chạm giới hạn lượt/prompt ở Provider/Leg/Key", builtin: true, patch: { hasTurnLimit: true } },
  { id: "slow-10s", name: "Chậm >10s", description: "Độ trễ ≥ 10.000 ms, xếp chậm nhất trước", builtin: true, patch: { minLatencyMs: "10000", sortBy: "latency_ms", sortDir: "desc" } },
  { id: "cache-miss", name: "Cache Miss", description: "Request không khớp cache (=0)", builtin: true, patch: { cacheStatus: "miss" } },
];

const SAVED_PRESETS_KEY = "nh_logs_saved_presets_v1";

export function loadSavedPresets(): LogsFilterPreset[] {
  if (typeof localStorage === "undefined") return [];
  try {
    const raw = localStorage.getItem(getUserStorageKey(SAVED_PRESETS_KEY));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((x) => x && typeof x.id === "string" && typeof x.name === "string" && x.patch && typeof x.patch === "object");
  } catch {
    return [];
  }
}

export function persistSavedPresets(presets: LogsFilterPreset[]): void {
  if (typeof localStorage === "undefined") return;
  try {
    localStorage.setItem(getUserStorageKey(SAVED_PRESETS_KEY), JSON.stringify(presets));
  } catch {
    // ignore storage quota errors
  }
}

const ADVANCED_STRING_KEYS: Array<keyof LogsFilterState> = [
  "until", "legId", "excludeLegId", "clientId", "excludeClientId", "providerId", "modelId",
  "templateId", "tag", "excludeTag", "errorClass", "excludeErrorClass", "statusCode",
  "excludeStatusCode", "requestType", "cacheStatus", "srcProto", "dstProto", "warningCode",
  "configVersion", "sessionId", "turnId", "traceId", "keyFingerprint", "minLatencyMs",
  "maxLatencyMs", "minCostVnd", "maxCostVnd", "minTokens", "maxTokens", "attemptKind",
  "gateReason", "scriptAction", "errorCode", "minTurnRequests", "minTurnCostVnd",
];

export function countAdvancedFilters(f: LogsFilterState): number {
  let n = 0;
  for (const k of ADVANCED_STRING_KEYS) {
    if (String(f[k] ?? "").trim()) n += 1;
  }
  if (f.turnScope === "turns") n += 1;
  if (f.since && !TIME_PRESETS.some((p) => p.value === f.since)) n += 1;
  return n;
}

const OUTCOME_LABELS: Record<string, string> = {
  "200": "Thành công",
  success: "Thành công",
  recovered: "Đã cứu",
  final_error: "Lỗi cuối",
  gate_blocked_only: "Cổng chặn",
  gate_blocked_all: "Cổng chặn",
  client_4xx: "Client 4xx",
  client_disconnected: "Client 499",
};

export function buildActiveFilterPills(f: LogsFilterState, catalog?: LogsCatalogOptions): ActiveFilterPill[] {
  const pills: ActiveFilterPill[] = [];
  const clientName = (id: string) => catalog?.clients.find((c) => c.value === id)?.label || id;
  const provName = (id: string) => catalog?.providers.find((p) => p.value === id)?.label || id;

  if (f.q.trim()) pills.push({ id: "q", key: "q", label: `Tìm: "${f.q.trim()}"` });
  if (f.since.trim() && f.since.trim() !== DEFAULT_LOGS_FILTER.since) {
    const preset = TIME_PRESETS.find((p) => p.value === f.since.trim());
    pills.push({ id: "since", key: "since", label: `Từ: ${preset ? preset.label : f.since.trim()}` });
  }
  if (f.until.trim()) pills.push({ id: "until", key: "until", label: `Đến: ${f.until.trim()}` });
  for (const oc of f.outcomes) {
    if (!oc || oc === "all") continue;
    pills.push({ id: `outcome:${oc}`, key: "outcomes", value: oc, label: `Kết quả: ${OUTCOME_LABELS[oc] || oc}` });
  }

  const pairs: Array<[keyof LogsFilterState, string, "default" | "exclude", ((v: string) => string)?]> = [
    ["clientId", "Client", "default", clientName],
    ["excludeClientId", "Trừ Client", "exclude", clientName],
    ["providerId", "Provider", "default", provName],
    ["modelId", "Model", "default"],
    ["legId", "Leg", "default"],
    ["excludeLegId", "Trừ Leg", "exclude"],
    ["templateId", "Template", "default"],
    ["tag", "Tag", "default"],
    ["excludeTag", "Trừ Tag", "exclude"],
    ["errorClass", "Lớp lỗi", "default"],
    ["excludeErrorClass", "Trừ lớp lỗi", "exclude"],
    ["statusCode", "HTTP", "default"],
    ["excludeStatusCode", "Trừ HTTP", "exclude"],
    ["requestType", "Loại", "default"],
    ["cacheStatus", "Cache", "default"],
    ["srcProto", "Vào", "default"],
    ["dstProto", "Đích", "default"],
    ["warningCode", "Cảnh báo", "default"],
    ["configVersion", "Config v", "default"],
    ["sessionId", "Session", "default"],
    ["turnId", "Turn", "default"],
    ["traceId", "Trace", "default"],
    ["keyFingerprint", "Key", "default"],
    ["minLatencyMs", "Trễ ≥ms", "default"],
    ["maxLatencyMs", "Trễ ≤ms", "default"],
    ["minCostVnd", "Phí ≥đ", "default"],
    ["maxCostVnd", "Phí ≤đ", "default"],
    ["minTokens", "Tok ≥", "default"],
    ["maxTokens", "Tok ≤", "default"],
    ["attemptKind", "Loại chặng", "default"],
    ["gateReason", "Lý do cổng", "default"],
    ["scriptAction", "Hành động lỗi", "default"],
    ["errorCode", "Mã lỗi", "default"],
    ["minTurnRequests", "Lượt ≥req", "default"],
    ["minTurnCostVnd", "Lượt ≥đ", "default"],
  ];

  for (const [key, prefix, tone, fmt] of pairs) {
    const val = String(f[key] ?? "").trim();
    if (val) {
      const display = fmt ? val.split(",").map((v) => fmt(v.trim())).join(", ") : val;
      pills.push({ id: String(key), key, label: `${prefix}: ${display}`, tone });
    }
  }

  for (const t of DOMAIN_TOGGLES) {
    if (f[t.key]) pills.push({ id: t.key, key: t.key, label: t.label, tone: "triage" });
  }
  if (f.turnScope === "turns") {
    pills.push({ id: "turnScope", key: "turnScope", label: "Phạm vi lượt: Cả lượt", tone: "triage" });
  }
  if (f.sortBy && (f.sortBy !== "timestamp" || f.sortDir !== "desc")) {
    pills.push({ id: "sortBy", key: "sortBy", label: `Xếp: ${f.sortBy} (${f.sortDir === "asc" ? "↑" : "↓"})` });
  }
  return pills;
}

export function removeActiveFilterPill(f: LogsFilterState, pill: ActiveFilterPill): LogsFilterState {
  if (pill.key === "outcomes" && pill.value) {
    return { ...f, outcomes: f.outcomes.filter((x) => x !== pill.value) };
  }
  if (pill.key === "sortBy") {
    return { ...f, sortBy: "timestamp", sortDir: "desc" };
  }
  if (pill.key === "turnScope") {
    return { ...f, turnScope: "requests" };
  }
  const cur = f[pill.key];
  if (typeof cur === "boolean") {
    return { ...f, [pill.key]: false };
  }
  return { ...f, [pill.key]: "" };
}

export function hasAnyActiveFilter(f: LogsFilterState): boolean {
  return buildActiveFilterPills(f).length > 0;
}

export function filterToQueryRecord(f: LogsFilterState): Record<string, string> {
  const out: Record<string, string> = {};
  const set = (k: string, v: string) => { const s = v.trim(); if (s) out[k] = s; };
  set("q", f.q);
  set("since", f.since);
  set("until", f.until);
  const ocs = f.outcomes.map((x) => x.trim()).filter((x) => x && x !== "all");
  if (ocs.length > 0) out.outcome = ocs.join(",");
  set("leg_id", f.legId);
  set("exclude_leg_id", f.excludeLegId);
  set("client_id", f.clientId);
  set("exclude_client_id", f.excludeClientId);
  set("provider_id", f.providerId);
  set("model_id", f.modelId);
  set("template_id", f.templateId);
  set("tag", f.tag);
  set("exclude_tag", f.excludeTag);
  set("error_class", f.errorClass);
  set("exclude_error_class", f.excludeErrorClass);
  set("status_code", f.statusCode);
  set("exclude_status_code", f.excludeStatusCode);
  set("request_type", f.requestType);
  set("cache_status", f.cacheStatus);
  set("src_proto", f.srcProto);
  set("dst_proto", f.dstProto);
  set("warning_code", f.warningCode);
  set("config_version", f.configVersion);
  set("session_id", f.sessionId);
  set("turn_id", f.turnId);
  set("trace_id", f.traceId);
  set("key_fingerprint", f.keyFingerprint);
  set("min_latency_ms", f.minLatencyMs);
  set("max_latency_ms", f.maxLatencyMs);
  set("min_cost_vnd", f.minCostVnd);
  set("max_cost_vnd", f.maxCostVnd);
  set("min_tokens", f.minTokens);
  set("max_tokens", f.maxTokens);
  if (f.hasFailover) out.has_failover = "true";
  if (f.hasDrift) out.has_drift = "true";
  if (f.hasWarnings) out.has_warnings = "true";
  if (f.hasTurnLimit) out.has_turn_limit = "true";
  if (f.hasRc11Recovery) out.has_rc11_recovery = "true";
  if (f.protocolBridged) out.protocol_bridged = "true";
  if (f.excludeDisconnected) out.exclude_disconnected = "true";
  set("attempt_kind", f.attemptKind);
  set("gate_reason", f.gateReason);
  set("script_action", f.scriptAction);
  set("error_code", f.errorCode);
  if (f.turnScope === "turns") out.turn_scope = "turns";
  set("min_turn_requests", f.minTurnRequests);
  set("min_turn_cost_vnd", f.minTurnCostVnd);
  if (f.sortBy && f.sortBy !== "timestamp") out.sort_by = f.sortBy;
  if (f.sortDir === "asc") out.sort_dir = "asc";
  return out;
}

const truthy = (v: string | undefined): boolean => /^(1|true|yes)$/i.test(String(v ?? "").trim());

export function queryRecordToFilter(rec: Record<string, string | undefined>): LogsFilterState {
  const f = createEmptyLogsFilter();
  const str = (k: string, alias?: string) => String(rec[k] ?? (alias ? rec[alias] : "") ?? "").trim();
  f.q = str("q");
  if ("since" in rec || "since_ts" in rec) {
    const rawSince = str("since", "since_ts");
    f.since = rawSince === "all" ? "" : rawSince;
  }
  f.until = str("until", "until_ts");
  const rawOc = str("outcome");
  f.outcomes = rawOc ? rawOc.split(",").map((x) => x.trim()).filter((x) => x && x !== "all") : [];
  f.legId = str("leg_id");
  f.excludeLegId = str("exclude_leg_id");
  f.clientId = str("client_id");
  f.excludeClientId = str("exclude_client_id");
  f.providerId = str("provider_id");
  f.modelId = str("model_id");
  f.templateId = str("template_id");
  f.tag = str("tag");
  f.excludeTag = str("exclude_tag");
  f.errorClass = str("error_class");
  f.excludeErrorClass = str("exclude_error_class");
  f.statusCode = str("status_code");
  f.excludeStatusCode = str("exclude_status_code");
  f.requestType = str("request_type");
  f.cacheStatus = str("cache_status");
  f.srcProto = str("src_proto");
  f.dstProto = str("dst_proto", "protocol");
  f.warningCode = str("warning_code");
  f.configVersion = str("config_version");
  f.sessionId = str("session_id");
  f.turnId = str("turn_id");
  f.traceId = str("trace_id");
  f.keyFingerprint = str("key_fingerprint");
  f.minLatencyMs = str("min_latency_ms");
  f.maxLatencyMs = str("max_latency_ms");
  f.minCostVnd = str("min_cost_vnd");
  f.maxCostVnd = str("max_cost_vnd");
  f.minTokens = str("min_tokens");
  f.maxTokens = str("max_tokens");
  f.hasFailover = truthy(rec.has_failover);
  f.hasDrift = truthy(rec.has_drift);
  f.hasWarnings = truthy(rec.has_warnings);
  f.hasTurnLimit = truthy(rec.has_turn_limit);
  f.hasRc11Recovery = truthy(rec.has_rc11_recovery);
  f.protocolBridged = truthy(rec.protocol_bridged);
  f.excludeDisconnected = truthy(rec.exclude_disconnected);
  f.attemptKind = str("attempt_kind");
  f.gateReason = str("gate_reason");
  f.scriptAction = str("script_action");
  f.errorCode = str("error_code");
  f.turnScope = str("turn_scope") === "turns" ? "turns" : "requests";
  f.minTurnRequests = str("min_turn_requests");
  f.minTurnCostVnd = str("min_turn_cost_vnd");
  f.sortBy = str("sort_by") || "timestamp";
  f.sortDir = str("sort_dir") === "asc" ? "asc" : "desc";
  return f;
}
