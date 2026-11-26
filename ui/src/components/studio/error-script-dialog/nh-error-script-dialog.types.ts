export type ErrorClassKey = "5xx" | "429" | "timeout" | "stream_error" | "key_exhausted" | "4xx" | "turn_limit";
export type StepActionKey = "retry" | "cooldown_key" | "mark_key_dead" | "next_key" | "next_leg" | "stop";
export type ErrorPresetKey = "standard" | "persistent" | "fail_fast" | "custom";
export type StepBackoffMode = "fixed" | "exponential";

export interface ErrorScriptStep {
  action: StepActionKey | string;
  times?: number;
  seconds?: number;
  delay_ms?: number;
  backoff?: StepBackoffMode;
  respect_retry_after?: boolean;
  after_failures?: number;
}

export interface CustomErrorRule {
  id: string;
  name: string;
  enabled: boolean;
  status_codes: Array<number | string>;
  body_pattern: string;
  steps: ErrorScriptStep[];
}

export interface NhErrorScriptMap {
  "5xx"?: ErrorScriptStep[];
  "429"?: ErrorScriptStep[];
  timeout?: ErrorScriptStep[];
  stream_error?: ErrorScriptStep[];
  key_exhausted?: ErrorScriptStep[];
  "4xx"?: ErrorScriptStep[];
  turn_limit?: ErrorScriptStep[];
  custom_rules?: CustomErrorRule[];
  auto_lock_keys?: boolean;
  [key: string]: any;
}

export interface NhErrorScriptDonor {
  legId: string;
  label: string;
  providerId?: string;
  preset?: ErrorPresetKey;
  script: NhErrorScriptMap;
  turnLimitEligible?: boolean;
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
  {
    key: "key_exhausted",
    label: "Key hết hạn mức",
    severity: "error",
    desc: "HTTP 401/402/403 hoặc quota báo hết tiền / vô hiệu",
  },
  {
    key: "4xx",
    label: "4xx",
    severity: "neutral",
    desc: "Lỗi 4xx khác từ client (400/404/413/422…)",
    note: "401/402/403 mặc định vào Key hết hạn mức",
  },
  {
    key: "turn_limit",
    label: "Hết lượt",
    severity: "warning",
    desc: "Chạm giới hạn lượt ở Leg / Provider / Key",
    note: "Chỉ Dừng (HTTP 400) khi đã đặt giới hạn lượt > 0",
  },
];

export const TURN_LIMIT_STEP_OPTIONS: Array<{ id: "next_leg" | "stop"; label: string; description: string }> = [
  { id: "next_leg", label: "Leg kế (Failover)", description: "Bỏ qua leg này tới khi reset và nhảy sang leg sau" },
  { id: "stop", label: "Dừng (HTTP 400)", description: "Dừng dây và trả HTTP 400 về client" },
];

export const STEP_OPTIONS: Array<{ id: StepActionKey; label: string; description: string }> = [
  { id: "retry", label: "Thử lại ×n", description: "Gọi lại cùng key hiện tại (hỗ trợ delay/backoff)" },
  { id: "cooldown_key", label: "Cooldown key Ns", description: "Tạm nghỉ key N giây (hỗ trợ Retry-After & ngưỡng lỗi)" },
  { id: "mark_key_dead", label: "Đánh dấu key chết", description: "Khóa key tới khi phục hồi (hỗ trợ ngưỡng lỗi liên tiếp)" },
  { id: "next_key", label: "Key kế", description: "Chuyển sang key tiếp theo của leg này" },
  { id: "next_leg", label: "Leg kế", description: "Kết thúc: failover sang leg sau" },
  { id: "stop", label: "Dừng", description: "Kết thúc: trả lỗi ngay cho client" },
];

export interface CustomRuleTemplate {
  id: string;
  label: string;
  description: string;
  rule: Omit<CustomErrorRule, "id">;
}

export const CUSTOM_RULE_TEMPLATES: CustomRuleTemplate[] = [
  {
    id: "tpl_401_dead",
    label: "401 Key sai / thu hồi → Khóa key",
    description: "Tách riêng HTTP 401: đánh dấu key chết rồi chuyển key/leg kế",
    rule: {
      name: "401 Key vô hiệu",
      enabled: true,
      status_codes: [401],
      body_pattern: "",
      steps: [{ action: "mark_key_dead" }, { action: "next_key" }, { action: "next_leg" }],
    },
  },
  {
    id: "tpl_402_cooldown",
    label: "402 Hết số dư → Cooldown 60s & Đổi key",
    description: "Tách riêng HTTP 402: tạm nghỉ 60s thay vì đánh chết key ngay",
    rule: {
      name: "402 Hết số dư tạm thời",
      enabled: true,
      status_codes: [402],
      body_pattern: "",
      steps: [{ action: "cooldown_key", seconds: 60 }, { action: "next_key" }, { action: "next_leg" }],
    },
  },
  {
    id: "tpl_403_waf",
    label: "403 Cloudflare / Chặn UA → Leg kế (không khóa key)",
    description: "Khi upstream chặn WAF/User-Agent: nhảy ngay sang leg kế mà không khóa key",
    rule: {
      name: "403 Chặn WAF / User-Agent",
      enabled: true,
      status_codes: [403],
      body_pattern: "re:cloudflare|client_not_allowed|forbidden|access denied",
      steps: [{ action: "next_leg" }],
    },
  },
  {
    id: "tpl_400_ctx",
    label: "400 Vượt giới hạn Context → Leg kế",
    description: "Request quá dài cho model này → failover sang model tiếp theo có context lớn hơn",
    rule: {
      name: "400 Vượt độ dài ngữ cảnh",
      enabled: true,
      status_codes: [400],
      body_pattern: "re:context_length|max_tokens|too long|prompt is too long",
      steps: [{ action: "next_leg" }],
    },
  },
  {
    id: "tpl_529_overload",
    label: "529 / 503 Quá tải → Thử lại backoff + Cooldown",
    description: "Thử lại 2 lần có trễ tăng dần rồi cooldown theo Retry-After",
    rule: {
      name: "529/503 Upstream quá tải",
      enabled: true,
      status_codes: [529, 503],
      body_pattern: "re:overloaded|capacity|rate_limit",
      steps: [
        { action: "retry", times: 2, delay_ms: 1000, backoff: "exponential" },
        { action: "cooldown_key", seconds: 20, respect_retry_after: true },
        { action: "next_leg" },
      ],
    },
  },
  {
    id: "tpl_404_model",
    label: "404 Model không tồn tại → Leg kế",
    description: "Khi tên model bị gỡ hoặc sai trên upstream → nhảy sang leg kế",
    rule: {
      name: "404 Model không khả dụng",
      enabled: true,
      status_codes: [404],
      body_pattern: "",
      steps: [{ action: "next_leg" }],
    },
  },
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
    const list = Array.isArray(raw) && raw.length > 0 ? raw : base[ec.key]!;
    out[ec.key] = list.map((s) => ({ ...s }));
  }
  if (src?.auto_lock_keys === false) {
    out.auto_lock_keys = false;
  }
  if (Array.isArray(src?.custom_rules) && src.custom_rules.length > 0) {
    out.custom_rules = src.custom_rules.map((r, idx) => ({
      id: r.id || `cr-${idx + 1}`,
      name: r.name || `Rule #${idx + 1}`,
      enabled: r.enabled !== false,
      status_codes: Array.isArray(r.status_codes) ? [...r.status_codes] : [],
      body_pattern: r.body_pattern || "",
      steps: Array.isArray(r.steps) && r.steps.length > 0 ? r.steps.map((s) => ({ ...s })) : [{ action: "next_leg" }],
    }));
  }
  return out;
}

function validateStepList(label: string, steps: ErrorScriptStep[], errors: string[]): void {
  if (!Array.isArray(steps) || steps.length === 0) {
    errors.push(`${label} chưa có bước nào.`);
    return;
  }
  const last = steps[steps.length - 1]?.action;
  if (last !== "next_leg" && last !== "stop") {
    errors.push(`${label} phải kết thúc bằng "Leg kế" hoặc "Dừng".`);
  }
  for (let i = 0; i < steps.length; i += 1) {
    if (steps[i]?.action === "mark_key_dead") {
      if (i === steps.length - 1) {
        errors.push(`${label}: "Đánh dấu key chết" không thể đứng cuối chuỗi.`);
      } else if (!["next_key", "next_leg", "stop"].includes(String(steps[i + 1]?.action))) {
        errors.push(`${label}: sau "Đánh dấu key chết" phải là Key kế, Leg kế hoặc Dừng.`);
      }
    }
  }
}

export const MAX_CUSTOM_RULES = 30;
export const MAX_BODY_PATTERN_LEN = 256;
const _REDOS_RX = /\([^()]*[*+?][^()]*\)\s*[*+?]|\(\.\*\)\+/;

export function validateErrorScriptMap(
  script: NhErrorScriptMap,
  turnLimitEligible = true,
  keyCount = 0,
): { errors: string[]; warnings: string[] } {
  const errors: string[] = [];
  const warnings: string[] = [];
  for (const ec of ERROR_CLASSES) {
    const steps = script[ec.key] || [];
    validateStepList(`Lớp ${ec.label}`, steps, errors);
    if (ec.key === "turn_limit" && steps.length > 0) {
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
  const customRules = Array.isArray(script.custom_rules) ? script.custom_rules : [];
  if (customRules.length > MAX_CUSTOM_RULES) {
    errors.push(`Quá ${MAX_CUSTOM_RULES} kịch bản tùy chỉnh (hiện có ${customRules.length}).`);
  }
  customRules.forEach((rule, idx) => {
    const lbl = `Kịch bản tùy chỉnh #${idx + 1} (${rule.name || rule.id})`;
    const hasCodes = Array.isArray(rule.status_codes) && rule.status_codes.length > 0;
    const rawBody = rule.body_pattern || "";
    const pat = rawBody.trim();
    if (rawBody.length > MAX_BODY_PATTERN_LEN) {
      errors.push(`${lbl}: mẫu nội dung vượt quá ${MAX_BODY_PATTERN_LEN} ký tự.`);
    }
    if (!hasCodes && !pat) {
      errors.push(`${lbl}: cần nhập ít nhất Mã HTTP hoặc Nội dung response.`);
    }
    if (pat.startsWith("re:")) {
      const rx = pat.slice(3).trim();
      if (!rx) {
        errors.push(`${lbl}: biểu thức chính quy sau "re:" đang trống.`);
      } else if (_REDOS_RX.test(rx)) {
        errors.push(`${lbl}: regex "${rx}" có lặp lồng nhau dễ gây treo (ReDoS).`);
      } else {
        try {
          new RegExp(rx, "i");
        } catch {
          errors.push(`${lbl}: regex "${rx}" không hợp lệ.`);
        }
      }
    }
    validateStepList(lbl, rule.steps || [], errors);
  });
  if (keyCount === 1 && script.auto_lock_keys !== false) {
    const hasLock =
      ERROR_CLASSES.some((ec) => (script[ec.key] || []).some((s) => s.action === "cooldown_key" || s.action === "mark_key_dead")) ||
      customRules.some((r) => r.enabled !== false && (r.steps || []).some((s) => s.action === "cooldown_key" || s.action === "mark_key_dead"));
    if (hasLock) {
      warnings.push("Leg này chỉ có 1 key: khi khóa key sẽ tạm ngưng cả Leg (có thể nâng ngưỡng ≥N lỗi hoặc tắt Tự động khóa key).");
    }
  }
  return { errors, warnings };
}
