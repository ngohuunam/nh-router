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
