import { html, nothing, type TemplateResult } from "lit";
import { formatNumber, truncateMiddle } from "./format-vi";

export interface LimitUsageEntry {
  level: "provider" | "leg" | "credential";
  scope: "session" | "turn";
  target_id: string;
  target_label?: string;
  used: number;
  allow: number;
  max: number;
  exceeded?: boolean;
}

export type LimitTone = "neutral" | "warning" | "error";

const LEVEL_LABELS: Record<LimitUsageEntry["level"], string> = {
  provider: "Provider",
  leg: "Leg",
  credential: "Key",
};

export function shortSessionId(sessionId: string | null | undefined): string {
  const s = String(sessionId ?? "").trim();
  if (!s) return "";
  return truncateMiddle(s, 11, 4, 4);
}

export function getLimitTone(e: LimitUsageEntry): LimitTone {
  const allow = Math.max(1, Number(e.allow || e.max || 1));
  const used = Math.max(0, Number(e.used || 0));
  if (e.exceeded || used >= allow) return "error";
  if (used / allow >= 0.7) return "warning";
  return "neutral";
}

export function getLimitPct(e: LimitUsageEntry): number {
  const allow = Math.max(1, Number(e.allow || e.max || 1));
  const used = Math.max(0, Number(e.used || 0));
  return Math.min(100, Math.max(0, Math.round((used / allow) * 100)));
}

export function formatLimitEntryShort(e: LimitUsageEntry): string {
  const prefix = e.scope === "session" ? "sess" : "turn";
  const allow = Math.max(1, Number(e.allow || e.max || 1));
  const max = Math.max(allow, Number(e.max || allow));
  const used = Math.max(0, Number(e.used || 0));
  if (max > allow) return `${prefix} ${formatNumber(used)}/${formatNumber(allow)} (${formatNumber(max)})`;
  return `${prefix} ${formatNumber(used)}/${formatNumber(allow)}`;
}

export function formatLimitTooltip(entries: LimitUsageEntry[]): string {
  return entries
    .map((e) => {
      const scopeLabel = e.scope === "session" ? "Theo phiên" : "Theo lượt";
      const levelLabel = LEVEL_LABELS[e.level] ?? e.level;
      const target = (e.target_label || e.target_id || "").trim();
      const allow = Math.max(1, Number(e.allow || e.max || 1));
      const max = Math.max(allow, Number(e.max || allow));
      const used = Math.max(0, Number(e.used || 0));
      const rem = Math.max(0, allow - used);
      const status = e.exceeded || used >= allow ? "đã chạm giới hạn" : `còn ${formatNumber(rem)}`;
      const cap = max > allow
        ? `${formatNumber(used)}/${formatNumber(allow)} (tối đa ${formatNumber(max)})`
        : `${formatNumber(used)}/${formatNumber(allow)} (ngưỡng ${formatNumber(allow)}/${formatNumber(max)})`;
      return `${scopeLabel} · ${levelLabel}${target ? ` ${target}` : ""}: ${cap} · ${status}`;
    })
    .join("\n");
}

export function renderLimitPill(
  entries: LimitUsageEntry[] | null | undefined,
  opts?: { micro?: boolean },
): TemplateResult | typeof nothing {
  if (!entries || entries.length === 0) return nothing;
  const primary = entries[0]!;
  const extra = entries.length - 1;
  const tone = getLimitTone(primary);
  const pct = getLimitPct(primary);
  const label = formatLimitEntryShort(primary);
  const title = formatLimitTooltip(entries);
  const cls = `nh-lim-pill nh-lim-pill--${tone}${opts?.micro ? " nh-lim-pill--micro" : ""}`;

  return html`<span class=${cls} style=${`--nh-lim-pct:${pct}%`} title=${title} aria-label=${title}>
    <span class="nh-lim-pill__text">${label}</span>
    ${extra > 0 ? html`<span class="nh-lim-pill__more">+${extra}</span>` : nothing}
  </span>`;
}

export function renderLimitBreakdownCard(
  entries: LimitUsageEntry[] | null | undefined,
): TemplateResult | typeof nothing {
  if (!entries || entries.length === 0) return nothing;
  return html`<div class="nh-lim-card" aria-label="Chi tiết giới hạn lượt theo phiên/prompt">
    <div class="nh-lim-card__head">
      <strong>Giới hạn lượt đang áp dụng (${entries.length})</strong>
      <span class="nh-kpi-sub">Đếm request 2xx theo 3 cấp Provider / Leg / Key</span>
    </div>
    <div class="nh-lim-card__list">
      ${entries.map((e) => {
        const tone = getLimitTone(e);
        const pct = getLimitPct(e);
        const allow = Math.max(1, Number(e.allow || e.max || 1));
        const max = Math.max(allow, Number(e.max || allow));
        const used = Math.max(0, Number(e.used || 0));
        const rem = Math.max(0, allow - used);
        const levelLabel = LEVEL_LABELS[e.level] ?? e.level;
        const scopeLabel = e.scope === "session" ? "Session" : "Turn";
        const target = e.target_label || e.target_id;
        return html`<div class=${`nh-lim-card__row nh-lim-card__row--${tone}`}>
          <span class="nh-lim-card__who">
            <nh-badge size="xs" variant=${tone === "error" ? "error" : tone === "warning" ? "warning" : "neutral"} label=${levelLabel}></nh-badge>
            <nh-badge size="xs" variant="info" label=${scopeLabel}></nh-badge>
            <span class="nh-lim-card__target" title=${e.target_id}>${target}</span>
          </span>
          <span class="nh-lim-card__meter">
            <span class="nh-lim-card__bar" aria-hidden="true"><span class="nh-lim-card__fill" style=${`width:${pct}%`}></span></span>
            <strong class="nh-lim-card__nums">${formatNumber(used)}/${formatNumber(allow)}${max > allow ? ` (${formatNumber(max)})` : ""}</strong>
            <span class="nh-kpi-sub">${e.exceeded || used >= allow ? "Đã chạm giới hạn" : `còn ${formatNumber(rem)}`}</span>
          </span>
        </div>`;
      })}
    </div>
  </div>`;
}
