import {
  ERROR_CLASSES,
  type CustomErrorRule,
  type ErrorClassKey,
  type ErrorScriptStep,
  type NhErrorScriptMap,
} from "./nh-error-script-dialog.types";

export interface RuleMatchPreview {
  matchedKind: "custom" | "builtin";
  matchedKey: string;
  matchedLabel: string;
  stepsTrace: string[];
  lockSummary: string;
}

const QUOTA_429_MARKERS = ["insufficient_quota", "insufficient_balance", "payment_required"];

export function parseStatusCodesText(raw: string): { codes: Array<number | string>; error: string } {
  const trimmed = (raw || "").trim();
  if (!trimmed) return { codes: [], error: "" };
  const tokens = trimmed.split(/[\s,]+/).map((t) => t.trim().toLowerCase()).filter(Boolean);
  const codes: Array<number | string> = [];
  for (const tok of tokens) {
    if (tok === "any" || tok === "*") continue;
    if (tok === "4xx" || tok === "5xx") {
      if (!codes.includes(tok)) codes.push(tok);
      continue;
    }
    const num = Number(tok);
    if (!Number.isInteger(num) || num < 100 || num > 599) {
      return { codes, error: `Mã HTTP không hợp lệ: "${tok}" (dùng 100–599, 4xx, 5xx)` };
    }
    if (!codes.includes(num)) codes.push(num);
  }
  return { codes, error: "" };
}

export function formatStatusCodesText(codes: Array<number | string> | undefined): string {
  if (!Array.isArray(codes) || codes.length === 0) return "";
  return codes.join(", ");
}

export function formatStepSummaryChip(step: ErrorScriptStep): string {
  if (step.action === "retry") {
    const t = step.times ?? 1;
    const d = step.delay_ms && step.delay_ms > 0 ? ` · ${step.delay_ms}ms${step.backoff === "exponential" ? "↗" : ""}` : "";
    return `Thử lại ×${t}${d}`;
  }
  if (step.action === "cooldown_key") {
    const s = step.seconds ?? 15;
    const extras: string[] = [];
    if (step.respect_retry_after) extras.push("RA");
    if (step.after_failures && step.after_failures > 1) extras.push(`≥${step.after_failures} lỗi`);
    return `Cooldown ${s}s${extras.length ? ` (${extras.join(", ")})` : ""}`;
  }
  if (step.action === "mark_key_dead") {
    const af = step.after_failures && step.after_failures > 1 ? ` (≥${step.after_failures} lỗi)` : "";
    return `Khóa key chết${af}`;
  }
  if (step.action === "next_key") return "Key kế";
  if (step.action === "next_leg") return "Leg kế";
  return "Dừng";
}

function ruleMatches(rule: CustomErrorRule, code: number, bodyText: string): boolean {
  if (rule.enabled === false) return false;
  const codes = Array.isArray(rule.status_codes) ? rule.status_codes : [];
  const pat = (rule.body_pattern || "").trim();
  if (codes.length === 0 && !pat) return false;
  if (codes.length > 0) {
    const ok = codes.some((c) => {
      if (typeof c === "number") return c === code;
      const s = String(c).toLowerCase();
      if (s === "4xx") return code >= 400 && code <= 499;
      if (s === "5xx") return code >= 500 && code <= 599;
      if (s === "any" || s === "*") return true;
      return Number(s) === code;
    });
    if (!ok) return false;
  }
  if (pat) {
    if (pat.startsWith("re:")) {
      const rx = pat.slice(3).trim();
      if (!rx) return false;
      try {
        if (!new RegExp(rx, "i").test(bodyText)) return false;
      } catch {
        return false;
      }
    } else if (!bodyText.toLowerCase().includes(pat.toLowerCase())) {
      return false;
    }
  }
  return true;
}

function classifyBuiltin(code: number, bodyText: string): { key: ErrorClassKey; specialNote?: string } {
  const low = (bodyText || "").toLowerCase();
  if (code === 403 && low.includes("client_not_allowed")) {
    return { key: "4xx", specialNote: "403 client_not_allowed → tự động nhảy Leg kế (không khóa key)" };
  }
  if (code === 401 || code === 402 || code === 403) {
    return { key: "key_exhausted" };
  }
  if (code === 429 && QUOTA_429_MARKERS.some((m) => low.includes(m))) {
    return { key: "key_exhausted" };
  }
  if (code === 429) return { key: "429" };
  if (code >= 400 && code <= 499) return { key: "4xx" };
  return { key: "5xx" };
}

export function simulateErrorRuleMatch(
  script: NhErrorScriptMap,
  opts: { statusCode: number; bodyText: string; retryAfterSec?: number | null; failureCount?: number },
): RuleMatchPreview {
  const code = Number(opts.statusCode || 500);
  const body = String(opts.bodyText || "");
  const streak = Math.max(1, Number(opts.failureCount || 1));
  const raSec = opts.retryAfterSec != null && opts.retryAfterSec > 0 ? opts.retryAfterSec : null;
  const autoLock = script.auto_lock_keys !== false;

  const customRules = Array.isArray(script.custom_rules) ? script.custom_rules : [];
  for (let i = 0; i < customRules.length; i += 1) {
    const r = customRules[i]!;
    if (ruleMatches(r, code, body)) {
      const trace = buildExecutionTrace(r.steps || [], autoLock, streak, raSec);
      return {
        matchedKind: "custom",
        matchedKey: `custom:${r.id}`,
        matchedLabel: `Kịch bản tùy chỉnh #${i + 1}: ${r.name || r.id}`,
        stepsTrace: trace.steps,
        lockSummary: trace.lockSummary,
      };
    }
  }

  const builtin = classifyBuiltin(code, body);
  if (builtin.specialNote) {
    return {
      matchedKind: "builtin",
      matchedKey: `builtin:${builtin.key}`,
      matchedLabel: "Quy tắc bảo vệ 403 client_not_allowed",
      stepsTrace: ["Leg kế (Failover)"],
      lockSummary: builtin.specialNote,
    };
  }
  const meta = ERROR_CLASSES.find((e) => e.key === builtin.key)!;
  const steps = script[builtin.key] || [];
  const trace = buildExecutionTrace(steps, autoLock, streak, raSec);
  return {
    matchedKind: "builtin",
    matchedKey: `builtin:${builtin.key}`,
    matchedLabel: `Lớp mặc định: ${meta.label} (${meta.desc})`,
    stepsTrace: trace.steps,
    lockSummary: trace.lockSummary,
  };
}

function buildExecutionTrace(
  steps: ErrorScriptStep[],
  autoLock: boolean,
  streak: number,
  raSec: number | null,
): { steps: string[]; lockSummary: string } {
  const out: string[] = [];
  const lockNotes: string[] = [];
  for (const st of steps) {
    if (st.action === "cooldown_key" || st.action === "mark_key_dead") {
      const need = Math.max(1, Number(st.after_failures || 1));
      if (!autoLock) {
        lockNotes.push("Bỏ qua khóa key (đang tắt Tự động khóa key)");
        continue;
      }
      if (streak < need) {
        lockNotes.push(`Chưa khóa key (lần lỗi ${streak}/${need})`);
        continue;
      }
      if (st.action === "cooldown_key") {
        const effSec = st.respect_retry_after && raSec != null ? `${raSec}s theo Retry-After` : `${st.seconds ?? 15}s`;
        out.push(`Cooldown ${effSec}`);
        lockNotes.push(`Tạm khóa key (${effSec})`);
      } else {
        out.push("Đánh dấu key chết");
        lockNotes.push("Khóa cứng key (Dead)");
      }
    } else {
      out.push(formatStepSummaryChip(st));
    }
  }
  return {
    steps: out.length > 0 ? out : ["Leg kế"],
    lockSummary: lockNotes.join(" · ") || "Không khóa key",
  };
}
