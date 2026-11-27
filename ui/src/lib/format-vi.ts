/** Formatters chuẩn tiếng Việt (UI-SPEC.md §1 & PAGE-DASHBOARD.md). */

export function formatNumber(value: number | null | undefined, maximumFractionDigits = 0): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return "0";
  return n.toLocaleString("vi-VN", { maximumFractionDigits });
}

export function formatVnd(value: number | null | undefined): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return "0đ";
  return `${Math.round(n).toLocaleString("vi-VN")}đ`;
}

export function formatTokens(value: number | null | undefined): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n) || n <= 0) return "0";
  if (n >= 1_000_000) {
    return `${(n / 1_000_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}M`;
  }
  if (n >= 1_000) {
    return `${(n / 1_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}k`;
  }
  return Math.round(n).toLocaleString("vi-VN");
}

export function formatPct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  return `${Number(value).toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits })}%`;
}

export function formatTime(tsSeconds: number | null | undefined): string {
  if (!tsSeconds) return "—";
  const d = new Date(tsSeconds > 1e12 ? tsSeconds : tsSeconds * 1000);
  return d.toLocaleTimeString("vi-VN", { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function formatShortTime(tsSeconds: number | null | undefined): string {
  if (!tsSeconds) return "—";
  const d = new Date(tsSeconds > 1e12 ? tsSeconds : tsSeconds * 1000);
  return d.toLocaleTimeString("vi-VN", { hour12: false, hour: "2-digit", minute: "2-digit" });
}

export function formatDate(tsSeconds: number | null | undefined): string {
  if (!tsSeconds) return "—";
  const d = new Date(tsSeconds > 1e12 ? tsSeconds : tsSeconds * 1000);
  return d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
}

export function formatDateTime(tsSeconds: number | null | undefined): string {
  if (!tsSeconds) return "—";
  const d = new Date(tsSeconds > 1e12 ? tsSeconds : tsSeconds * 1000);
  const dateStr = d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
  const timeStr = d.toLocaleTimeString("vi-VN", { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return `${dateStr} ${timeStr}`;
}

export function formatCompactDateTime(tsSeconds: number | null | undefined): string {
  if (!tsSeconds) return "—";
  const d = new Date(tsSeconds > 1e12 ? tsSeconds : tsSeconds * 1000);
  const dm = d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
  const hms = d.toLocaleTimeString("vi-VN", { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return `${dm} ${hms}`;
}

export function formatCompactShortDateTime(tsSeconds: number | null | undefined): string {
  if (!tsSeconds) return "—";
  const d = new Date(tsSeconds > 1e12 ? tsSeconds : tsSeconds * 1000);
  const dm = d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
  const hm = d.toLocaleTimeString("vi-VN", { hour12: false, hour: "2-digit", minute: "2-digit" });
  return `${dm} ${hm}`;
}

export function formatDurationCompact(ms: number | null | undefined): string {
  const n = Number(ms ?? 0);
  if (!Number.isFinite(n) || n <= 0) return "0ms";
  if (n < 1000) return `${Math.round(n)}ms`;
  if (n < 60_000) return `${(n / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}s`;
  if (n < 3_600_000) {
    return `${(n / 60_000).toLocaleString("vi-VN", { maximumFractionDigits: n >= 600_000 ? 0 : 1 })}m`;
  }
  return `${(n / 3_600_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}h`;
}

export function formatDateHeader(date = new Date()): string {
  return date.toLocaleDateString("vi-VN", {
    weekday: "long",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

export function calcCachePct(inputTokens: number, cachedTokens: number): number | null {
  const inp = Math.max(0, Number(inputTokens || 0));
  if (inp <= 0) return null;
  const cached = Math.min(Math.max(0, Number(cachedTokens || 0)), inp);
  return Math.round((cached * 100) / inp);
}

export function commandShortcutHint(): string {
  const plat = typeof navigator !== "undefined" ? `${navigator.platform || ""} ${navigator.userAgent || ""}` : "";
  return /Mac|iPhone|iPad|iPod/i.test(plat) ? "⌘K" : "Ctrl+K";
}

export function chainVariantForType(
  requestType: string,
): "chain-text" | "chain-vision" | "chain-image" | "chain-video" {
  const up = (requestType || "").toUpperCase();
  if (up === "VISION") return "chain-vision";
  if (up === "IMAGE") return "chain-image";
  if (up === "VIDEO") return "chain-video";
  return "chain-text";
}

export function chainLabelForType(requestType: string): string {
  const up = (requestType || "").toUpperCase();
  if (up === "VISION") return "VISION";
  if (up === "IMAGE") return "SINH ẢNH";
  if (up === "VIDEO") return "SINH VIDEO";
  return "TEXT + TOOL";
}

export function truncateMiddle(text: string | null | undefined, maxLen = 16, head = 7, tail = 5): string {
  const s = String(text ?? "").trim();
  if (!s) return "—";
  if (s.length <= maxLen) return s;
  return `${s.slice(0, head)}…${s.slice(-tail)}`;
}

const PROTO_META: Record<string, { abbr: string; name: string }> = {
  openai: { abbr: "OAI", name: "OpenAI Chat (/v1/chat/completions)" },
  openai_chat: { abbr: "OAI", name: "OpenAI Chat (/v1/chat/completions)" },
  openai_responses: { abbr: "RESP", name: "OpenAI Responses (/v1/responses)" },
  anthropic: { abbr: "ANT", name: "Anthropic Messages (/v1/messages)" },
  anthropic_messages: { abbr: "ANT", name: "Anthropic Messages (/v1/messages)" },
  gemini: { abbr: "GEM", name: "Google Gemini (v1beta)" },
  gemini_v1beta: { abbr: "GEM", name: "Google Gemini (v1beta)" },
};

export function shortProto(proto: string | null | undefined): string {
  const k = String(proto ?? "").trim().toLowerCase();
  if (!k) return "";
  return PROTO_META[k]?.abbr ?? k.slice(0, 4).toUpperCase();
}

export function formatBridgeBadge(
  srcProto: string | null | undefined,
  dstProto: string | null | undefined,
): { label: string; title: string; bridged: boolean } | null {
  const s = shortProto(srcProto);
  const d = shortProto(dstProto);
  if (!s && !d) return null;
  const sKey = String(srcProto ?? "").trim().toLowerCase();
  const dKey = String(dstProto ?? "").trim().toLowerCase();
  const sName = PROTO_META[sKey]?.name ?? (sKey || s);
  const dName = PROTO_META[dKey]?.name ?? (dKey || d);
  if (s && d) {
    if (s === d) return { label: s, title: `Giữ nguyên giao thức: ${sName}`, bridged: false };
    return { label: `${s}→${d}`, title: `Dịch giao thức: ${sName} → ${dName}`, bridged: true };
  }
  if (s) return { label: `${s}→—`, title: `Đầu vào: ${sName} (chưa gọi upstream)`, bridged: false };
  return { label: `→${d}`, title: `Upstream: ${dName} (bản ghi cũ chưa lưu giao thức vào)`, bridged: false };
}

export interface TokenBreakdownView {
  inputText: string;
  outputText: string;
  cacheText: string;
  pctText: string;
  hasCache: boolean;
  title: string;
}

export function formatTokenBreakdown(
  inputTokens: number | null | undefined,
  outputTokens: number | null | undefined,
  cachedTokens: number | null | undefined,
  cachePct?: number | null,
): TokenBreakdownView {
  const inp = Math.max(0, Number(inputTokens ?? 0));
  const out = Math.max(0, Number(outputTokens ?? 0));
  const cached = Math.max(0, Number(cachedTokens ?? 0));
  const computed = calcCachePct(inp, cached);
  const hasExplicit = cachePct !== null && cachePct !== undefined && Number.isFinite(Number(cachePct));
  const effPct = hasExplicit ? Number(cachePct) : computed;
  const pctText = effPct === null ? "0%" : formatPct(effPct, Number.isInteger(effPct) ? 0 : 1);
  const inputText = formatTokens(inp);
  const outputText = formatTokens(out);
  const cacheText = formatTokens(cached);
  return {
    inputText,
    outputText,
    cacheText,
    pctText,
    hasCache: cached > 0 || (effPct ?? 0) > 0,
    title: `Input: ${formatNumber(inp)} · Output: ${formatNumber(out)} · Cache: ${formatNumber(cached)} (${pctText})`,
  };
}

export interface ErrorStageBadge {
  label: string;
  variant: "error" | "warning" | "neutral" | "info";
  title: string;
}

export function formatErrorStageBadge(item: {
  outcome_category?: string | null;
  status_code?: number | null;
  final_error_class?: string | null;
  final_error_message?: string | null;
}): ErrorStageBadge | null {
  const oc = String(item.outcome_category || "").trim();
  const st = Number(item.status_code ?? 0);
  const ec = String(item.final_error_class || "").trim();
  const msg = String(item.final_error_message || "").trim();
  if (oc === "gate_blocked_all") {
    if (/hết lượt prompt|prompt turn limit/i.test(msg)) {
      return { label: "Hết lượt prompt", variant: "warning", title: msg };
    }
    return { label: "AND-Gate chặn", variant: "warning", title: msg || "Yêu cầu bị cổng năng lực (AND-Gate) của Leg chặn" };
  }
  if (oc === "unassigned_type") {
    return { label: "Chưa gán dây", variant: "warning", title: msg || "Client chưa được gán Template cho loại request này" };
  }
  if (oc === "client_disabled") {
    return { label: "Client tắt", variant: "neutral", title: msg || "Client đang bị vô hiệu hóa" };
  }
  if (ec === "turn_limit" || /hết lượt prompt|prompt turn limit/i.test(msg)) {
    return { label: "Hết lượt prompt", variant: "warning", title: msg || "Đã chạm giới hạn lượt/prompt" };
  }
  if (oc === "client_4xx") {
    return { label: "Client 4xx", variant: "warning", title: msg || "Payload hoặc tham số từ Client không hợp lệ" };
  }
  if (ec === "client_disconnected" || st === 499) {
    return { label: "Client ngắt (499)", variant: "neutral", title: msg || "Client đóng kết nối trước khi nhận xong phản hồi" };
  }
  if (ec === "ssrf_blocked") {
    return { label: "SSRF chặn", variant: "error", title: msg || "URL upstream bị chặn bởi kiểm tra an toàn SSRF" };
  }
  if (ec === "timeout" || st === 504) {
    return { label: "Upstream Timeout", variant: "error", title: msg || "Upstream quá hạn chờ phản hồi" };
  }
  if (ec === "stream_error") {
    return { label: "Đứt luồng SSE", variant: "error", title: msg || "Luồng SSE upstream bị gián đoạn hoặc lỗi giữa chừng" };
  }
  if (ec === "429" || st === 429) {
    return { label: "Upstream 429", variant: "warning", title: msg || "Upstream giới hạn tốc độ / hết quota (429)" };
  }
  if (oc === "recovered") {
    return { label: "Đã cứu", variant: "warning", title: "Phải chuyển hướng sang Leg/Key dự phòng mới thành công" };
  }
  if (oc === "final_error" || st >= 400) {
    const label = st >= 500 ? `Upstream ${st}` : st >= 400 ? `Upstream ${st}` : "Lỗi upstream";
    return { label, variant: "error", title: msg || label };
  }
  return null;
}

export function formatTurnErrorStageBadge(turn: {
  turn_status?: string | null;
  gate_blocked_count?: number | null;
  client_4xx_count?: number | null;
  unassigned_count?: number | null;
  client_disabled_count?: number | null;
  disconnected_count?: number | null;
  error_classes?: string[] | null;
  recovered_count?: number | null;
}): { label: string; variant: "error" | "warning" | "neutral"; title: string } | null {
  const ecs = new Set((turn.error_classes ?? []).map((x) => String(x || "").trim()));
  if (ecs.has("timeout")) {
    return { label: "Upstream Timeout", variant: "error", title: "Trong lượt có request bị Upstream Timeout" };
  }
  if (ecs.has("stream_error")) {
    return { label: "Đứt luồng SSE", variant: "error", title: "Trong lượt có request đứt luồng SSE" };
  }
  if (ecs.has("ssrf_blocked")) {
    return { label: "SSRF chặn", variant: "error", title: "Trong lượt có request bị SSRF guard chặn" };
  }
  if (ecs.has("turn_limit")) {
    return { label: "Hết lượt prompt", variant: "warning", title: "Trong lượt có request chạm giới hạn lượt/prompt" };
  }
  if (ecs.has("429")) {
    return { label: "Upstream 429", variant: "warning", title: "Trong lượt có request gặp Upstream 429 / Quota" };
  }
  if ((turn.gate_blocked_count ?? 0) > 0) {
    return {
      label: `AND-Gate chặn (${turn.gate_blocked_count})`,
      variant: "warning",
      title: `${turn.gate_blocked_count} request bị cổng năng lực (AND-Gate) chặn`,
    };
  }
  if ((turn.unassigned_count ?? 0) > 0) {
    return { label: "Chưa gán dây", variant: "warning", title: `${turn.unassigned_count} request chưa gán Template` };
  }
  if ((turn.client_disabled_count ?? 0) > 0) {
    return { label: "Client tắt", variant: "neutral", title: "Client đang tắt khi gửi request trong lượt" };
  }
  if ((turn.client_4xx_count ?? 0) > 0) {
    return { label: "Client 4xx", variant: "warning", title: `${turn.client_4xx_count} request gửi sai từ Client (4xx)` };
  }
  if ((turn.disconnected_count ?? 0) > 0) {
    return { label: "Client ngắt (499)", variant: "neutral", title: `${turn.disconnected_count} request Client tự ngắt (499)` };
  }
  if (ecs.has("5xx")) {
    return { label: "Upstream 5xx", variant: "error", title: "Trong lượt có request lỗi Upstream 5xx" };
  }
  if (ecs.has("4xx")) {
    return { label: "Upstream 4xx", variant: "error", title: "Trong lượt có request lỗi Upstream 4xx" };
  }
  if (turn.turn_status === "error") {
    return { label: "Lỗi upstream", variant: "error", title: "Trong lượt có request bị lỗi" };
  }
  if ((turn.recovered_count ?? 0) > 0) {
    return {
      label: `Đã cứu (${turn.recovered_count})`,
      variant: "warning",
      title: `${turn.recovered_count} request đã failover thành công`,
    };
  }
  return null;
}
