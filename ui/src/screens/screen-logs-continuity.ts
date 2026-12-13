import { html, nothing } from "lit";
import { formatNumber } from "../lib/format-vi";
import type { DiagnosticEventItem, LogDiagnosticsResponse } from "./screen-logs-state";
import "./screen-logs-continuity.css";

const steps: Record<string, string> = {
  NH_REQUEST_DEADLINE_STARTED: "Bắt đầu tính thời gian",
  NH_PROVIDER_BUDGET_RESERVED: "Giữ thời gian dự phòng",
  NH_REQUEST_DEADLINE_PRESSURE: "Bỏ qua tuyến hoặc dừng lần thử",
  NH_UPSTREAM_ROUTE_LOOP: "Phát hiện vòng lặp định tuyến",
  NH_PROVIDER_FAILOVER_SELECTED: "Chuyển provider",
};

const endings: Record<string, string> = {
  NH_REQUEST_DEADLINE_EXHAUSTED: "Hết thời gian xử lý",
  NH_CLIENT_DISCONNECTED_PREHEADER: "Mất kết nối trước khi gửi header",
  NH_REQUEST_RECOVERY_EXHAUSTED: "Kết thúc phục hồi",
  NH_REQUEST_RECOVERY_SUCCEEDED: "Kết thúc phục hồi",
  NH_REQUEST_COMPLETED: "Kết thúc yêu cầu",
};

// Chỉ hiện mã do RequestBudget và bộ phân loại lỗi phát ra. Không in chuỗi tùy ý từ context.
const cancellations = {
  router_deadline: "Hết thời gian tại router",
  downstream_disconnect: "Mất kết nối phía client",
  cancelled_unknown: "Chưa rõ nguồn hủy",
};
const failures = {
  router_deadline: cancellations.router_deadline,
  dispatch_limit: "Đạt giới hạn số lần gửi",
  client_disconnected: "Client mất kết nối",
  timeout: "Hết thời gian chờ upstream",
  stream_error: "Lỗi luồng",
  turn_limit_reached: "Đạt giới hạn lượt",
  client_not_allowed: "Client không được phép",
  provider_quota_exhausted: "Provider hết hạn mức",
  key_exhausted: "Khóa hết hạn mức",
  credential_failure: "Lỗi xác thực",
  "429": "Giới hạn tốc độ",
  "4xx": "Lỗi HTTP",
  "5xx": "Lỗi upstream",
  upstream_route_loop: "Vòng lặp định tuyến",
  upstream_relay_error: "Lỗi chuyển tiếp upstream",
  upstream_denial: "Upstream từ chối",
  upstream_http_404: "Không tìm thấy tài nguyên",
  upstream_http_405: "Phương thức không được phép",
};
const skips = {
  route_loop: "Vòng lặp định tuyến",
  provider_reserve: "Giữ thời gian cho provider dự phòng",
  attempt_timeout: "Hết thời gian của lần thử",
  issuer_mismatch: "Khác bên cấp dữ liệu mã hóa",
};
const outcomes = {
  ...cancellations, ...failures,
  success: "Thành công",
  recovered: "Đã phục hồi",
  post_commit_failure: "Lỗi sau khi gửi nội dung",
  route_loop: skips.route_loop,
  no_candidate: "Không có tuyến phù hợp",
  invalid_payload: "Dữ liệu không hợp lệ",
  unassigned_type: "Chưa gán tuyến cho loại yêu cầu",
  stream_capacity: "Đạt giới hạn luồng",
};

export function isContinuityEvent(event: DiagnosticEventItem) {
  return event.source === "session_continuity" && event.category === "recovery" &&
    typeof event.event_code === "string" && (Object.hasOwn(steps, event.event_code) || Object.hasOwn(endings, event.event_code));
}

function describeCode(value: unknown, labels: Record<string, string>) {
  return typeof value === "string" && Object.hasOwn(labels, value) ? `${labels[value]} (${value})` : "—";
}

function count(value: unknown, unit = "") {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? formatNumber(value) + unit : "—";
}

function field(label: string, value: string) {
  return html`<div><dt>${label}</dt><dd>${value}</dd></div>`;
}

function renderStep({ event_code, context }: DiagnosticEventItem, expanded: boolean) {
  const c = context && typeof context === "object" && !Array.isArray(context) ? context as Record<string, unknown> : {};
  const terminal = Object.hasOwn(endings, event_code);
  const elapsed = count(c.request_elapsed_ms, " ms");
  const outcome = describeCode(c.recovery_outcome, outcomes);
  return html`<li>
    <details ?open=${expanded}>
      <summary>
        <strong>${steps[event_code] ?? endings[event_code]}</strong> · ${elapsed}
        ${terminal && outcome !== "—" ? html` · ${outcome}` : nothing}
      </summary>
      <code>${event_code}</code>
      <dl>
        ${field("Đã qua", elapsed)}
        ${field("Còn lại", count(c.deadline_remaining_ms, " ms"))}
        ${field("Dự phòng", count(c.provider_reserve_ms, " ms"))}
        ${field("Thử lại", count(c.retry_count))}
        ${field("Lượt gọi provider", count(c.provider_attempt_count))}
        ${terminal ? html`
          ${field("Heartbeat", count(c.heartbeat_count))}
          ${field("Kết quả", outcome)}
          ${field("Nguồn hủy", describeCode(c.cancellation_source, cancellations))}
          ${field("Lỗi gần nhất", describeCode(c.last_failure, failures))}` : nothing}
        ${event_code === "NH_REQUEST_DEADLINE_PRESSURE"
          ? field("Lý do bỏ qua", describeCode(c.skipped_candidate_reason, skips)) : nothing}
        ${event_code === "NH_UPSTREAM_ROUTE_LOOP"
          ? field("Mã lỗi upstream", c.upstream_code === "request_loop_detected" ? c.upstream_code : "—") : nothing}
        ${event_code === "NH_PROVIDER_FAILOVER_SELECTED"
          ? field("Lý do chuyển provider", "—") : nothing}
      </dl>
    </details>
  </li>`;
}

export function renderContinuityPanel(requestId: string, bundle: LogDiagnosticsResponse | null) {
  if (!requestId || bundle?.request_id !== requestId) return nothing;
  const events = bundle.diagnostics?.filter((e) => e.request_id === requestId && isContinuityEvent(e));
  if (!events?.length) return nothing;
  return html`<section class="nh-log-continuity">
    <h3>Duy trì phiên</h3>
    <p>“—” là dữ liệu chưa được ghi nhận. Heartbeat chỉ giữ kết nối.</p>
    <ol>${events.map((event, index) => renderStep(event, index === events.length - 1))}</ol>
  </section>`;
}
