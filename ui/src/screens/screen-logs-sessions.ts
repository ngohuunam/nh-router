import { html, nothing } from "lit";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/empty-state";
import "../components/common/select";
import "../components/logs/turn-row";
import type { NhTurnChildRequest } from "../components/logs/turn-row";
import {
  chainLabelForType,
  chainVariantForType,
  formatBridgeBadge,
  formatCompactShortDateTime,
  formatDateTime,
  formatDurationCompact,
  formatNumber,
  formatPct,
  formatTokenBreakdown,
  formatTokens,
  formatTurnErrorStageBadge,
  formatVnd,
  truncateMiddle,
} from "../lib/format-vi";
import { icons } from "../lib/icons";
import { renderLimitPill, shortSessionId } from "../lib/limit-usage";
import type { LogSessionItem, LogTurnItem } from "./screen-logs-state";

export const SESSION_SORT_OPTIONS = [
  { value: "timestamp:desc", label: "Mới nhất" },
  { value: "timestamp:asc", label: "Cũ nhất" },
  { value: "cost_vnd:desc", label: "Chi phí cao nhất" },
  { value: "turn_count:desc", label: "Nhiều lượt nhất" },
  { value: "request_count:desc", label: "Nhiều request nhất" },
  { value: "latency_ms:desc", label: "Độ trễ lớn nhất" },
  { value: "cache_pct:desc", label: "Cache % cao nhất" },
  { value: "total_tokens:desc", label: "Nhiều token nhất" },
];

export interface SessionTurnsBucket {
  items: LogTurnItem[];
  total: number;
  loading: boolean;
}

export interface TurnChildrenBucket {
  items: NhTurnChildRequest[];
  total: number;
  loading: boolean;
}

export function renderSessionsView(opts: {
  sessions: LogSessionItem[];
  sortBy: string;
  sortDir: "asc" | "desc";
  expandedSessions: Record<string, boolean>;
  sessionTurns: Record<string, SessionTurnsBucket>;
  expandedTurns: Record<string, boolean>;
  turnChildren: Record<string, TurnChildrenBucket>;
  copiedSessionId: string;
  onSortChange: (sortBy: string, sortDir: "asc" | "desc") => void;
  onToggleSession: (sessionId: string, expanded: boolean) => void;
  onLoadMoreSessionTurns: (sessionId: string, offset: number) => void;
  onCopySessionId: (sessionId: string) => void;
  onFilterSessionRequests: (sessionId: string) => void;
  onToggleTurn: (sessionId: string, turnId: string, expanded: boolean) => void;
  onLoadMoreTurnRequests: (sessionId: string, turnId: string, offset: number) => void;
  onSelectRequest: (requestId: string) => void;
  onCopyTurnId: (turnId: string) => void;
  onTagClick: (tag: string) => void;
  onHopClick: (legId: string) => void;
}) {
  const {
    sessions, sortBy, sortDir, expandedSessions, sessionTurns,
    expandedTurns, turnChildren, copiedSessionId,
    onSortChange, onToggleSession, onLoadMoreSessionTurns, onCopySessionId, onFilterSessionRequests,
    onToggleTurn, onLoadMoreTurnRequests, onSelectRequest, onCopyTurnId, onTagClick, onHopClick,
  } = opts;

  return html`<div class="nh-stack">
    <div class="nh-logs-turns-bar">
      <span class="nh-kpi-sub">Sắp xếp session</span>
      <nh-select
        size="sm"
        aria-label="Sắp xếp session"
        .options=${SESSION_SORT_OPTIONS}
        .value=${`${sortBy}:${sortDir}`}
        @nh-change=${(e: CustomEvent<{ value: string }>) => {
          const [sb, sd] = e.detail.value.split(":");
          onSortChange(sb || "timestamp", sd === "asc" ? "asc" : "desc");
        }}
      ></nh-select>
    </div>

    ${sessions.length === 0
      ? html`<nh-empty-state heading="Chưa có Session nào" description="Mỗi phiên làm việc (session_id) sẽ được gom thành một hàng để theo dõi lượt và giới hạn phiên."></nh-empty-state>`
      : html`<div class="nh-logs-dense-card">
          <div class="nh-logs-list-scroll">
            <div class="nh-logs-dense-list">
              ${sessions.map((s) => {
                const sid = s.session_id;
                const expanded = Boolean(expandedSessions[sid]);
                const bucket = sessionTurns[sid];
                const turnsList = bucket?.items ?? [];
                const totalTurns = Math.max(bucket?.total ?? 0, s.turn_count ?? 0, turnsList.length);
                const remaining = Math.max(0, totalTurns - turnsList.length);
                const isInitialLoading = (!bucket || bucket.loading) && turnsList.length === 0;
                const expectedSkeletonRows = Math.min(10, Math.max(1, totalTurns));
                const showLoadingMore = isInitialLoading && totalTurns > 10;
                const showRealMore = !isInitialLoading && turnsList.length > 0 && remaining > 0;
                const stVariant = s.session_status === "error" ? "error" : (s.recovered_count ?? 0) > 0 ? "warning" : "success";
                const stLabel = s.session_status === "error" ? "Lỗi" : (s.recovered_count ?? 0) > 0 ? "Đã cứu" : "Thành công";
                const errStage = formatTurnErrorStageBadge({ ...s, turn_status: s.session_status });
                const pb = formatBridgeBadge(s.src_proto, s.protocol);
                const hasBd = (s.input_tokens ?? 0) > 0 || (s.output_tokens ?? 0) > 0 || (s.cached_tokens ?? 0) > 0;
                const tb = hasBd ? formatTokenBreakdown(s.input_tokens, s.output_tokens, s.cached_tokens, s.cache_pct) : null;
                const totalTok = s.total_tokens ?? ((s.input_tokens ?? 0) + (s.output_tokens ?? 0));
                const copied = copiedSessionId === sid;
                const regionId = `nh-session-turns-${sid.replace(/[^a-zA-Z0-9_-]/g, "_")}`;
                const ts = s.last_at || s.started_at;
                const latMs = Math.round(s.latency_ms ?? 0);

                return html`<div class="nh-turn-row nh-session-row" data-session-id=${sid}>
                  <div class="nh-turn-row__summary">
                    <div class="nh-turn-row__main">
                      <span class="nh-turn-row__id-group">
                        <button
                          type="button"
                          class="nh-turn-row__toggle"
                          aria-expanded=${String(expanded)}
                          aria-controls=${regionId}
                          title=${`Session: ${sid}`}
                          @click=${() => onToggleSession(sid, !expanded)}
                        >
                          <span aria-hidden="true">${expanded ? icons.chevronDown(13) : icons.chevronRight(13)}</span>
                          <span class="nh-turn-row__label">${shortSessionId(sid)}</span>
                        </button>
                        <button
                          type="button"
                          class=${`nh-turn-row__copy-btn${copied ? " nh-turn-row__copy-btn--copied" : ""}`}
                          title=${copied ? `Đã copy ${sid}` : `Copy Session ID: ${sid}`}
                          aria-label=${`Copy Session ID ${sid}`}
                          @click=${(e: Event) => { e.stopPropagation(); onCopySessionId(sid); }}
                        ><span aria-hidden="true">${copied ? icons.check(12) : icons.copy(12)}</span></button>
                        <button
                          type="button"
                          class="nh-turn-row__copy-btn nh-session-filter-btn"
                          title=${`Lọc request của session ${sid}`}
                          aria-label=${`Lọc request của session ${sid}`}
                          @click=${(e: Event) => { e.stopPropagation(); onFilterSessionRequests(sid); }}
                        ><span aria-hidden="true">${icons.filter(12)}</span></button>
                      </span>
                      <span class="nh-ts-inline nh-dense-ts" title=${formatDateTime(ts)}>${formatCompactShortDateTime(ts)}</span>
                      ${s.client_label || s.client_id
                        ? html`<nh-badge size="xs" variant="info" label=${truncateMiddle(s.client_label || s.client_id, 12, 6, 4)}></nh-badge>`
                        : nothing}
                      ${(s.request_types ?? []).map((rt) => html`<nh-badge size="xs" variant=${chainVariantForType(rt)} label=${chainLabelForType(rt)}></nh-badge>`)}
                      ${pb ? html`<span title=${pb.title}><nh-badge size="xs" variant=${pb.bridged ? "info" : "neutral"} label=${pb.label}></nh-badge></span>` : nothing}
                      <nh-badge size="xs" variant=${stVariant} label=${stLabel}></nh-badge>
                      ${errStage && errStage.label !== stLabel
                        ? html`<span title=${errStage.title}><nh-badge size="xs" variant=${errStage.variant} label=${errStage.label}></nh-badge></span>`
                        : nothing}
                      ${(s.drift_count ?? 0) > 0 ? html`<nh-badge size="xs" variant="warning" label=${`⚠ Wire (${s.drift_count})`}></nh-badge>` : nothing}
                    </div>
                    <div class="nh-turn-row__metrics">
                      <span title=${`${formatNumber(s.turn_count)} lượt · ${formatNumber(s.request_count)} request`}>${formatNumber(s.turn_count)}L·${formatNumber(s.request_count)}r</span>
                      ${renderLimitPill(s.limit_usage)}
                      ${tb
                        ? html`<span class="nh-tok-cell" title=${tb.title}><span class="nh-tok-in">In ${tb.inputText}</span> <span class="nh-tok-sep">|</span> <span class="nh-tok-out">Out ${tb.outputText}</span> <span class="nh-tok-sep">|</span> <span class=${`nh-tok-cache${tb.hasCache ? " nh-tok-cache--hit" : ""}`}>${tb.hasCache ? "⚡" : ""}${tb.pctText}</span></span>`
                        : html`<span>${formatTokens(totalTok)} tok</span><span>Cache ${formatPct(s.cache_pct ?? 0, 0)}</span>`}
                      <span title=${`${formatNumber(latMs)} ms`}>${formatDurationCompact(latMs)}</span>
                      <strong class="nh-turn-row__cost">${formatVnd(s.cost_vnd ?? 0)}</strong>
                    </div>
                  </div>

                  ${expanded
                    ? html`<div id=${regionId} class="nh-turn-row__children">
                        ${isInitialLoading
                          ? html`<span class="sr-only" role="status">Đang tải dữ liệu</span>${Array.from(
                              { length: expectedSkeletonRows },
                              () => html`<div class="nh-skeleton nh-turn-row__child-skeleton nh-turn-row__child-skeleton--turn" aria-hidden="true"></div>`,
                            )}`
                          : turnsList.length === 0
                            ? html`<p class="nh-kpi-sub" style="margin:0.25rem 0;">Chưa có lượt prompt nào khớp bộ lọc trong session này.</p>`
                            : turnsList.map((t) => {
                                const tKey = `${t.session_id}::${t.turn_id}`;
                                const ch = turnChildren[tKey];
                                const turnErr = formatTurnErrorStageBadge(t);
                                return html`<nh-turn-row
                                  session-id=${t.session_id}
                                  turn-id=${t.turn_id}
                                  turn-label=${truncateMiddle(t.turn_id, 14, 6, 5)}
                                  time-text=${formatCompactShortDateTime(t.started_at)}
                                  time-title=${formatDateTime(t.started_at)}
                                  client-name=${truncateMiddle(t.client_label || t.client_id, 12, 6, 4)}
                                  ?hide-session=${true}
                                  .requestTypes=${t.request_types ?? []}
                                  .limitUsage=${t.limit_usage ?? []}
                                  src-proto=${t.src_proto ?? ""}
                                  protocol=${t.protocol ?? ""}
                                  request-count=${t.request_count}
                                  input-tokens=${t.input_tokens ?? 0}
                                  output-tokens=${t.output_tokens ?? 0}
                                  cached-tokens=${t.cached_tokens ?? 0}
                                  cost-vnd=${t.cost_vnd ?? 0}
                                  total-tokens=${t.total_tokens ?? (t.input_tokens + t.output_tokens)}
                                  latency-ms=${Math.round(t.latency_ms ?? 0)}
                                  cache-pct=${t.cache_pct ?? 0}
                                  drift-count=${t.drift_count ?? 0}
                                  error-stage-label=${turnErr?.label ?? ""}
                                  error-stage-variant=${turnErr?.variant ?? "error"}
                                  error-stage-title=${turnErr?.title ?? ""}
                                  status=${t.turn_status === "error" ? "error" : t.recovered_count > 0 ? "recovered" : "ok"}
                                  .tags=${(t.tags ?? []).map((x) => x.tag)}
                                  .requests=${ch?.items ?? []}
                                  total-child-count=${ch?.total ?? t.request_count}
                                  ?expanded=${Boolean(expandedTurns[tKey])}
                                  ?loading=${Boolean(ch?.loading || (expandedTurns[tKey] && !ch))}
                                  @nh-turn-toggle=${(e: CustomEvent<{ expanded: boolean }>) => onToggleTurn(t.session_id, t.turn_id, e.detail.expanded)}
                                  @nh-turn-load-more=${(e: CustomEvent<{ offset: number }>) => onLoadMoreTurnRequests(t.session_id, t.turn_id, e.detail.offset)}
                                  @nh-turn-request-select=${(e: CustomEvent<{ requestId: string }>) => onSelectRequest(e.detail.requestId)}
                                  @nh-turn-id-copy=${(e: CustomEvent<{ turnId: string }>) => onCopyTurnId(e.detail.turnId)}
                                  @nh-tag-click=${(e: CustomEvent<{ tag: string }>) => onTagClick(e.detail.tag)}
                                  @nh-hop-click=${(e: CustomEvent<{ legId: string }>) => onHopClick(e.detail.legId)}
                                ></nh-turn-row>`;
                              })}
                        ${showLoadingMore
                          ? html`<div class="nh-turn-row__more"><div class="nh-skeleton nh-turn-row__more-skeleton" aria-hidden="true"></div></div>`
                          : showRealMore
                            ? html`<div class="nh-turn-row__more">
                                <nh-button
                                  size="sm"
                                  variant="secondary"
                                  label=${`Hiện thêm 10 lượt (còn ${remaining})`}
                                  ?loading=${Boolean(bucket?.loading)}
                                  @nh-click=${() => onLoadMoreSessionTurns(sid, turnsList.length)}
                                ></nh-button>
                              </div>`
                            : nothing}
                      </div>`
                    : nothing}
                </div>`;
              })}
            </div>
          </div>
        </div>`}
  </div>`;
}
