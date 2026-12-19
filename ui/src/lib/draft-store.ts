import { ApiError, apiDelete, apiGet, apiPost } from "../api/client";

export interface ChainLegItem {
  type: "leg";
  leg_id: string;
  enabled?: boolean;
}

export interface ChainTimeWindow {
  start_hour: number;
  end_hour: number;
  tz_offset: number;
}

export interface ClientRoutePolicy {
  template_id: string;
  model_aliases: string[];
  time_windows: Array<ChainTimeWindow & { mode?: "allow" | "block" }>;
  priority: number;
  enabled: boolean;
}

export type ClientRoutePolicies = Record<string, Record<string, ClientRoutePolicy[]>>;

export interface ChainHookItem {
  type: "hook";
  hook_type: "override_ua" | "set_headers" | "time_lock" | "cache_hit_guard";
  label?: string;
  mode?: "allow" | "block";
  time_windows?: ChainTimeWindow[];
  id?: string;
  ua_mode?: "passthrough" | "fallback" | "override";
  user_agent?: string;
  headers?: Record<string, string>;
}

export interface ChainTemplateItem {
  type: "template";
  template_id: string;
}

export type ChainItem = ChainLegItem | ChainHookItem | ChainTemplateItem;

export interface DraftTemplate {
  id: string;
  name: string;
  sort_order: number;
  leg_ids: string[];
  items?: ChainItem[];
  new_leg_ids?: string[];
}

export type ChainTemplateLike = Pick<DraftTemplate, "id" | "leg_ids" | "items"> | {
  id: string;
  leg_ids?: string[];
  items?: ChainItem[];
};

export function getChainItems(
  tpl: { leg_ids?: string[]; items?: ChainItem[] } | null | undefined,
): ChainItem[] {
  if (!tpl) return [];
  if (Array.isArray(tpl.items)) return tpl.items;
  return (tpl.leg_ids ?? []).map((leg_id) => ({ type: "leg" as const, leg_id }));
}

export function extractLegIds(items: ChainItem[]): string[] {
  return items
    .filter((item): item is ChainLegItem => item.type === "leg" && Boolean(item.leg_id))
    .map((item) => item.leg_id);
}

export function setTemplateItems(tpl: DraftTemplate, items: ChainItem[]): void {
  tpl.items = items;
  tpl.leg_ids = extractLegIds(items);
}

export function wouldSubchainCreateCycle(
  templates: ChainTemplateLike[],
  parentTplId: string,
  candidateSubTplId: string,
): boolean {
  if (!parentTplId || !candidateSubTplId || candidateSubTplId === parentTplId) return true;
  const byId = Object.fromEntries(templates.map((t) => [t.id, t]));
  const dfs = (curId: string, visited: Set<string>): boolean => {
    if (curId === parentTplId) return true;
    if (visited.has(curId)) return false;
    const nextVisited = new Set(visited);
    nextVisited.add(curId);
    const tpl = byId[curId];
    if (!tpl) return false;
    for (const item of getChainItems(tpl)) {
      if (item.type === "template" && dfs(item.template_id, nextVisited)) return true;
    }
    return false;
  };
  return dfs(candidateSubTplId, new Set<string>());
}

export function expandTemplateLegIds(
  tplId: string,
  templates: ChainTemplateLike[],
  visited: Set<string> = new Set(),
  opts?: { onlyEnabled?: boolean },
): string[] {
  if (!tplId || visited.has(tplId)) return [];
  const tpl = templates.find((t) => t.id === tplId);
  if (!tpl) return [];
  const nextVisited = new Set(visited);
  nextVisited.add(tplId);
  const out: string[] = [];
  for (const item of getChainItems(tpl)) {
    if (item.type === "leg" && item.leg_id) {
      if (opts?.onlyEnabled && item.enabled === false) continue;
      out.push(item.leg_id);
    } else if (item.type === "template" && item.template_id) {
      out.push(...expandTemplateLegIds(item.template_id, templates, nextVisited, opts));
    }
  }
  return out;
}

export interface DraftStatePayload {
  templates: DraftTemplate[];
  leg_overrides: Record<string, { base_entity_revision: number; fields: Record<string, unknown> }>;
  client_assignments: Record<string, Record<string, string | null>>;
  client_route_policies?: ClientRoutePolicies;
  client_renames?: Record<string, string>;
  deleted_client_ids?: string[];
}

export interface ActiveDraftSession {
  draft_id: string;
  base_version: number;
  draft_revision: number;
  changes_count: number;
  summary_lines: string[];
  is_destructive: boolean;
  state: DraftStatePayload;
}

const SESSION_KEY = "nh_active_draft_session_v1";

function loadStored(): ActiveDraftSession | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as ActiveDraftSession;
  } catch {
    return null;
  }
}

function saveStored(session: ActiveDraftSession | null): void {
  try {
    if (!session) sessionStorage.removeItem(SESSION_KEY);
    else sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    // Ignore storage errors
  }
}

let cachedSession: ActiveDraftSession | null = loadStored();

export function getActiveDraft(): ActiveDraftSession | null {
  return cachedSession;
}

export function setActiveDraft(session: ActiveDraftSession | null): void {
  cachedSession = session;
  saveStored(session);
  window.dispatchEvent(new CustomEvent("nh-draft-updated", { detail: session }));
}

export function clearEmptyActiveDraft(): void {
  if (!cachedSession || cachedSession.changes_count > 0) return;
  const sid = cachedSession.draft_id;
  setActiveDraft(null);
  void apiDelete(`/api/routing/drafts/${encodeURIComponent(sid)}`).catch(() => {});
}

export async function ensureActiveDraft(baseVersion?: number): Promise<ActiveDraftSession> {
  if (cachedSession) {
    if (
      cachedSession.changes_count === 0 &&
      baseVersion !== undefined &&
      cachedSession.base_version !== baseVersion
    ) {
      clearEmptyActiveDraft();
    } else {
      return cachedSession;
    }
  }
  const ver =
    baseVersion ??
    (await apiGet<{ version: number }>("/api/routing/state")).version;
  const created = await apiPost<{
    draft_id: string;
    base_version: number;
    draft_revision: number;
    state: DraftStatePayload;
  }>("/api/routing/drafts", { base_version: ver });
  const next: ActiveDraftSession = {
    draft_id: created.draft_id,
    base_version: created.base_version,
    draft_revision: created.draft_revision,
    changes_count: 0,
    summary_lines: [],
    is_destructive: false,
    state: created.state,
  };
  setActiveDraft(next);
  return next;
}

function isStaleDraftError(err: unknown): boolean {
  if (err instanceof ApiError && err.status === 404) return true;
  const msg = err instanceof Error ? err.message : String(err);
  const low = msg.toLowerCase();
  return (
    msg.includes("404") ||
    low.includes("draft not found") ||
    msg.includes("không tìm thấy bản nháp") ||
    msg.includes("trạng thái")
  );
}

export async function refreshDraftDiff(draftId: string): Promise<ActiveDraftSession | null> {
  if (!cachedSession || cachedSession.draft_id !== draftId) return cachedSession;
  let diff: {
    draft_revision: number;
    changes_count: number;
    summary_lines: string[];
    is_destructive: boolean;
  };
  try {
    diff = await apiGet<{
      draft_revision: number;
      changes_count: number;
      summary_lines: string[];
      is_destructive: boolean;
    }>(`/api/routing/drafts/${encodeURIComponent(draftId)}/diff`);
  } catch (err) {
    if (isStaleDraftError(err)) {
      setActiveDraft(null);
      return null;
    }
    throw err;
  }
  const next: ActiveDraftSession = {
    ...cachedSession,
    draft_revision: diff.draft_revision,
    changes_count: diff.changes_count,
    summary_lines: diff.summary_lines || [],
    is_destructive: Boolean(diff.is_destructive),
  };
  setActiveDraft(next);
  return next;
}

export async function applyDraftOpWithState(
  tool: string,
  args: Record<string, unknown>,
  mutateState: (prev: DraftStatePayload, res: Record<string, unknown>) => DraftStatePayload,
  baseVersion?: number,
  allowRetry = true,
): Promise<{ session: ActiveDraftSession; result: Record<string, unknown> }> {
  const session = await ensureActiveDraft(baseVersion);
  try {
    const res = await apiPost<Record<string, unknown>>(
      `/api/routing/drafts/${encodeURIComponent(session.draft_id)}/ops`,
      { tool, args },
    );
    const updatedState = mutateState(structuredClone(session.state), res);
    setActiveDraft({
      ...session,
      draft_revision: Number(res.draft_revision ?? session.draft_revision + 1),
      state: updatedState,
    });
    const refreshed = (await refreshDraftDiff(session.draft_id)) ?? cachedSession!;
    return { session: refreshed, result: res };
  } catch (err) {
    if (isStaleDraftError(err)) {
      setActiveDraft(null);
      if (allowRetry && session.changes_count === 0) {
        return applyDraftOpWithState(tool, args, mutateState, baseVersion, false);
      }
    }
    throw err;
  }
}

export async function commitActiveDraft(summary?: string): Promise<Record<string, unknown> | null> {
  if (!cachedSession) return null;
  const sid = cachedSession.draft_id;
  const val = await apiPost<{ valid?: boolean; errors?: string[]; warnings?: string[] }>(
    `/api/routing/drafts/${encodeURIComponent(sid)}/validate`,
    {},
  );
  if (val && val.valid === false && Array.isArray(val.errors) && val.errors.length > 0) {
    throw new Error(val.errors.join("; "));
  }
  const res = await apiPost<Record<string, unknown>>(
    `/api/routing/drafts/${encodeURIComponent(sid)}/commit`,
    {
      base_version: cachedSession.base_version,
      draft_revision: cachedSession.draft_revision,
      summary,
    },
  );
  setActiveDraft(null);
  return { ...res, warnings: res.warnings ?? val?.warnings ?? [] };
}

export async function discardActiveDraft(): Promise<void> {
  if (!cachedSession) return;
  const sid = cachedSession.draft_id;
  try {
    await apiDelete(`/api/routing/drafts/${encodeURIComponent(sid)}`);
  } finally {
    setActiveDraft(null);
  }
}
