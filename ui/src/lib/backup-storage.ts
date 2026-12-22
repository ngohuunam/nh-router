import { ACTIVE_USER_STORAGE_KEY, UI_STATE_PREFIX, ALL_USERS_ID } from "./ui-state";
import { validateErrorScriptMap, type ErrorPresetKey, type NhErrorScriptMap } from "@nh/router-ui/error-script-dialog";
import type { LogsFilterPreset } from "@nh/router-ui/contracts/filter-presets";

export const BROWSER_BACKUP_SCHEMA = 1;
const MAX_KEY_BYTES = 256 * 1024;
const MAX_TOTAL_BYTES = 2 * 1024 * 1024;
const USER_ID = /^[a-z0-9][a-z0-9_-]{0,63}$/;
const COLLAPSE_ID = /^[a-zA-Z0-9_-]{1,80}$/;
const PRESETS_KEY = "nh_logs_saved_presets_v1";
const SCRIPT_KEY = "nh_error_script_library_v1";
const THEME_KEY = "color-scheme";
type CoverageStatus = "captured" | "absent" | "invalid";
export interface BrowserStorageEntry { key: string; status: CoverageStatus; value?: string }
export interface BrowserStoragePayload {
  schema_version: 1;
  origin_id: string;
  checksum: string;
  entries: BrowserStorageEntry[];
  coverage: { status: "complete" | "partial"; captured: number; absent: number; invalid: number };
}
export interface BrowserRestoreReceipt { restored: number; browser_failed: boolean; rollback_complete: boolean }
export class BrowserStorageError extends Error {
  constructor(readonly code: "browser_invalid" | "browser_quota" | "browser_failed", message: string) { super(message); }
}
function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}
function validUserId(value: unknown): value is string { return typeof value === "string" && (value === ALL_USERS_ID || USER_ID.test(value)); }
function validString(value: unknown, max = 160): value is string { return typeof value === "string" && value.length <= max; }
function validBoolMap(value: unknown): boolean {
  return isRecord(value) && Object.keys(value).length <= 500 && Object.entries(value).every(([k, v]) => COLLAPSE_ID.test(k) && typeof v === "boolean");
}
function validUiState(value: unknown): boolean {
  if (!isRecord(value) || Object.keys(value).some(k => !["tab", "dashboard", "providers", "logs", "studio"].includes(k))) return false;
  const studio = value.studio;
  if (value.tab !== undefined && !["dashboard", "studio", "providers", "clients", "logs"].includes(String(value.tab))) return false;
  if (value.dashboard !== undefined && (!isRecord(value.dashboard) || Object.keys(value.dashboard).some(k => !["windowSec", "chartMode"].includes(k))
    || (value.dashboard.windowSec !== undefined && !["3600", "21600", "86400", "604800"].includes(String(value.dashboard.windowSec)))
    || (value.dashboard.chartMode !== undefined && !["requests", "tokens"].includes(String(value.dashboard.chartMode))))) return false;
  if (value.providers !== undefined && (!isRecord(value.providers) || Object.keys(value.providers).some(k => !["billingFilter", "expandedProviders", "expandedLegs"].includes(k))
    || (value.providers.billingFilter !== undefined && !["all", "subscription", "topup", "free"].includes(String(value.providers.billingFilter)))
    || (value.providers.expandedProviders !== undefined && !validBoolMap(value.providers.expandedProviders))
    || (value.providers.expandedLegs !== undefined && !validBoolMap(value.providers.expandedLegs)))) return false;
  if (value.logs !== undefined && (!isRecord(value.logs) || Object.keys(value.logs).length > 64
    || Object.entries(value.logs).some(([k, v]) => !COLLAPSE_ID.test(k) || !(typeof v === "string" || typeof v === "boolean" || typeof v === "number" || v === null)))) return false;
  if (studio !== undefined && (!isRecord(studio) || Object.keys(studio).some(k => !["legId", "tplId", "chainNode", "favoriteTplIds", "openTplId", "recentModelsByProvider"].includes(k))
    || ["legId", "tplId", "openTplId"].some(k => studio[k] !== undefined && !validString(studio[k], 160))
    || (studio.favoriteTplIds !== undefined && (!Array.isArray(studio.favoriteTplIds) || studio.favoriteTplIds.length > 500 || !studio.favoriteTplIds.every(x => validString(x, 160))) )
    || (studio.chainNode !== undefined && studio.chainNode !== null && (!isRecord(studio.chainNode) || !validString(studio.chainNode.tplId, 160) || !Number.isSafeInteger(studio.chainNode.index) || Number(studio.chainNode.index) < 0))
    || (studio.recentModelsByProvider !== undefined && (!isRecord(studio.recentModelsByProvider) || Object.entries(studio.recentModelsByProvider).some(([k, v]) => !validString(k, 160) || !Array.isArray(v) || v.length > 100 || !v.every(x => validString(x, 160))))))) return false;
  return true;
}
function validScriptLibrary(value: unknown): boolean {
  if (!isRecord(value) || Object.keys(value).some(k => !["entries", "defaultScript"].includes(k)) || !Array.isArray(value.entries) || value.entries.length > 100) return false;
  const names = new Set<string>();
  const validScript = (script: unknown): boolean => isRecord(script) && ["standard", "persistent", "fail_fast", "custom"].includes(String(script.preset))
    && isRecord(script.script) && validateErrorScriptMap(script.script as NhErrorScriptMap, true).errors.length === 0;
  for (const item of value.entries) {
    if (!isRecord(item) || Object.keys(item).some(k => !["name", "preset", "script"].includes(k)) || !validString(item.name, 80) || !item.name.trim() || !validScript(item)) return false;
    const folded = item.name.trim().toLocaleLowerCase();
    if (names.has(folded)) return false;
    names.add(folded);
  }
  return value.defaultScript === undefined || validScript(value.defaultScript);
}
function validFilterPreset(value: unknown): value is LogsFilterPreset {
  if (!isRecord(value) || Object.keys(value).some(k => !["id", "name", "description", "builtin", "patch"].includes(k))) return false;
  if (!validString(value.id, 80) || !value.id || !validString(value.name, 80) || !value.name || !isRecord(value.patch)) return false;
  if (value.description !== undefined && !validString(value.description, 500)) return false;
  if (value.builtin !== undefined && typeof value.builtin !== "boolean") return false;
  return Object.keys(value.patch).length <= 64 && Object.entries(value.patch).every(([k, v]) => COLLAPSE_ID.test(k) && (v === null || typeof v === "string" || typeof v === "boolean" || typeof v === "number" || Array.isArray(v) && v.length <= 100 && v.every(x => typeof x === "string")));
}
function validPresetList(value: unknown): value is LogsFilterPreset[] {
  return Array.isArray(value) && value.length <= 100 && value.every(validFilterPreset) && new Set(value.map(x => x.id)).size === value.length;
}
function validValue(key: string, raw: string): boolean {
  if (new TextEncoder().encode(raw).length > MAX_KEY_BYTES) return false;
  if (key === ACTIVE_USER_STORAGE_KEY) return validUserId(raw);
  const uiMatch = key.match(/^nh_ui_state_v1::([a-z0-9][a-z0-9_-]{0,63}|all)$/);
  if (uiMatch) { try { return validUiState(JSON.parse(raw)); } catch { return false; } }
  const scoped = key.match(/^nh_u_([a-z0-9][a-z0-9_-]{0,63})::(.+)$/);
  if (!scoped) return false;
  const [, , base] = scoped;
  if (base === THEME_KEY) return raw === "light" || raw === "dark";
  if (/^nh_col_[a-zA-Z0-9_-]{1,80}$/.test(base)) return raw === "0" || raw === "1";
  try {
    const value: unknown = JSON.parse(raw);
    if (base === SCRIPT_KEY) return validScriptLibrary(value);
    if (base === PRESETS_KEY) return validPresetList(value);
  } catch { return false; }
  return false;
}
function keysFor(storage: Storage): string[] {
  const knownUsers = new Set<string>([ALL_USERS_ID]);
  for (let i = 0; i < storage.length; i++) {
    const key = storage.key(i) || "";
    const state = key.match(/^nh_ui_state_v1::([a-z0-9][a-z0-9_-]{0,63}|all)$/);
    const scoped = key.match(/^nh_u_([a-z0-9][a-z0-9_-]{0,63})::(?:color-scheme|nh_col_[a-zA-Z0-9_-]{1,80}|nh_error_script_library_v1|nh_logs_saved_presets_v1)$/);
    if (state) knownUsers.add(state[1]);
    if (scoped) knownUsers.add(scoped[1]);
  }
  const selected = new Set<string>([ACTIVE_USER_STORAGE_KEY]);
  for (const uid of knownUsers) {
    selected.add(`${UI_STATE_PREFIX}${uid}`);
    if (uid !== ALL_USERS_ID) {
      for (const base of [THEME_KEY, SCRIPT_KEY, PRESETS_KEY]) selected.add(`nh_u_${uid}::${base}`);
      for (let i = 0; i < storage.length; i++) {
        const key = storage.key(i) || "";
        if (key.startsWith(`nh_u_${uid}::nh_col_`) && /^nh_u_[a-z0-9][a-z0-9_-]{0,63}::nh_col_[a-zA-Z0-9_-]{1,80}$/.test(key)) selected.add(key);
      }
    }
  }
  return [...selected].sort();
}
function canonical(entries: BrowserStorageEntry[], originId: string): string { return JSON.stringify({ schema_version: 1, origin_id: originId, entries }); }
async function digest(text: string): Promise<string> {
  const bytes = new TextEncoder().encode(text);
  const result = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(result)].map(x => x.toString(16).padStart(2, "0")).join("");
}
async function currentOriginId(): Promise<string> {
  const origin = typeof location === "undefined" ? "" : location.origin;
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(origin));
  return `sha256:${[...new Uint8Array(hash)].map(x => x.toString(16).padStart(2, "0")).join("")}`;
}
export async function exportBrowserStorage(storage: Storage = localStorage): Promise<BrowserStoragePayload> {
  const entries: BrowserStorageEntry[] = [];
  let bytes = 0;
  for (const key of keysFor(storage)) {
    const value = storage.getItem(key);
    if (value === null) { entries.push({ key, status: "absent" }); continue; }
    bytes += new TextEncoder().encode(value).length;
    const valid = validValue(key, value);
    entries.push(valid ? { key, status: "captured", value } : { key, status: "invalid" });
  }
  if (bytes > MAX_TOTAL_BYTES) throw new BrowserStorageError("browser_invalid", "Browser backup exceeds its size limit.");
  const captured = entries.filter(x => x.status === "captured").length;
  const absent = entries.filter(x => x.status === "absent").length;
  const invalid = entries.length - captured - absent;
  const originId = await currentOriginId();
  return { schema_version: 1, origin_id: originId, checksum: await digest(canonical(entries, originId)), entries,
    coverage: { status: invalid ? "partial" : "complete", captured, absent, invalid } };
}
function allowedArchiveKey(key: unknown): key is string {
  return typeof key === "string" && (key === ACTIVE_USER_STORAGE_KEY || /^nh_ui_state_v1::(?:all|[a-z0-9][a-z0-9_-]{0,63})$/.test(key)
    || /^nh_u_[a-z0-9][a-z0-9_-]{0,63}::(?:color-scheme|nh_error_script_library_v1|nh_logs_saved_presets_v1|nh_col_[a-zA-Z0-9_-]{1,80})$/.test(key));
}
export async function validateBrowserStorage(payload: BrowserStoragePayload): Promise<void> {
  if (!payload || payload.schema_version !== 1 || !/^sha256:[0-9a-f]{64}$/.test(payload.origin_id) || !Array.isArray(payload.entries) || payload.entries.length > 1000)
    throw new BrowserStorageError("browser_invalid", "Browser backup schema or origin is not supported.");
  const entries = payload.entries;
  if (!entries.every(x => isRecord(x) && typeof x.key === "string"))
    throw new BrowserStorageError("browser_invalid", "Browser backup entries are malformed.");
  const users = new Set(entries.map(entry => entry.key.match(/^nh_ui_state_v1::(.+)$/)?.[1]
    ?? entry.key.match(/^nh_u_([^:]+)::/)?.[1]).filter((uid): uid is string => !!uid));
  if (new Set(entries.map(x => x.key)).size !== entries.length || entries.some(x => !allowedArchiveKey(x.key) || !["captured", "absent", "invalid"].includes(x.status)
    || x.status === "captured" && (typeof x.value !== "string" || !validValue(x.key, x.value))
    || x.status !== "captured" && x.value !== undefined
    || (x.key !== ACTIVE_USER_STORAGE_KEY && x.key.startsWith("nh_u_") && !users.has(x.key.match(/^nh_u_([^:]+)::/)?.[1] || ""))))
    throw new BrowserStorageError("browser_invalid", "Browser backup contains invalid or unsupported storage data.");
  const total = entries.reduce((sum, x) => sum + (typeof x.value === "string" ? new TextEncoder().encode(x.value).length : 0), 0);
  if (total > MAX_TOTAL_BYTES || payload.checksum !== await digest(canonical(entries, payload.origin_id))) throw new BrowserStorageError("browser_invalid", "Browser backup checksum or size is invalid.");
  const captured = entries.filter(x => x.status === "captured").length;
  const absent = entries.filter(x => x.status === "absent").length;
  const invalid = entries.filter(x => x.status === "invalid").length;
  if (!payload.coverage || payload.coverage.captured !== captured || payload.coverage.absent !== absent
    || payload.coverage.invalid !== invalid || payload.coverage.status !== (invalid ? "partial" : "complete"))
     throw new BrowserStorageError("browser_invalid", "Browser backup coverage metadata is inconsistent.");
}
export async function restoreBrowserStorage(payload: BrowserStoragePayload, storage: Storage = localStorage): Promise<BrowserRestoreReceipt> {
  await validateBrowserStorage(payload);
  const entries = payload.entries;
  const before = new Map<string, string | null>();
  try {
    for (const entry of entries) {
      before.set(entry.key, storage.getItem(entry.key));
      if (entry.status === "absent") storage.removeItem(entry.key);
      else if (entry.status === "captured") storage.setItem(entry.key, entry.value!);
    }
    return { restored: entries.filter(x => x.status !== "absent").length, browser_failed: false, rollback_complete: true };
  } catch (cause) {
    let rollbackComplete = true;
    for (const [key, value] of [...before].reverse()) {
      try { if (value === null) storage.removeItem(key); else storage.setItem(key, value); } catch { rollbackComplete = false; }
    }
    throw new BrowserStorageError(cause instanceof DOMException && cause.name === "QuotaExceededError" ? "browser_quota" : "browser_failed",
      rollbackComplete ? "Browser storage restore failed and the previous allowlisted values were restored." : "Browser storage restore failed; rollback was incomplete.");
  }
}
export function browserCoverage(payload?: BrowserStoragePayload | null): "absent" | "complete" | "partial" {
  return payload ? payload.coverage.status : "absent";
}
export const browserBackupLimits = { maxKeyBytes: MAX_KEY_BYTES, maxTotalBytes: MAX_TOTAL_BYTES } as const;
export type { ErrorPresetKey, NhErrorScriptMap };
