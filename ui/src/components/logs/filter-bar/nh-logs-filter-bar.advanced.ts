import { html, nothing } from "lit";
import { icons } from "../../../lib/icons";
import "../../common/button";
import "../../common/form-field";
import "../../common/popover";
import "../../common/segmented";
import "../../common/select";
import {
  BUILTIN_TRIAGE_PRESETS,
  type LogFacetBucket,
  type LogFacetsData,
  type LogsCatalogOptions,
  type LogsFilterPreset,
  type LogsFilterState,
  type LogsFilterViewMode,
} from "./nh-logs-filter-bar.types";

export function renderPresetDropdown(opts: {
  savedPresets: LogsFilterPreset[];
  newPresetName: string;
  onApply: (p: LogsFilterPreset) => void;
  onDelete: (id: string) => void;
  onNameInput: (name: string) => void;
  onSave: () => void;
}) {
  const { savedPresets, newPresetName, onApply, onDelete, onNameInput, onSave } = opts;
  const body = html`<div class="nh-logs-presets">
    <div class="nh-logs-presets__group">
      <div class="nh-logs-presets__label">Triage nhanh</div>
      ${BUILTIN_TRIAGE_PRESETS.map(
        (p) => html`<button type="button" class="nh-logs-presets__item" @click=${() => onApply(p)}>
          <span class="nh-logs-presets__name">${p.name}</span>
          ${p.description ? html`<span class="nh-logs-presets__desc">${p.description}</span>` : nothing}
        </button>`,
      )}
    </div>
    ${savedPresets.length > 0
      ? html`<div class="nh-logs-presets__group">
          <div class="nh-logs-presets__label">Đã lưu</div>
          ${savedPresets.map(
            (p) => html`<div class="nh-logs-presets__saved-row">
              <button type="button" class="nh-logs-presets__item" @click=${() => onApply(p)}>
                <span class="nh-logs-presets__name">${p.name}</span>
              </button>
              <button type="button" class="nh-logs-presets__del" aria-label=${`Xóa preset ${p.name}`} @click=${() => onDelete(p.id)}>
                ${icons.x(12)}
              </button>
            </div>`,
          )}
        </div>`
      : nothing}
    <div class="nh-logs-presets__save">
      <input
        type="text"
        class="nh-logs-presets__input"
        placeholder="Tên preset mới..."
        aria-label="Tên preset bộ lọc mới"
        .value=${newPresetName}
        @input=${(e: Event) => onNameInput((e.target as HTMLInputElement).value)}
        @keydown=${(e: KeyboardEvent) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); onSave(); } }}
      />
      <nh-button size="sm" variant="secondary" label="Lưu" ?disabled=${!newPresetName.trim()} @nh-click=${onSave}></nh-button>
    </div>
  </div>`;

  return html`<nh-popover
    mode="dropdown"
    trigger-label="Preset nhanh"
    trigger-size="sm"
    placement="bottom-end"
    .body=${body}
  ></nh-popover>`;
}

const PROTO_OPTIONS = [
  { value: "openai", label: "OpenAI Chat (OAI)" },
  { value: "openai_responses", label: "OpenAI Responses (RESP)" },
  { value: "anthropic", label: "Anthropic Messages (ANT)" },
  { value: "gemini_v1beta", label: "Google Gemini (GEM)" },
];

const ERROR_CLASS_OPTIONS = [
  "5xx", "429", "4xx", "timeout", "stream_error", "turn_limit", "ssrf_blocked", "client_disconnected",
].map((v) => ({ value: v, label: v }));

const STATUS_OPTIONS = [
  { value: "2xx", label: "2xx (Thành công)" },
  { value: "429", label: "429 (Rate limit)" },
  { value: "4xx", label: "4xx (Lỗi client)" },
  { value: "5xx", label: "5xx (Lỗi upstream)" },
  { value: "499", label: "499 (Client ngắt)" },
  { value: "504", label: "504 (Timeout)" },
];

function mergeFacetOptions(
  buckets: LogFacetBucket[] | undefined,
  base: Array<{ value: string; label: string }>,
  currentVal?: string,
): Array<{ value: string; label: string }> {
  const map = new Map<string, string>();
  for (const b of base) map.set(b.value, b.label);
  for (const fc of buckets ?? []) {
    if (!fc.value) continue;
    const baseLabel = fc.label || map.get(fc.value) || fc.value;
    map.set(fc.value, `${baseLabel} (${fc.count})`);
  }
  const cleanCur = (currentVal ?? "").trim();
  if (cleanCur && !map.has(cleanCur)) map.set(cleanCur, cleanCur);
  return Array.from(map.entries()).map(([value, label]) => ({ value, label }));
}

export function renderAdvancedFiltersPanel(opts: {
  filter: LogsFilterState;
  facets: LogFacetsData | null;
  catalog: LogsCatalogOptions;
  viewMode: LogsFilterViewMode;
  onPatch: (patch: Partial<LogsFilterState>) => void;
}) {
  const { filter: f, facets, catalog, viewMode, onPatch } = opts;

  const clientOpts = mergeFacetOptions(facets?.clients, catalog.clients, f.clientId);
  const exclClientOpts = mergeFacetOptions(facets?.clients, catalog.clients, f.excludeClientId);
  const providerOpts = mergeFacetOptions(facets?.providers, catalog.providers, f.providerId);
  const legOpts = mergeFacetOptions(facets?.legs, catalog.legs, f.legId);
  const modelOpts = mergeFacetOptions(facets?.models, catalog.models.map((m) => ({ value: m, label: m })), f.modelId);
  const tagOpts = mergeFacetOptions(facets?.tags, catalog.tags.map((t) => ({ value: t, label: t })), f.tag);
  const errOpts = mergeFacetOptions(facets?.error_classes, ERROR_CLASS_OPTIONS, f.errorClass);
  const statusOpts = mergeFacetOptions(facets?.status_codes, STATUS_OPTIONS, f.statusCode);
  const srcProtoOpts = mergeFacetOptions(facets?.src_protos, PROTO_OPTIONS, f.srcProto);
  const dstProtoOpts = mergeFacetOptions(facets?.dst_protos, PROTO_OPTIONS, f.dstProto);
  const warnOpts = mergeFacetOptions(facets?.warning_codes, [
    { value: "NH_WIRE_ANOMALY", label: "NH_WIRE_ANOMALY" },
    { value: "NH_BRIDGE_DRIFT", label: "NH_BRIDGE_DRIFT" },
  ], f.warningCode);
  const cfgOpts = mergeFacetOptions(facets?.config_versions, [], f.configVersion);

  const setText = (key: keyof LogsFilterState) => (e: CustomEvent<{ value: string }>) => onPatch({ [key]: e.detail.value } as Partial<LogsFilterState>);

  return html`<div class="nh-logs-adv">
    <div class="nh-logs-adv__section">
      <div class="nh-logs-adv__title">Thực thể, Giao thức & Trạng thái</div>
      <div class="nh-grid-4">
        <nh-select label="Client" empty-label="— Tất cả —" .options=${clientOpts} .value=${f.clientId} @nh-change=${setText("clientId")}></nh-select>
        <nh-select label="Loại trừ Client" empty-label="— Không —" .options=${exclClientOpts} .value=${f.excludeClientId} @nh-change=${setText("excludeClientId")}></nh-select>
        <nh-select label="Provider" empty-label="— Tất cả —" .options=${providerOpts} .value=${f.providerId} @nh-change=${setText("providerId")}></nh-select>
        <nh-select label="Leg" empty-label="— Tất cả —" .options=${legOpts} .value=${f.legId} @nh-change=${setText("legId")}></nh-select>
        <nh-select label="Model" empty-label="— Tất cả —" .options=${modelOpts} .value=${f.modelId} @nh-change=${setText("modelId")}></nh-select>
        <nh-select label="Tag" empty-label="— Tất cả —" .options=${tagOpts} .value=${f.tag} @nh-change=${setText("tag")}></nh-select>
        <nh-select label="Lớp lỗi" empty-label="— Tất cả —" .options=${errOpts} .value=${f.errorClass} @nh-change=${setText("errorClass")}></nh-select>
        <nh-select label="Mã HTTP" empty-label="— Tất cả —" .options=${statusOpts} .value=${f.statusCode} @nh-change=${setText("statusCode")}></nh-select>
        <nh-select label="Loại request" empty-label="— Tất cả —" .options=${["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"].map((x) => ({ value: x, label: x }))} .value=${f.requestType} @nh-change=${setText("requestType")}></nh-select>
        <nh-select label="Trạng thái Cache" empty-label="— Tất cả —" .options=${[{ value: "hit", label: "Cache Hit (>0)" }, { value: "miss", label: "Cache Miss (=0)" }]} .value=${f.cacheStatus} @nh-change=${setText("cacheStatus")}></nh-select>
        <nh-select label="Giao thức vào" empty-label="— Tất cả —" .options=${srcProtoOpts} .value=${f.srcProto} @nh-change=${setText("srcProto")}></nh-select>
        <nh-select label="Giao thức đích" empty-label="— Tất cả —" .options=${dstProtoOpts} .value=${f.dstProto} @nh-change=${setText("dstProto")}></nh-select>
        <nh-select label="Mã cảnh báo" empty-label="— Tất cả —" .options=${warnOpts} .value=${f.warningCode} @nh-change=${setText("warningCode")}></nh-select>
        <nh-select label="Phiên bản Config" empty-label="— Tất cả —" .options=${cfgOpts} .value=${f.configVersion} @nh-change=${setText("configVersion")}></nh-select>
        <nh-form-field label="Loại trừ Leg" placeholder="vd: B-2" .value=${f.excludeLegId} @nh-change=${setText("excludeLegId")}></nh-form-field>
        <nh-form-field label="Loại trừ Tag" placeholder="vd: lệnh-ui" .value=${f.excludeTag} @nh-change=${setText("excludeTag")}></nh-form-field>
      </div>
    </div>

    <div class="nh-logs-adv__section">
      <div class="nh-logs-adv__title">Thời gian 2 đầu, Định danh & Ngưỡng số</div>
      <div class="nh-grid-4">
        <nh-form-field label="Từ thời điểm (since)" placeholder="24h hoặc 2026-11-27T00:00:00Z" .value=${f.since} @nh-change=${setText("since")}></nh-form-field>
        <nh-form-field label="Đến thời điểm (until)" placeholder="ISO-8601 hoặc 1h" .value=${f.until} @nh-change=${setText("until")}></nh-form-field>
        <nh-form-field label="Session ID" placeholder="session_id" .value=${f.sessionId} @nh-change=${setText("sessionId")}></nh-form-field>
        <nh-form-field label="Turn ID" placeholder="turn_id" .value=${f.turnId} @nh-change=${setText("turnId")}></nh-form-field>
        <nh-form-field label="Trace ID" placeholder="trace_id" .value=${f.traceId} @nh-change=${setText("traceId")}></nh-form-field>
        <nh-form-field label="Key Fingerprint" placeholder="vân tay key" .value=${f.keyFingerprint} @nh-change=${setText("keyFingerprint")}></nh-form-field>
        <nh-form-field type="number" label="Độ trễ ≥ (ms)" placeholder="vd: 5000" .value=${f.minLatencyMs} @nh-change=${setText("minLatencyMs")}></nh-form-field>
        <nh-form-field type="number" label="Chi phí ≥ (đ)" placeholder="vd: 1000" .value=${f.minCostVnd} @nh-change=${setText("minCostVnd")}></nh-form-field>
        <nh-form-field type="number" label="Tổng tokens ≥" placeholder="vd: 50000" .value=${f.minTokens} @nh-change=${setText("minTokens")}></nh-form-field>
        <nh-select label="Loại chặng (Attempt)" empty-label="— Tất cả —" .options=${[{ value: "upstream_call", label: "upstream_call" }, { value: "gate_blocked", label: "gate_blocked" }]} .value=${f.attemptKind} @nh-change=${setText("attemptKind")}></nh-select>
        <nh-form-field label="Lý do cổng (gate_reason)" placeholder="vd: capability_blocked" .value=${f.gateReason} @nh-change=${setText("gateReason")}></nh-form-field>
        <nh-form-field label="Hành động lỗi (script_action)" placeholder="vd: rc11_retry, cooldown" .value=${f.scriptAction} @nh-change=${setText("scriptAction")}></nh-form-field>
        <nh-form-field label="Mã lỗi chặng (error_code)" placeholder="vd: turn_limit_reached" .value=${f.errorCode} @nh-change=${setText("errorCode")}></nh-form-field>
      </div>
    </div>

    ${viewMode === "turns"
      ? html`<div class="nh-logs-adv__section">
          <div class="nh-logs-adv__title">Điều khiển gom Lượt prompt (Turn Scope)</div>
          <div class="nh-grid-4">
            <div class="nh-logs-adv__scope">
              <span class="nh-kpi-sub">Phạm vi tổng hợp lượt</span>
              <nh-segmented
                size="sm"
                label="Phạm vi tổng hợp lượt"
                .options=${[
                  { value: "requests", label: "Chỉ req khớp" },
                  { value: "turns", label: "Cả lượt chứa req khớp" },
                ]}
                .value=${f.turnScope}
                @nh-change=${(e: CustomEvent<{ value: string }>) => onPatch({ turnScope: e.detail.value === "turns" ? "turns" : "requests" })}
              ></nh-segmented>
            </div>
            <nh-form-field type="number" label="Số request/lượt ≥" placeholder="vd: 5" .value=${f.minTurnRequests} @nh-change=${setText("minTurnRequests")}></nh-form-field>
            <nh-form-field type="number" label="Chi phí lượt ≥ (đ)" placeholder="vd: 2000" .value=${f.minTurnCostVnd} @nh-change=${setText("minTurnCostVnd")}></nh-form-field>
          </div>
        </div>`
      : nothing}
  </div>`;
}
