import { apiDelete, apiGet, apiPost } from "../api/client";
import { clearEmptyActiveDraft, getActiveDraft, setActiveDraft } from "./draft-store";
import { getUserStorageKey } from "./ui-state";
import {
  configureCommandPaletteServices,
  type AskResult,
  type CommandPaletteServices,
  type SimResult,
} from "@nh/router-ui/contracts/command-palette";
import {
  configureLogsPresetStorage,
  loadSavedPresets as readPresets,
  persistSavedPresets as writePresets,
  type LogsFilterPreset,
  type LogsPresetStorage,
} from "@nh/router-ui/contracts/filter-presets";

/** Router alone owns endpoints, user storage and active-draft cache invalidation. */
export const commandPaletteServices: CommandPaletteServices = {
  ask: (prompt) => apiPost<AskResult>("/api/assistant/ask", { prompt }),
  async simulate(result) {
    const client = result.diff?.affected_clients?.[0];
    let template = result.diff?.affected_templates?.[0];
    if (!client && !template) {
      try {
        const state = await apiGet<{ templates?: Array<{ id?: string; name?: string }> }>("/api/routing/state");
        template = state.templates?.[0]?.id || state.templates?.[0]?.name || "Chuẩn";
      } catch { template = "Chuẩn"; }
    }
    return apiPost<SimResult>(`/api/routing/drafts/${encodeURIComponent(result.draft_id!)}/simulate`, {
      ...(client ? { client } : { template_id: template || "Chuẩn" }), request_type: "TEXT_TOOL",
    });
  },
  async commit(result) {
    await apiPost(`/api/routing/drafts/${encodeURIComponent(result.draft_id!)}/commit`, {
      base_version: result.base_version,
      ...(result.draft_revision != null ? { draft_revision: result.draft_revision } : {}),
      summary: `⌘K: ${result.message}`,
    });
    if (getActiveDraft()?.draft_id === result.draft_id) setActiveDraft(null);
    else clearEmptyActiveDraft();
  },
  async discard(draftId) { await apiDelete(`/api/routing/drafts/${encodeURIComponent(draftId)}`); },
};
const PRESET_KEY = "nh_logs_saved_presets_v1";
export const logsPresetStorage: LogsPresetStorage = {
  load() {
    try { return JSON.parse(localStorage.getItem(getUserStorageKey(PRESET_KEY)) || "[]") as LogsFilterPreset[]; }
    catch { return []; }
  },
  save(presets) { localStorage.setItem(getUserStorageKey(PRESET_KEY), JSON.stringify(presets)); },
  subscribe(onChange) {
    const storage = (event: StorageEvent) => {
      if (!event.key || event.key === getUserStorageKey(PRESET_KEY)) onChange();
    };
    window.addEventListener("nh-user-changed", onChange);
    window.addEventListener("storage", storage);
    return () => {
      window.removeEventListener("nh-user-changed", onChange);
      window.removeEventListener("storage", storage);
    };
  },
};
export const loadSavedPresets = (): LogsFilterPreset[] => readPresets(logsPresetStorage);
export const persistSavedPresets = (presets: LogsFilterPreset[]): void => writePresets(presets, logsPresetStorage);
configureCommandPaletteServices(document, commandPaletteServices);
configureLogsPresetStorage(document, logsPresetStorage);
