import type { NhToastInput } from "../components/common/toast";
import { getActiveUserId, getUserStorageKey } from "./ui-state";

export const WARNING_PREFS_STORAGE_KEY = "nh_toast_warning_prefs_v1";

export type ToastWarningKind = "config" | "generic";

export interface ToastWarningItem {
  key: string;
  groupKey: string;
  groupLabel: string;
  kind: ToastWarningKind;
  text: string;
}

export interface ToastWarningGroup {
  key: string;
  label: string;
  items: ToastWarningItem[];
  /** Nhóm đang được phép hiện toast. Có thể vẫn còn dòng con bị tắt. */
  enabled: boolean;
  /** Nhóm đang bật nhưng đã tắt một phần các dòng con. */
  indeterminate: boolean;
  disabledCount: number;
  /** Các dòng con đang tắt (gồm cả toàn bộ dòng khi nhóm đang tắt). */
  disabledItemKeys: string[];
}

interface StoredWarningPrefs {
  version: 1;
  disabledGroups: string[];
  disabledItems: string[];
  known: ToastWarningItem[];
}

interface ParsedWarningToast {
  kind: ToastWarningKind;
  items: ToastWarningItem[];
  /** Tiền tố tiêu đề dạng "Cảnh báo ... (N)" để tính lại số khi lọc dòng. */
  titleBase?: string;
}

const MAX_KNOWN_WARNINGS = 200;
const CONFIG_TITLE_RE = /^(Cảnh báo(?: cấu hình)?) \(\d+\)$/i;
const LEG_PREFIX_RE = /^\s*Leg\s+[^:\n]+:\s*/i;

function warningKey(scope: string, text: string): string {
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return `${scope}-${(hash >>> 0).toString(36)}`;
}

function normalizeGroupLabel(text: string): string {
  const normalized = text.replace(LEG_PREFIX_RE, "").replace(/\s+/g, " ").trim();
  return normalized || text.replace(/\s+/g, " ").trim();
}

function parseWarningToast(title: string, description = ""): ParsedWarningToast {
  const cleanTitle = title.trim() || "Cảnh báo";
  const cleanDescription = description.trim();
  const titleMatch = CONFIG_TITLE_RE.exec(cleanTitle);

  if (titleMatch && cleanDescription) {
    const lines = cleanDescription.split(/\s+·\s+/).map((line) => line.trim()).filter(Boolean);
    if (lines.length > 0) {
      return {
        kind: "config",
        titleBase: titleMatch[1],
        items: lines.map((text) => {
          const groupLabel = normalizeGroupLabel(text);
          return {
            key: warningKey("config-item", text),
            groupKey: warningKey("config-group", groupLabel),
            groupLabel,
            kind: "config",
            text,
          };
        }),
      };
    }
  }

  const parts = cleanDescription
    ? cleanDescription.split(/\s+·\s+/).map((part) => part.trim()).filter(Boolean)
    : [];
  const texts = parts.length > 0 ? parts : [cleanTitle];
  return {
    kind: "generic",
    items: texts.map((text) => ({
      key: warningKey("generic-item", `${cleanTitle}\n${text}`),
      groupKey: warningKey("generic-group", cleanTitle),
      groupLabel: cleanTitle,
      kind: "generic",
      text,
    })),
  };
}

function emptyPrefs(): StoredWarningPrefs {
  return { version: 1, disabledGroups: [], disabledItems: [], known: [] };
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? Array.from(new Set(value.filter((item): item is string => typeof item === "string"))) : [];
}

function normalizeKnown(value: unknown): ToastWarningItem[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  const known: ToastWarningItem[] = [];
  for (const raw of value) {
    if (!raw || typeof raw !== "object") continue;
    const item = raw as Partial<ToastWarningItem>;
    if (
      typeof item.key !== "string" ||
      typeof item.groupKey !== "string" ||
      typeof item.groupLabel !== "string" ||
      (item.kind !== "config" && item.kind !== "generic") ||
      typeof item.text !== "string" ||
      !item.key ||
      seen.has(item.key)
    ) continue;
    seen.add(item.key);
    known.push({
      key: item.key,
      groupKey: item.groupKey,
      groupLabel: item.groupLabel,
      kind: item.kind,
      text: item.text,
    });
  }
  return known.slice(-MAX_KNOWN_WARNINGS);
}

function readPrefs(userId: string): StoredWarningPrefs {
  try {
    const key = getUserStorageKey(WARNING_PREFS_STORAGE_KEY, userId);
    const raw = typeof localStorage !== "undefined" ? localStorage.getItem(key) : null;
    if (!raw) return emptyPrefs();
    const parsed = JSON.parse(raw) as Partial<StoredWarningPrefs>;
    return {
      version: 1,
      disabledGroups: strings(parsed.disabledGroups),
      disabledItems: strings(parsed.disabledItems),
      known: normalizeKnown(parsed.known),
    };
  } catch {
    return emptyPrefs();
  }
}

function writePrefs(userId: string, prefs: StoredWarningPrefs): void {
  try {
    if (typeof localStorage === "undefined") return;
    localStorage.setItem(getUserStorageKey(WARNING_PREFS_STORAGE_KEY, userId), JSON.stringify(prefs));
  } catch {
    // Storage có thể bị chặn/đầy: cảnh báo vẫn hoạt động trong phiên hiện tại.
  }
}

function rememberItems(prefs: StoredWarningPrefs, items: ToastWarningItem[]): void {
  for (const item of items) {
    prefs.known = prefs.known.filter((known) => known.key !== item.key);
    prefs.known.push({ ...item });
  }
  if (prefs.known.length > MAX_KNOWN_WARNINGS) {
    prefs.known = prefs.known.slice(-MAX_KNOWN_WARNINGS);
  }
}

function updatePrefs(userId: string, update: (prefs: StoredWarningPrefs) => void): void {
  const prefs = readPrefs(userId);
  update(prefs);
  writePrefs(userId, prefs);
}

/**
 * Ghi nhận cảnh báo đã gặp và lọc toast theo tuỳ chọn của user hiện tại.
 * Trả về null nếu toàn bộ cảnh báo trong toast đang bị tắt.
 */
export function filterWarningToast(input: NhToastInput, userId: string = getActiveUserId()): NhToastInput | null {
  if (input.variant !== "warning") return input;

  const parsed = parseWarningToast(input.title, input.description ?? "");
  const prefs = readPrefs(userId);
  rememberItems(prefs, parsed.items);
  writePrefs(userId, prefs);

  const disabledGroups = new Set(prefs.disabledGroups);
  const disabledItems = new Set(prefs.disabledItems);
  const active = parsed.items.filter((item) => !disabledGroups.has(item.groupKey) && !disabledItems.has(item.key));

  if (active.length === 0) return null;
  if (active.length === parsed.items.length) return input;

  return {
    ...input,
    ...(parsed.titleBase ? { title: `${parsed.titleBase} (${active.length})` } : {}),
    description: active.map((item) => item.text).join(" · "),
  };
}

/** Danh sách cảnh báo đã gặp, nhóm mới gặp gần nhất đứng trước. */
export function listWarningGroups(userId: string = getActiveUserId()): ToastWarningGroup[] {
  const prefs = readPrefs(userId);
  const disabledGroups = new Set(prefs.disabledGroups);
  const disabledItems = new Set(prefs.disabledItems);
  const byGroup = new Map<string, ToastWarningItem[]>();
  for (const item of prefs.known) {
    const items = byGroup.get(item.groupKey);
    if (items) items.push(item);
    else byGroup.set(item.groupKey, [item]);
  }

  return Array.from(byGroup.entries()).reverse().map(([key, items]) => {
    const groupDisabled = disabledGroups.has(key);
    const disabledItemKeys = groupDisabled
      ? items.map((item) => item.key)
      : items.filter((item) => disabledItems.has(item.key)).map((item) => item.key);
    const disabledCount = disabledItemKeys.length;
    return {
      key,
      label: items[0].groupLabel,
      items,
      enabled: !groupDisabled,
      indeterminate: !groupDisabled && disabledCount > 0,
      disabledCount,
      disabledItemKeys,
    };
  });
}

/** Bật nhóm sẽ bật lại đủ mọi dòng con; tắt nhóm tắt cả nhóm. */
export function setWarningGroupEnabled(groupKey: string, enabled: boolean, userId: string = getActiveUserId()): void {
  updatePrefs(userId, (prefs) => {
    const itemKeys = new Set(prefs.known.filter((item) => item.groupKey === groupKey).map((item) => item.key));
    prefs.disabledItems = prefs.disabledItems.filter((key) => !itemKeys.has(key));
    prefs.disabledGroups = prefs.disabledGroups.filter((key) => key !== groupKey);
    if (!enabled) prefs.disabledGroups.push(groupKey);
  });
}

export function setWarningItemEnabled(itemKey: string, enabled: boolean, userId: string = getActiveUserId()): void {
  updatePrefs(userId, (prefs) => {
    prefs.disabledItems = prefs.disabledItems.filter((key) => key !== itemKey);
    if (!enabled) prefs.disabledItems.push(itemKey);
  });
}

export function setAllWarningsEnabled(enabled: boolean, userId: string = getActiveUserId()): void {
  updatePrefs(userId, (prefs) => {
    prefs.disabledItems = [];
    prefs.disabledGroups = enabled ? [] : Array.from(new Set(prefs.known.map((item) => item.groupKey)));
  });
}

export function countDisabledWarnings(userId: string = getActiveUserId()): number {
  return listWarningGroups(userId).reduce((total, group) => total + group.disabledCount, 0);
}
