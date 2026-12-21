import { apiDelete, apiGet, apiPatch, apiPost } from "../api/client";

export const ALL_USERS_ID = "all";
export const EMPTY_SCOPE_CLIENT_ID = "__nh_empty_scope__";
export const ACTIVE_USER_STORAGE_KEY = "nh_active_user_id_v1";
export const UI_STATE_PREFIX = "nh_ui_state_v1::";

export interface UiUser {
  id: string;
  name: string;
}

export interface UiWorkspaceConfig {
  version: number;
  users: UiUser[];
  client_owners: Record<string, string>;
}

export interface LocalUserUiState {
  tab?: "dashboard" | "studio" | "providers" | "clients" | "logs";
  dashboard?: {
    windowSec?: string;
    chartMode?: "requests" | "tokens";
  };
  providers?: {
    billingFilter?: string;
    expandedProviders?: Record<string, boolean>;
    expandedLegs?: Record<string, boolean>;
  };
  logs?: Record<string, unknown>;
  studio?: {
    legId?: string;
    tplId?: string;
    chainNode?: { tplId: string; index: number } | null;
      favoriteTplIds?: string[];
      openTplId?: string;
      recentModelsByProvider?: Record<string, string[]>;
  };
}

let _workspace: UiWorkspaceConfig = { version: 1, users: [], client_owners: {} };
let _workspaceLoaded = false;

function _emitWorkspaceUpdated(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent<UiWorkspaceConfig>("nh-workspace-updated", { detail: getWorkspaceConfig() }));
  }
}

function _normalizeWorkspace(raw: unknown): UiWorkspaceConfig {
  if (!raw || typeof raw !== "object") {
    return { version: 1, users: [], client_owners: {} };
  }
  const obj = raw as { version?: unknown; users?: unknown; client_owners?: unknown };
  const users: UiUser[] = [];
  const seen = new Set<string>();
  if (Array.isArray(obj.users)) {
    for (const item of obj.users) {
      if (!item || typeof item !== "object") continue;
      const u = item as { id?: unknown; name?: unknown };
      const id = String(u.id ?? "").trim().toLowerCase();
      const name = String(u.name ?? "").trim();
      if (!id || id === ALL_USERS_ID || !name || seen.has(id)) continue;
      seen.add(id);
      users.push({ id, name });
    }
  }
  const clientOwners: Record<string, string> = {};
  if (obj.client_owners && typeof obj.client_owners === "object") {
    for (const [k, v] of Object.entries(obj.client_owners as Record<string, unknown>)) {
      const cid = String(k ?? "").trim();
      const uid = String(v ?? "").trim().toLowerCase();
      if (cid && uid && seen.has(uid)) {
        clientOwners[cid] = uid;
      }
    }
  }
  return {
    version: typeof obj.version === "number" ? obj.version : 1,
    users,
    client_owners: clientOwners,
  };
}

export function getWorkspaceConfig(): UiWorkspaceConfig {
  return {
    version: _workspace.version,
    users: _workspace.users.map((u) => ({ ...u })),
    client_owners: { ..._workspace.client_owners },
  };
}

export function isWorkspaceLoaded(): boolean {
  return _workspaceLoaded;
}

export function resetWorkspaceConfigForTests(): void {
  _workspace = { version: 1, users: [], client_owners: {} };
  _workspaceLoaded = false;
}

export function setWorkspaceConfigLocal(cfg: UiWorkspaceConfig): void {
  _workspace = _normalizeWorkspace(cfg);
  _workspaceLoaded = true;
  const cur = getActiveUserId();
  if (cur !== ALL_USERS_ID && !_workspace.users.some((u) => u.id === cur)) {
    setActiveUserId(ALL_USERS_ID);
  }
  _emitWorkspaceUpdated();
}

export async function loadWorkspaceConfig(): Promise<UiWorkspaceConfig> {
  try {
    const raw = await apiGet<unknown>("/api/ui/users");
    if (raw && typeof raw === "object" && Array.isArray((raw as { users?: unknown }).users)) {
      setWorkspaceConfigLocal(_normalizeWorkspace(raw));
    }
  } catch {
    // Offline or mocked fetch without /api/ui/users — keep existing workspace config
  }
  return getWorkspaceConfig();
}

export async function createUiUser(name: string, id?: string): Promise<{ user: UiUser; config: UiWorkspaceConfig }> {
  const payload: Record<string, string> = { name };
  if (id && id.trim()) payload.id = id.trim();
  const res = await apiPost<UiWorkspaceConfig & { user: UiUser }>("/api/ui/users", payload);
  setWorkspaceConfigLocal(res);
  return { user: res.user, config: getWorkspaceConfig() };
}

export async function renameUiUser(userId: string, name: string): Promise<{ user: UiUser; config: UiWorkspaceConfig }> {
  const res = await apiPatch<UiWorkspaceConfig & { user: UiUser }>(`/api/ui/users/${encodeURIComponent(userId)}`, { name });
  setWorkspaceConfigLocal(res);
  return { user: res.user, config: getWorkspaceConfig() };
}

export async function deleteUiUser(userId: string): Promise<UiWorkspaceConfig> {
  const res = await apiDelete<UiWorkspaceConfig>(`/api/ui/users/${encodeURIComponent(userId)}`);
  clearUserUiState(userId);
  if (getActiveUserId() === userId) {
    setActiveUserId(ALL_USERS_ID);
  }
  setWorkspaceConfigLocal(res);
  return getWorkspaceConfig();
}

export async function setClientOwner(clientId: string, userId: string | null): Promise<UiWorkspaceConfig> {
  const res = await apiPatch<UiWorkspaceConfig>(`/api/ui/client-owners/${encodeURIComponent(clientId)}`, {
    user_id: userId && userId !== ALL_USERS_ID ? userId : "",
  });
  setWorkspaceConfigLocal(res);
  return getWorkspaceConfig();
}

export function getClientOwner(clientId: string): string {
  return _workspace.client_owners[clientId] ?? "";
}

export function getUserClientIds(userId: string = getActiveUserId()): string[] | null {
  const uid = (userId || "").trim().toLowerCase() || ALL_USERS_ID;
  if (uid === ALL_USERS_ID) return null;
  return Object.entries(_workspace.client_owners)
    .filter(([, owner]) => owner === uid)
    .map(([cid]) => cid);
}

export function resolveScopedClientIdParam(explicitClientId = "", userId: string = getActiveUserId()): {
  activeUserId: string;
  scopedIds: string[] | null;
  effectiveClientId: string;
  emptyScope: boolean;
} {
  const activeUserId = (userId || "").trim().toLowerCase() || ALL_USERS_ID;
  const scopedIds = getUserClientIds(activeUserId);
  const cleanExplicit = (explicitClientId || "").trim();
  if (scopedIds === null) {
    return { activeUserId, scopedIds: null, effectiveClientId: cleanExplicit, emptyScope: false };
  }
  if (scopedIds.length === 0) {
    return { activeUserId, scopedIds, effectiveClientId: EMPTY_SCOPE_CLIENT_ID, emptyScope: true };
  }
  if (!cleanExplicit) {
    return { activeUserId, scopedIds, effectiveClientId: scopedIds.join(","), emptyScope: false };
  }
  const explicitList = cleanExplicit.split(",").map((s) => s.trim()).filter(Boolean);
  const matched = explicitList.filter((id) => scopedIds.includes(id));
  if (matched.length === 0) {
    return { activeUserId, scopedIds, effectiveClientId: EMPTY_SCOPE_CLIENT_ID, emptyScope: true };
  }
  return { activeUserId, scopedIds, effectiveClientId: matched.join(","), emptyScope: false };
}

export function getActiveUserId(): string {
  if (typeof localStorage === "undefined") return ALL_USERS_ID;
  try {
    const raw = (localStorage.getItem(ACTIVE_USER_STORAGE_KEY) || "").trim().toLowerCase();
    return raw || ALL_USERS_ID;
  } catch {
    return ALL_USERS_ID;
  }
}

export function setActiveUserId(userId: string): void {
  const next = (userId || "").trim().toLowerCase() || ALL_USERS_ID;
  const prev = getActiveUserId();
  if (typeof localStorage !== "undefined") {
    try {
      if (next === ALL_USERS_ID) localStorage.removeItem(ACTIVE_USER_STORAGE_KEY);
      else localStorage.setItem(ACTIVE_USER_STORAGE_KEY, next);
    } catch {
      // ignore storage errors
    }
  }
  if (next !== prev && typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("nh-user-changed", { detail: { userId: next, prevUserId: prev } }));
  }
}

// Storage events fire only in other documents; reuse the same user-change path
// without writing back to storage (which could race with a newer selection).
if (typeof window !== "undefined") {
  window.addEventListener("storage", (event: StorageEvent) => {
    if (event.storageArea !== localStorage || (event.key !== ACTIVE_USER_STORAGE_KEY && event.key !== null)) return;
    const prevUserId = (event.oldValue || "").trim().toLowerCase() || ALL_USERS_ID;
    const userId = getActiveUserId();
    if (event.key === null || userId !== prevUserId) {
      window.dispatchEvent(new CustomEvent("nh-user-changed", { detail: { userId, prevUserId } }));
    }
  });
}

export function getUserStorageKey(baseKey: string, userId: string = getActiveUserId()): string {
  const uid = (userId || "").trim().toLowerCase() || ALL_USERS_ID;
  return uid === ALL_USERS_ID ? baseKey : `nh_u_${uid}::${baseKey}`;
}

export function readUserUiState(userId: string = getActiveUserId()): LocalUserUiState {
  if (typeof localStorage === "undefined") return {};
  const uid = (userId || "").trim().toLowerCase() || ALL_USERS_ID;
  try {
    const raw = localStorage.getItem(`${UI_STATE_PREFIX}${uid}`);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as LocalUserUiState;
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export function patchUserUiState(patch: Partial<LocalUserUiState>, userId: string = getActiveUserId()): LocalUserUiState {
  const uid = (userId || "").trim().toLowerCase() || ALL_USERS_ID;
  const cur = readUserUiState(uid);
  const next: LocalUserUiState = {
    ...cur,
    ...patch,
    dashboard: patch.dashboard ? { ...(cur.dashboard ?? {}), ...patch.dashboard } : cur.dashboard,
    providers: patch.providers ? { ...(cur.providers ?? {}), ...patch.providers } : cur.providers,
    logs: patch.logs !== undefined ? patch.logs : cur.logs,
  };
  if (typeof localStorage !== "undefined") {
    try {
      localStorage.setItem(`${UI_STATE_PREFIX}${uid}`, JSON.stringify(next));
    } catch {
      // ignore storage quota errors
    }
  }
  return next;
}

export function clearUserUiState(userId: string): void {
  const uid = (userId || "").trim().toLowerCase();
  if (!uid || uid === ALL_USERS_ID || typeof localStorage === "undefined") return;
  try {
    localStorage.removeItem(`${UI_STATE_PREFIX}${uid}`);
    const prefix = `nh_u_${uid}::`;
    const toDelete: string[] = [];
    for (let i = 0; i < localStorage.length; i += 1) {
      const k = localStorage.key(i);
      if (k && k.startsWith(prefix)) toDelete.push(k);
    }
    for (const k of toDelete) localStorage.removeItem(k);
  } catch {
    // ignore storage errors
  }
}
