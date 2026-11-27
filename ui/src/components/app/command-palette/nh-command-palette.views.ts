import { html, nothing } from "lit";
import { formatNumber } from "../../../lib/format-vi";
import { icons } from "../../../lib/icons";
import type { LogViewMode } from "../../../lib/toast-bus";
import "../../common/badge";
import "../../common/button";
import "../../common/note-box";

export interface LocalPaletteAction {
  id: string;
  label: string;
  hint: string;
  keywords: string;
  type: "navigate" | "action";
  target: string;
  logView?: LogViewMode;
  logFilter?: Record<string, string>;
}

export interface AskResult {
  kind: "query_answer" | "clarification" | "draft_proposal";
  message: string;
  options?: string[];
  state_summary?: {
    current_version?: number;
    template_count?: number;
    leg_count?: number;
    client_count?: number;
  };
  draft_id?: string;
  draft_revision?: number;
  base_version?: number;
  validation?: { valid?: boolean; ok?: boolean; errors: string[]; warnings: string[] };
  diff?: { summary_lines?: string[]; summary?: string[]; affected_templates?: string[]; affected_clients?: string[] };
}

export interface SimResult {
  final_status?: number;
  outcome_category?: string;
  path_summary?: string;
  path_full?: string;
  steps?: Array<{ leg_id?: string; result?: string; reason?: string }>;
  leg_id?: string;
  route_reason?: string;
  gate_blocked?: boolean;
  error_reason?: string;
}

export const LOCAL_PALETTE_ACTIONS: LocalPaletteAction[] = [
  { id: "nav-dashboard", label: "Mở Tổng quan hệ thống", hint: "Trang chủ", keywords: "dashboard tong quan kpi", type: "navigate", target: "dashboard" },
  { id: "nav-studio", label: "Mở Routing Studio", hint: "Template & Leg", keywords: "studio template leg fallback script", type: "navigate", target: "studio" },
  { id: "nav-providers", label: "Mở Providers & Keys", hint: "Ví & Hạn mức", keywords: "provider api key oauth wallet han muc", type: "navigate", target: "providers" },
  { id: "nav-clients", label: "Mở Clients & Gán dây", hint: "Gán template", keywords: "client token cursor claude gan day", type: "navigate", target: "clients" },
  { id: "nav-logs", label: "Mở Nhật ký (Logs)", hint: "Request & Turn", keywords: "logs nhat ky request turn loi", type: "navigate", target: "logs" },
  { id: "nav-logs-err-24h", label: "Logs: Lỗi cuối 24h", hint: "Filter", keywords: "logs loi error 24h final_error", type: "navigate", target: "logs", logView: "requests", logFilter: { outcome: "final_error", since: "24h" } },
  { id: "nav-logs-gate", label: "Logs: Cổng chặn", hint: "Filter", keywords: "logs cong chan gate blocked", type: "navigate", target: "logs", logView: "requests", logFilter: { outcome: "gate_blocked_only" } },
  { id: "nav-logs-drift", label: "Logs: Wire Drift", hint: "Filter", keywords: "logs wire drift bridge anomaly", type: "navigate", target: "logs", logView: "requests", logFilter: { has_drift: "true" } },
  { id: "nav-logs-turns", label: "Logs: Theo lượt prompt", hint: "View", keywords: "logs luot prompt turn session", type: "navigate", target: "logs", logView: "turns" },
  { id: "nav-logs-diag", label: "Logs: Chẩn đoán", hint: "View", keywords: "logs chan doan diagnostics wire trace", type: "navigate", target: "logs", logView: "diagnostics" },
  { id: "act-theme-toggle", label: "Đổi giao diện Sáng / Tối / Tự động", hint: "Theme", keywords: "theme light dark auto sang toi", type: "action", target: "cycle-theme" },
];

export function filterLocalActions(query: string): LocalPaletteAction[] {
  const q = query.trim().toLowerCase();
  if (!q) return LOCAL_PALETTE_ACTIONS;
  return LOCAL_PALETTE_ACTIONS.filter(
    (a) => a.label.toLowerCase().includes(q) || a.keywords.includes(q) || a.hint.toLowerCase().includes(q),
  );
}

export function renderAiResultCard(
  result: AskResult,
  simResult: SimResult | null,
  busy: boolean,
  callbacks: {
    onClarify: (opt: string) => void;
    onSimulate: () => void;
    onCommit: () => void;
    onDiscard: () => void;
  },
) {
  const badgeVariant =
    result.kind === "draft_proposal" ? "warning" : result.kind === "clarification" ? "info" : "success";
  const badgeLabel =
    result.kind === "draft_proposal" ? "Đề xuất bản nháp" : result.kind === "clarification" ? "Cần làm rõ" : "Trả lời nhanh";
  const steps = result.diff?.summary_lines ?? result.diff?.summary ?? [];
  const isInvalid = result.validation ? (result.validation.valid ?? result.validation.ok) === false : false;
  const simSteps = simResult?.steps ?? [];
  const winLeg = simSteps.find((s) => s.result === "200")?.leg_id ?? simResult?.leg_id;
  const simOk = simResult ? simResult.final_status === 200 || (Boolean(winLeg) && !simResult.gate_blocked) : false;

  return html`<div class="nh-cp__card">
    <div class="nh-cp__card-head">
      <nh-badge size="sm" variant=${badgeVariant} label=${badgeLabel}></nh-badge>
      ${result.draft_id ? html`<span class="nh-cp__item-hint">Draft ${result.draft_id} · v${result.base_version ?? "?"}</span>` : nothing}
    </div>
    <p class="nh-cp__card-msg">${result.message}</p>

    ${result.state_summary
      ? html`<div class="nh-cp__item-hint">
          Phiên bản v${formatNumber(result.state_summary.current_version ?? 0)} · ${formatNumber(result.state_summary.template_count ?? 0)} mẫu · ${formatNumber(result.state_summary.leg_count ?? 0)} leg · ${formatNumber(result.state_summary.client_count ?? 0)} client
        </div>`
      : nothing}

    ${steps.length > 0
      ? html`<ol class="nh-cp__steps">
          ${steps.map((s) => html`<li>${s}</li>`)}
        </ol>`
      : nothing}

    ${isInvalid && result.validation
      ? html`<nh-note-box variant="error" message=${result.validation.errors.join("; ")}></nh-note-box>`
      : nothing}

    ${simResult
      ? html`<nh-note-box
          variant=${simOk ? "success" : "warning"}
          heading="Kết quả mô phỏng"
          message=${winLeg ? `Định tuyến tới leg ${winLeg} (${simResult.path_full || simResult.path_summary || simResult.route_reason || "khớp"})` : simResult.path_full || simResult.path_summary || simResult.error_reason || simResult.outcome_category || "Bị cổng chặn"}
        ></nh-note-box>`
      : nothing}

    ${result.options?.length
      ? html`<div class="nh-cp__chips">
          ${result.options.map(
            (opt) => html`<nh-button size="sm" variant="secondary" label=${opt} @nh-click=${() => callbacks.onClarify(opt)}></nh-button>`,
          )}
        </div>`
      : nothing}

    ${result.kind === "draft_proposal"
      ? html`<div class="nh-cp__card-actions">
          <nh-button size="sm" variant="secondary" label="Mô phỏng thử" .icon=${icons.play(13)} ?disabled=${busy} @nh-click=${callbacks.onSimulate}></nh-button>
          <nh-button size="sm" variant="secondary-danger" label="Hủy nháp" ?disabled=${busy} @nh-click=${callbacks.onDiscard}></nh-button>
          <nh-button size="sm" variant="primary" label="Xác nhận áp dụng nháp" ?loading=${busy} ?disabled=${isInvalid} @nh-click=${callbacks.onCommit}></nh-button>
        </div>`
      : nothing}
  </div>`;
}
