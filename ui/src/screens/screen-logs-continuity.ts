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
  dispatch_reserve: "Giữ lượt gửi cuối cho tuyến dự phòng",
  insufficient_backup_dispatch: "Không đủ lượt gửi để giữ dự phòng",
  paused_provider_in_request: "Provider tạm nghỉ trong request này",
  credential_pause: "Key đang tạm nghỉ",
  attempt_timeout: "Hết thời gian của lần thử",
  issuer_mismatch: "Khác bên cấp dữ liệu mã hóa",
  invalid_history: "Lịch sử không hợp lệ để phát lại",
  invalid_tool_history: "Lịch sử gọi công cụ không hợp lệ",
  missing_history: "Thiếu lịch sử để phát lại",
  opaque_history: "Lịch sử có dữ liệu không thể chuyển tuyến",
  stateful_reference: "Lịch sử tham chiếu trạng thái lưu ở upstream",
  unsupported_summary: "Không hỗ trợ phát lại bản tóm tắt",
  replay_gate: "Tuyến không đáp ứng yêu cầu phát lại",
  replay_translation: "Không chuyển đổi được yêu cầu phát lại",
  wire_issuer_mismatch: "Bên cấp dữ liệu mã hóa không khớp khi chuẩn bị gửi",
  opaque_wire: "Yêu cầu gửi đi còn dữ liệu không thể chuyển tuyến",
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

interface ContinuityStep {
  event_code: string;
  context: Record<string, unknown>;
  skip?: { leg: string; reason: string };
}

export function continuitySteps(requestId: string, bundle: LogDiagnosticsResponse | null): ContinuityStep[] {
  if (!requestId || bundle?.request_id !== requestId) return [];
  return (bundle.diagnostics ?? [])
    .filter(e => e.request_id === requestId && isContinuityEvent(e))
    .map(({ event_code, context }) => {
      const c = context && typeof context === "object" && !Array.isArray(context) ? context as Record<string, unknown> : {};
      // leg_id của sự kiện có thể là leg trước đó. Chỉ dùng định danh bỏ qua tường minh.
      const leg = c.skipped_leg_id;
      const step: ContinuityStep = { event_code, context: c };
      if (event_code === "NH_REQUEST_DEADLINE_PRESSURE" && typeof leg === "string" &&
          /^(?!sk-)[a-z0-9][a-z0-9_.:-]{0,127}$/i.test(leg)) {
        const reason = describeCode(c.skipped_candidate_reason, skips);
        step.skip = { leg, reason: reason === "—" ? "Chưa rõ lý do" : reason };
      }
      return step;
    });
}

export function renderSkippedLegs(events: ContinuityStep[]) {
  const groups: { reason: string; legs: string[] }[] = [];
  let total = 0;
  for (const { skip } of events) {
    if (!skip) continue;
    const last = groups.at(-1);
    if (last?.reason === skip.reason) last.legs.push(skip.leg);
    else groups.push({ reason: skip.reason, legs: [skip.leg] });
    total++;
  }
  if (!total) return nothing;
  const last = events.at(-1);
  const sent = last && Object.hasOwn(endings, last.event_code) ? count(last.context.dispatch_count) : "—";
  return html`<details class="nh-log-skips" open>
    <summary>
      <strong>Bỏ qua trước khi gửi</strong> · ${formatNumber(total)} lượt
      ${sent !== "—" ? html` · ${sent} lần gửi upstream cho cả request` : nothing}
    </summary>
    <dl>${groups.map(({ legs, reason }) => html`<div>
      <dt>${reason}</dt>
      <dd>${legs.map(leg => html`<code>${leg}</code>`)}</dd>
    </div>`)}</dl>
  </details>`;
}

function renderStep({ event_code, context: c, skip }: ContinuityStep, expanded: boolean) {
  const terminal = Object.hasOwn(endings, event_code);
  const elapsed = count(c.request_elapsed_ms, " ms");
  const outcome = describeCode(c.recovery_outcome, outcomes);
  return html`<li>
    <details ?open=${expanded}>
      <summary>
        <strong>${skip ? `Bỏ qua ${skip.leg}` : steps[event_code] ?? endings[event_code]}</strong>
        ${skip ? html` · ${skip.reason}` : nothing} · ${elapsed}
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

export function renderContinuityPanel(events: ContinuityStep[]) {
  if (!events.length) return nothing;
  return html`<section class="nh-log-continuity">
    <h3>Duy trì phiên</h3>
    <p>“—” là dữ liệu chưa được ghi nhận. Heartbeat chỉ giữ kết nối.</p>
    <ol>${events.map((event, index) => renderStep(event, index === events.length - 1))}</ol>
  </section>`;
}
