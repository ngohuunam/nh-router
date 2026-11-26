export type ErrorClassKey = "5xx" | "429" | "timeout" | "stream_error" | "key_exhausted" | "4xx" | "turn_limit";
export type StepActionKey = "retry" | "cooldown_key" | "mark_key_dead" | "next_key" | "next_leg" | "stop";
export type ErrorPresetKey = "standard" | "persistent" | "fail_fast" | "custom";

export interface ErrorScriptStep {
  action: StepActionKey | string;
  times?: number;
  seconds?: number;
}

export type NhErrorScriptMap = Record<string, ErrorScriptStep[]>;

export interface NhErrorScriptDonor {
  legId: string;
  label: string;
  preset?: ErrorPresetKey;
  script: NhErrorScriptMap;
}

export const ERROR_CLASSES: Array<{
  key: ErrorClassKey;
  label: string;
  severity: "error" | "warning" | "neutral";
  desc: string;
  note?: string;
}> = [
  { key: "5xx", label: "5xx", severity: "error", desc: "Lỗi máy chủ upstream (500–599)" },
  { key: "429", label: "429", severity: "warning", desc: "Vượt giới hạn tốc độ (Rate limit)" },
  { key: "timeout", label: "Timeout", severity: "warning", desc: "Quá thời gian chờ phản hồi" },
  {
    key: "stream_error",
    label: "Stream đứt",
    severity: "error",
    desc: "Ngắt kết nối giữa chừng khi đang stream",
    note: "Không thử lại để tránh trả trùng chữ",
  },
  { key: "key_exhausted", label: "Key hết hạn mức", severity: "error", desc: "API key / quota báo hết tiền hoặc vô hiệu" },
  {
    key: "4xx",
    label: "4xx",
    severity: "neutral",
    desc: "Lỗi request từ client (400/401/403...)",
    note: "Không failover vì lỗi do request",
  },
  {
    key: "turn_limit",
    label: "Hết lượt",
    severity: "warning",
    desc: "Chạm giới hạn lượt ở Leg / Provider / Key",
    note: "Mặc định nhảy leg kế; chỉ Dừng (HTTP 400) khi đã đặt giới hạn lượt > 0",
  },
];

export const TURN_LIMIT_STEP_OPTIONS: Array<{ id: "next_leg" | "stop"; label: string; description: string }> = [
  { id: "next_leg", label: "Leg kế (Failover)", description: "Bỏ qua leg này tới khi reset và nhảy sang leg sau" },
  { id: "stop", label: "Dừng (HTTP 400)", description: "Dừng dây và trả HTTP 400 về client" },
];

export const STEP_OPTIONS: Array<{ id: StepActionKey; label: string; description: string }> = [
  { id: "retry", label: "Thử lại ×n", description: "Gọi lại cùng key hiện tại" },
  { id: "cooldown_key", label: "Cooldown key Ns", description: "Tạm nghỉ key trong N giây" },
  { id: "mark_key_dead", label: "Đánh dấu key chết", description: "Ngưng dùng key tới khi phục hồi (không đứng cuối)" },
  { id: "next_key", label: "Key kế", description: "Chuyển sang key tiếp theo của leg này" },
  { id: "next_leg", label: "Leg kế", description: "Kết thúc: failover sang leg sau" },
  { id: "stop", label: "Dừng", description: "Kết thúc: trả lỗi ngay cho client" },
];

export const PRESET_SCRIPTS: Record<Exclude<ErrorPresetKey, "custom">, NhErrorScriptMap> = {
  standard: {
    "5xx": [{ action: "retry", times: 1 }, { action: "next_leg" }],
    "429": [{ action: "cooldown_key", seconds: 15 }, { action: "next_key" }, { action: "next_leg" }],
    timeout: [{ action: "next_leg" }],
    stream_error: [{ action: "stop" }],
    key_exhausted: [{ action: "mark_key_dead" }, { action: "next_key" }, { action: "next_leg" }],
    "4xx": [{ action: "stop" }],
    turn_limit: [{ action: "next_leg" }],
  },
  persistent: {
    "5xx": [{ action: "retry", times: 2 }, { action: "next_key" }, { action: "next_leg" }],
    "429": [{ action: "cooldown_key", seconds: 15 }, { action: "next_key" }, { action: "retry", times: 1 }, { action: "next_leg" }],
    timeout: [{ action: "retry", times: 1 }, { action: "next_leg" }],
    stream_error: [{ action: "stop" }],
    key_exhausted: [{ action: "mark_key_dead" }, { action: "next_key" }, { action: "next_leg" }],
    "4xx": [{ action: "stop" }],
    turn_limit: [{ action: "next_leg" }],
  },
  fail_fast: {
    "5xx": [{ action: "stop" }],
    "429": [{ action: "stop" }],
    timeout: [{ action: "stop" }],
    stream_error: [{ action: "stop" }],
    key_exhausted: [{ action: "stop" }],
    "4xx": [{ action: "stop" }],
    turn_limit: [{ action: "next_leg" }],
  },
};

export function cloneErrorScript(src: NhErrorScriptMap | undefined | null): NhErrorScriptMap {
  const base = PRESET_SCRIPTS.standard;
  const out: NhErrorScriptMap = {};
  for (const ec of ERROR_CLASSES) {
    const raw = src?.[ec.key];
    const list = Array.isArray(raw) && raw.length > 0 ? raw : base[ec.key];
    out[ec.key] = list.map((s) => ({ ...s }));
  }
  return out;
}

export function validateErrorScriptMap(
  script: NhErrorScriptMap,
  turnLimitEligible = true,
): { errors: string[]; warnings: string[] } {
  const errors: string[] = [];
  const warnings: string[] = [];
  for (const ec of ERROR_CLASSES) {
    const steps = script[ec.key] || [];
    if (steps.length === 0) {
      errors.push(`Lớp ${ec.label} chưa có bước nào.`);
      continue;
    }
    const last = steps[steps.length - 1]?.action;
    if (last !== "next_leg" && last !== "stop") {
      errors.push(`Lớp ${ec.label} phải kết thúc bằng "Leg kế" hoặc "Dừng".`);
    }
    if (last === "mark_key_dead") {
      errors.push(`Lớp ${ec.label}: "Đánh dấu key chết" không thể đứng cuối chuỗi.`);
    }
    if (ec.key === "turn_limit") {
      if (steps.some((s) => s.action !== "next_leg" && s.action !== "stop")) {
        errors.push('Lớp Hết lượt chỉ hỗ trợ "Leg kế" hoặc "Dừng".');
      }
      if (!turnLimitEligible && steps.some((s) => s.action === "stop")) {
        errors.push('Không thể chọn "Dừng (HTTP 400)" khi Leg, Provider và Key chưa đặt giới hạn lượt > 0.');
      }
    }
    if (ec.key === "stream_error" && steps.some((s) => s.action === "retry")) {
      warnings.push("Stream đứt có bước Thử lại: có nguy cơ trả trùng nội dung.");
    }
  }
  return { errors, warnings };
}
