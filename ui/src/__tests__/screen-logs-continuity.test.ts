import { render } from "lit";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderDetailDialogBody } from "../screens/screen-logs-views";
import type { DiagnosticEventItem, LogRequestItem } from "../screens/screen-logs-state";

const detail: LogRequestItem = {
  request_id: "r1", session_id: "s1", turn_id: "t1", client_id: "c1", client_label: "Test",
  timestamp: 1700000000, request_type: "VISION", model_id: "m", path_summary: "", status_code: 200,
  outcome_category: "success", latency_ms: 1, input_tokens: 0, output_tokens: 0, total_tokens: 0,
  cached_tokens: 0, cost_vnd: 0, cache_pct: null, final_error_message: "",
};

function event(event_code: string, context: unknown) {
  return { request_id: "r1", category: "recovery", source: "session_continuity", event_code, context };
}

function dialog(diagnostics: DiagnosticEventItem[], request_id = "r1", attempts?: LogRequestItem["attempts"]) {
  const host = document.body.appendChild(document.createElement("div"));
  render(renderDetailDialogBody({
    detail: { ...detail, attempts }, diagnostics: { request_id, diagnostics }, allTags: [], onToggleTag: vi.fn(),
    onQuickFilter: vi.fn(), onOpenLegInStudio: vi.fn(),
  }), host);
  return host;
}

function show(diagnostics: DiagnosticEventItem[], request_id = "r1") {
  return dialog(diagnostics, request_id).querySelector(".nh-log-continuity");
}

function fields(root: Element) {
  return Object.fromEntries(Array.from(root.querySelectorAll("dt"), (dt) => [
    dt.textContent, dt.nextElementSibling?.textContent?.trim(),
  ]));
}

afterEach(() => document.body.replaceChildren());

describe("Logs · bỏ qua trước khi gửi", () => {
  const skip = (leg: unknown, reason: unknown) => event("NH_REQUEST_DEADLINE_PRESSURE", {
    skipped_leg_id: leg, skipped_candidate_reason: reason, dispatch_count: 0,
  });

  it("RL 48088 hiện 16 lượt đúng thứ tự bên trên 7 chặng bị chặn, tổng gửi là 0", () => {
    const gates = ["GRQ-1", "MAL-1", "ZAI-1", "KIO-1", "NOV-1", "ZAI-2", "NOV-2"];
    const legs = ["XING-8", "KEYRUO-1", "BEA-1", "UNO-1", "AHM-1", "AGN-1", "REQ-1", "BAZ-1",
      "leg-inferway-qwen4-35b-a3b-uncensored", "leg-inferway-qwen3-8-27b-uncensored",
      "ZRO-1", "ORC-1", "GEM-1", "THB-1", "td-2", "FAN-5"];
    const host = dialog([
      ...legs.map((leg, i) => skip(leg, i < 2 || i >= 14 ? "invalid_history" : "issuer_mismatch")),
      event("NH_REQUEST_RECOVERY_EXHAUSTED", { recovery_outcome: "no_candidate", dispatch_count: 0 }),
    ], "r1", gates.map((leg_id, i) => ({ leg_id, attempt_no: i + 1, attempt_kind: "gate_blocked" })));
    const panel = host.querySelector("details.nh-log-skips[open]")!;
    expect(panel.querySelector("summary")?.textContent).toMatch(/Bỏ qua trước khi gửi.*16 lượt.*0 lần gửi upstream/s);
    expect(Array.from(panel.querySelectorAll("dd code"), el => el.textContent)).toEqual(legs);
    expect(Array.from(panel.querySelectorAll("dt"), el => el.textContent)).toEqual([
      expect.stringContaining("invalid_history"), expect.stringContaining("issuer_mismatch"), expect.stringContaining("invalid_history"),
    ]);
    const list = host.querySelector("nh-attempt-list")!;
    expect(panel.nextElementSibling).toBe(list);
    expect(list).toMatchObject({ attempts: gates.map(legId => ({ legId, outcome: "gate_blocked" })) });
    expect(host.querySelector(".nh-log-continuity summary")?.textContent).toMatch(/XING-8.*invalid_history/s);
  });

  it("chỉ dùng skipped_leg_id hợp lệ đúng nguồn và request, không đoán từ leg hay provider", () => {
    const ev = skip("XING-8", "invalid_history");
    expect(dialog([ev], "r2").querySelector(".nh-log-skips")).toBeNull();
    const host = dialog([
      { ...ev, request_id: "r2" }, { ...ev, category: "other" }, { ...ev, source: "other" },
      { ...ev, event_code: "NH_REQUEST_DEADLINE_STARTED" },
      { ...skip(undefined, "credential_pause"), leg_id: "old", provider_id: "other" },
      skip(null, "attempt_timeout"), skip(42, "issuer_mismatch"), skip("  ", "route_loop"),
      skip("Bearer secret", "invalid_history"), skip("<b>secret</b>", "invalid_history"),
    ]);
    expect(host.querySelector(".nh-log-skips")).toBeNull();
    expect(host.querySelector(".nh-log-continuity")?.textContent).not.toMatch(/secret|XING-8/);
  });

  it("giữ leg lặp, ẩn mã lạ và không suy tổng số lần gửi từ mốc giữa", () => {
    const host = dialog([skip("A-1", "dispatch_reserve"), skip("A-1", "dispatch_reserve"), skip("B-1", "secret_raw")]);
    const panel = host.querySelector(".nh-log-skips")!;
    expect(panel.textContent).toContain("3 lượt");
    expect(panel.textContent).toContain("dispatch_reserve");
    expect(panel.textContent).toContain("Chưa rõ lý do");
    expect(panel.textContent).not.toMatch(/secret|lần gửi upstream/);
    expect(Array.from(panel.querySelectorAll("dd code"), el => el.textContent)).toEqual(["A-1", "A-1", "B-1"]);
  });
});

describe("Logs · duy trì phiên theo request", () => {
  it("giữ từng mốc và lý do riêng, không gộp số lần gọi giữa các provider", () => {
    // Các mốc của test_continuity_incident qua get_request_diagnostics_bundle.
    const panel = show([
      event("NH_REQUEST_DEADLINE_PRESSURE", {
        request_elapsed_ms: 160000, deadline_remaining_ms: 125000, provider_reserve_ms: 75000,
        retry_count: 1, provider_attempt_count: 2, skipped_candidate_reason: "provider_reserve",
      }),
      event("NH_PROVIDER_FAILOVER_SELECTED", {
        request_elapsed_ms: 160000, deadline_remaining_ms: 125000, provider_reserve_ms: 0,
        retry_count: 2, provider_attempt_count: 1, next_provider_id: "td-2", previous_provider_id: "relay",
      }),
      event("NH_REQUEST_RECOVERY_SUCCEEDED", {
        request_elapsed_ms: 233000, deadline_remaining_ms: 285000, provider_reserve_ms: 0,
        retry_count: 2, provider_attempt_count: 1, heartbeat_count: 0, recovery_outcome: "recovered",
        cancellation_source: "", last_failure: "upstream_relay_error",
      }),
    ]);
    expect(panel).not.toBeNull();
    expect(panel!.querySelector("h3")?.textContent).toContain("Duy trì phiên");
    const rows = panel!.querySelectorAll("li");
    expect(rows).toHaveLength(3);
    expect(fields(rows[0])).toMatchObject({
      "Đã qua": "160.000 ms", "Còn lại": "125.000 ms", "Dự phòng": "75.000 ms", "Lượt gọi provider": "2",
      "Lý do bỏ qua": expect.stringContaining("provider_reserve"),
    });
    expect(fields(rows[1])["Lý do chuyển provider"]).toBe("—");
    expect(rows[1].textContent).not.toMatch(/provider_reserve|upstream_relay_error/);
    expect(fields(rows[2])).toMatchObject({
      "Kết quả": expect.stringContaining("recovered"), "Đã qua": "233.000 ms", "Còn lại": "285.000 ms",
      "Dự phòng": "0 ms", "Thử lại": "2", "Lượt gọi provider": "1", Heartbeat: "0",
      "Lỗi gần nhất": expect.stringContaining("upstream_relay_error"),
    });
  });

  it("tách thời gian của lần thử khỏi giới hạn toàn request và không coi mốc cuối là kết quả", () => {
    const panel = show([
      event("NH_REQUEST_DEADLINE_STARTED", null),
      event("NH_REQUEST_DEADLINE_PRESSURE", { skipped_candidate_reason: "attempt_timeout", deadline_remaining_ms: 3000 }),
    ]);
    const open = panel!.querySelector("details[open]")!;
    expect(fields(open)).toMatchObject({
      "Lý do bỏ qua": "Hết thời gian của lần thử (attempt_timeout)", "Còn lại": "3.000 ms",
    });
    expect(panel!.textContent).not.toMatch(/router_deadline|Thành công/);
    expect(panel!.querySelector("details")!.open).toBe(false);
  });

  it.each(["router_deadline", "downstream_disconnect", "cancelled_unknown"])("giữ nguồn hủy %s", (source) => {
    const code = source === "router_deadline" ? "NH_REQUEST_DEADLINE_EXHAUSTED" : "NH_REQUEST_RECOVERY_EXHAUSTED";
    const panel = show([event(code, { recovery_outcome: source, cancellation_source: source, heartbeat_count: 3 })]);
    expect(panel).not.toBeNull();
    expect(fields(panel!)).toMatchObject({ "Nguồn hủy": expect.stringContaining(source), Heartbeat: "3", "Còn lại": "—" });
  });

  it("không suy diễn từ HTTP, heartbeat, giá trị sai kiểu hay dữ liệu ngoài danh sách cho phép", () => {
    const panel = show([event("NH_REQUEST_COMPLETED", {
      heartbeat_count: 4, request_elapsed_ms: null, provider_reserve_ms: -1, deadline_remaining_ms: "0",
      retry_count: false, provider_attempt_count: 1.5, recovery_outcome: "sk-secret", last_failure: "secret_raw",
      cancellation_source: "Bearer secret", prompt: "secret", headers: { authorization: "secret" },
    })]);
    expect(panel).not.toBeNull();
    expect(fields(panel!)).toMatchObject({
      "Kết quả": "—", "Đã qua": "—", "Còn lại": "—", "Dự phòng": "—", "Thử lại": "—", "Lượt gọi provider": "—", Heartbeat: "4",
    });
    expect(panel!.outerHTML).not.toMatch(/secret|success|thành công/i);
  });

  it("bỏ qua request khác, mã lạ, nguồn khác và log cũ", () => {
    const ev = event("NH_REQUEST_COMPLETED", { recovery_outcome: "success" });
    expect(show([ev], "r2")).toBeNull();
    expect(show([{ ...ev, request_id: "r2" }, { ...ev, source: "other" }, event("NH_UNKNOWN", {})])).toBeNull();
    expect(show([])).toBeNull();
  });
});
