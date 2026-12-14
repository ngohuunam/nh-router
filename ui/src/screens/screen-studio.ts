import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ApiError, apiGet, apiPatch, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/loading";
import "../components/common/note-box";
import "../components/common/popover";
import "../components/common/process-bar";
import "../components/common/segmented";
import "../components/studio/error-script-dialog";
import type { ErrorPresetKey, NhErrorScriptMap } from "../components/studio/error-script-dialog";
import "../components/studio/leg-card";
import type { NhLegCapChip } from "../components/studio/leg-card";
import {
  applyDraftOpWithState,
  clearEmptyActiveDraft,
  commitActiveDraft,
  discardActiveDraft,
  ensureActiveDraft,
  expandTemplateLegIds,
  extractLegIds,
  getActiveDraft,
  getChainItems,
  setActiveDraft,
  setTemplateItems,
  wouldSubchainCreateCycle,
  type ActiveDraftSession,
  type ChainHookItem,
  type ChainItem,
  type DraftTemplate,
} from "../lib/draft-store";
import { formatTokens } from "../lib/format-vi";
import { getActiveUserId, patchUserUiState, readUserUiState } from "../lib/ui-state";
import { icons } from "../lib/icons";
import { createReadyLatch, readScreenCache, writeScreenCache } from "../lib/screen-cache";
import { navigateTo, pushToast } from "../lib/toast-bus";
import { LEG_CAP_META, parseExtraHeadersText, type TurnLimitScope } from "./screen-providers-dialogs";
import {
  HOOK_ADD_ITEMS,
  hookToFormDraft,
  renderHookChainNode,
  renderHookInspector,
  renderSubchainInspector,
  renderSubchainNode,
  type HookFormDraft,
} from "./screen-studio-chain";
import { renderStudioDialogs } from "./screen-studio-dialogs";
import { defaultTimeWindows, timeWindowsToWire, validateTimeWindows } from "./screen-studio-time-lock";
import { handleChainItemPointerDown } from "./screen-studio-drag";

interface StudioLeg {
  id: string;
  name: string;
  provider_id: string;
  model_id: string;
  enabled: boolean;
  capabilities: Record<string, { supported?: boolean; mode?: string }>;
  catalog_capabilities?: Record<string, { supported?: boolean; mode?: string }>;
  max_context: number;
  allow_context_up_to: number;
  max_output?: number;
  allow_output_up_to?: number;
  max_requests_per_turn?: number | null;
  allow_requests_per_turn?: number | null;
  turn_limit_scope?: TurnLimitScope;
  error_script_preset: ErrorPresetKey;
  error_script: NhErrorScriptMap;
  credentials?: Array<{
    id?: string;
    label?: string;
    masked_value?: string;
    status?: string;
    cooldown_until?: number | null;
    last_error?: string;
    max_requests_per_turn?: number | null;
    turn_limit_scope?: TurnLimitScope;
  }>;
}

interface StudioClientInfo {
  id: string;
  name: string;
  enabled?: boolean;
  is_internal?: boolean;
  assignments?: Record<string, string | null>;
}

interface StudioCacheData {
  version: number;
  liveTemplates: DraftTemplate[];
  clients: StudioClientInfo[];
  legs: StudioLeg[];
  providersMap: Record<string, string>;
  providersStatusMap: Record<string, string>;
  providersTurnMap: Record<string, { max?: number | null; allow?: number | null; scope?: TurnLimitScope }>;
}

const CAP_KEYS: Array<NhLegCapChip["key"]> = ["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"];

@customElement("nh-screen-studio")
export class NhScreenStudio extends LitElement {
  @property({ type: String }) focusLegId = "";
  @property({ type: Number }) refreshTick = 0;

  @state() private version = 1;
  @state() private liveTemplates: DraftTemplate[] = [];
  @state() private legs: StudioLeg[] = [];
  @state() private providersMap: Record<string, string> = {};
  @state() private providersStatusMap: Record<string, string> = {};
  @state() private providersTurnMap: Record<string, { max?: number | null; allow?: number | null; scope?: TurnLimitScope }> = {};
  @state() private clients: StudioClientInfo[] = [];
  @state() private draft: ActiveDraftSession | null = getActiveDraft();
  @state() private selectedLegId = "";
  @state() private selectedTplId = "";
  @state() private selectedChainNode: { tplId: string; index: number } | null = null;
  @state() private hookDraft: HookFormDraft | null = null;
  @state() private loading = true;
  @state() private error = "";
  @state() private busy = false;
  @state() private scriptDlgOpen = false;
  @state() private createName = "";
  @state() private cloneSourceId = "";
  @state() private renameTplId = "";
  @state() private renameName = "";
  @state() private deleteTplId = "";
  @state() private deleteTplName = "";
  @state() private simClient = "";
  @state() private simType = "TEXT_TOOL";
  @state() private simHasTool = true;
  @state() private simMaxContext = "";
  @state() private simMaxOutput = "";
  @state() private simTurnRequests = "";
  @state() private simTurnLimitScope: TurnLimitScope = "turn";
  @state() private simResult: Record<string, unknown> | null = null;

  private _dragCleanup: (() => void) | null = null;
  private _ready = createReadyLatch();
  private _hasData = false;
  private _selectionUserId = getActiveUserId();

  get whenReady(): Promise<void> {
    return this._ready.promise;
  }

  protected createRenderRoot() { return this; }

  connectedCallback() {
    super.connectedCallback();
    this._restoreSelection();
    window.addEventListener("nh-user-changed", this._onUserChanged);
    window.addEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.addEventListener("nh-sse-event", this._onSse);
    const cached = readScreenCache<StudioCacheData>(this, "studio:data");
    if (cached) {
      this._applyLoadedData(cached);
      this.loading = false;
      this._ready.resolve();
      void this._load(false);
    } else {
      void this._load(true);
    }
  }

  disconnectedCallback() {
    this._saveSelection();
    super.disconnectedCallback();
    window.removeEventListener("nh-user-changed", this._onUserChanged);
    this._ready.resolve();
    this._dragCleanup?.();
    this._dragCleanup = null;
    window.removeEventListener("nh-draft-updated", this._onDraftSync as EventListener);
    window.removeEventListener("nh-sse-event", this._onSse);
  }

  protected willUpdate(changed: PropertyValues) {
    if (this.focusLegId && (changed.has("focusLegId") || !this._hasData)) {
      this.selectedLegId = this.focusLegId;
      this.selectedTplId = "";
      this.selectedChainNode = null;
      this.hookDraft = null;
      if (this._hasData) this._validateSelection();
    }
  }

  protected updated(changed: PropertyValues) {
    if (this.isConnected && (changed.has("selectedLegId") || changed.has("selectedTplId")
      || changed.has("selectedChainNode") || changed.has("loading") || changed.has("focusLegId"))) {
      this._saveSelection();
    }
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) void this._load(false);
  }

  private _restoreSelection(): void {
    this._selectionUserId = getActiveUserId();
    const saved = readUserUiState(this._selectionUserId).studio;
    this.selectedLegId = typeof saved?.legId === "string" ? saved.legId : "";
    this.selectedTplId = typeof saved?.tplId === "string" ? saved.tplId : "";
    const node = saved?.chainNode;
    this.selectedChainNode = node && typeof node.tplId === "string"
      && typeof node.index === "number" && Number.isInteger(node.index) && node.index >= 0
      ? { tplId: node.tplId, index: node.index } : null;
    this.hookDraft = null;
  }

  private _saveSelection(): void {
    if (!this._hasData || this._selectionUserId !== getActiveUserId()) return;
    patchUserUiState({ studio: {
      legId: this.selectedLegId,
      tplId: this.selectedTplId,
      chainNode: this.selectedChainNode,
    } }, this._selectionUserId);
  }

  private _onUserChanged = (): void => {
    this._restoreSelection();
    this.scriptDlgOpen = false;
    if (this._hasData) this._validateSelection();
  };

  private _onDraftSync = (e: CustomEvent<ActiveDraftSession | null>) => {
    const prev = this.draft;
    const next = e.detail;
    this.draft = next;
    if (prev !== null && next === null) {
      this.selectedChainNode = null;
      this.hookDraft = null;
    }
  };

  private _onSse = (e: Event) => {
    const det = (e as CustomEvent<{ ev?: string }>).detail;
    if (det?.ev === "routing_committed" || det?.ev === "snapshot_reloaded") {
      clearEmptyActiveDraft();
      void this._load(false);
    }
  };

  private _applyLoadedData(payload: StudioCacheData, prevNodeItem?: ChainItem): void {
    this.version = payload.version;
    const active = getActiveDraft();
    if (active && active.changes_count === 0 && active.base_version !== this.version) {
      clearEmptyActiveDraft();
    }
    this.liveTemplates = payload.liveTemplates;
    this.clients = payload.clients;
    this.legs = payload.legs;
    this.providersMap = payload.providersMap;
    this.providersStatusMap = payload.providersStatusMap;
    this.providersTurnMap = payload.providersTurnMap;
    this._hasData = true;
    this._validateSelection(prevNodeItem);
    if (!this.clients.some((c) => c.name === this.simClient || c.id === this.simClient)) {
      this.simClient = this.clients[0]?.name || "";
    }
  }

  private _validateSelection(prevNodeItem?: ChainItem): void {
    if (!this.legs.some((l) => l.id === this.selectedLegId)) this.selectedLegId = "";
    const curTpls = this._templates();
    if (!curTpls.some((t) => t.id === this.selectedTplId)) this.selectedTplId = "";
    if (this.selectedChainNode) {
      const nodeTpl = curTpls.find((t) => t.id === this.selectedChainNode!.tplId);
      const nodeItem = nodeTpl ? getChainItems(nodeTpl)[this.selectedChainNode.index] : undefined;
      if (!nodeItem || (nodeItem.type !== "hook" && nodeItem.type !== "template")) {
        this.selectedChainNode = null;
        this.hookDraft = null;
      } else if (nodeItem.type === "template") {
        this.hookDraft = null;
      } else if (prevNodeItem !== undefined && JSON.stringify(prevNodeItem) !== JSON.stringify(nodeItem)) {
        this.hookDraft = hookToFormDraft(nodeItem);
      }
    }
  }

  private async _load(showSkeleton: boolean): Promise<void> {
    if (showSkeleton) this.loading = true;
    this.error = "";
    const prevTpls = this._templates();
    const prevNodeItem = this.selectedChainNode
      ? (() => {
          const pt = prevTpls.find((t) => t.id === this.selectedChainNode!.tplId);
          return pt ? getChainItems(pt)[this.selectedChainNode!.index] : undefined;
        })()
      : undefined;
    try {
      const [sRes, cRes] = await Promise.all([
        apiGet<{ version: number; templates: DraftTemplate[]; clients: StudioClientInfo[] }>("/api/routing/state"),
        apiGet<{ providers: Array<{ id: string; name: string; status?: string; max_requests_per_turn?: number | null; allow_requests_per_turn?: number | null; turn_limit_scope?: TurnLimitScope }>; legs: StudioLeg[] }>("/api/routing/catalog"),
      ]);
      const payload: StudioCacheData = {
        version: sRes.version ?? 1,
        liveTemplates: sRes.templates ?? [],
        clients: sRes.clients ?? [],
        legs: cRes.legs ?? [],
        providersMap: Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, p.name])),
        providersStatusMap: Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, p.status ?? "active"])),
        providersTurnMap: Object.fromEntries((cRes.providers ?? []).map((p) => [p.id, { max: p.max_requests_per_turn, allow: p.allow_requests_per_turn, scope: p.turn_limit_scope }])),
      };
      this._applyLoadedData(payload, prevNodeItem);
      writeScreenCache(this, "studio:data", payload);
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      this.loading = false;
      this._ready.resolve();
    }
  }

  private _templates(): DraftTemplate[] { return this.draft?.state.templates ?? this.liveTemplates; }

  private _effectiveLeg(legId: string): StudioLeg | undefined {
    const base = this.legs.find((l) => l.id === legId);
    if (!base) return undefined;
    const ov = this.draft?.state.leg_overrides?.[legId]?.fields as Partial<StudioLeg> | undefined;
    if (!ov) return base;
    const mergedCaps: Record<string, { supported?: boolean; mode?: string }> = { ...(base.capabilities ?? {}) };
    for (const [ck, cv] of Object.entries(ov.capabilities || {})) {
      mergedCaps[ck] = { ...(base.capabilities?.[ck] || {}), ...(cv || {}) };
    }
    return { ...base, ...ov, capabilities: mergedCaps };
  }

  private _showDlg(id: string): void {
    const dlg = this.querySelector<NhDialog>(`#${id}`);
    if (dlg) { if (dlg.hasUpdated) dlg.show(); else void dlg.updateComplete.then(() => dlg.show()); }
  }

  private _remapSelectionAfterMove(tplId: string, fromIdx: number, toIdx: number): void {
    const sel = this.selectedChainNode;
    if (!sel || sel.tplId !== tplId) return;
    let nextIdx = sel.index;
    if (sel.index === fromIdx) nextIdx = toIdx;
    else if (fromIdx < sel.index && sel.index <= toIdx) nextIdx = sel.index - 1;
    else if (toIdx <= sel.index && sel.index < fromIdx) nextIdx = sel.index + 1;
    if (nextIdx !== sel.index) this.selectedChainNode = { tplId, index: nextIdx };
  }

  private _remapSelectionAfterRemove(tplId: string, removedIdx: number): void {
    const sel = this.selectedChainNode;
    if (!sel || sel.tplId !== tplId || removedIdx < 0) return;
    if (sel.index === removedIdx) {
      this.selectedChainNode = null;
      this.hookDraft = null;
    } else if (sel.index > removedIdx) {
      this.selectedChainNode = { tplId, index: sel.index - 1 };
    }
  }

  private async _commitChainItems(tplId: string, nextItems: ChainItem[], errTitle: string): Promise<boolean> {
    try {
      await applyDraftOpWithState(
        "set_attribute",
        { template_id: tplId, attr: "items", value: nextItems },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) setTemplateItems(t, nextItems);
          return prev;
        },
        this.version,
      );
      return true;
    } catch (err) {
      pushToast({ variant: "error", title: errTitle, description: err instanceof Error ? err.message : String(err) });
      return false;
    }
  }

  private async _moveLeg(tplId: string, legId: string, toIndex: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const preItems = tpl ? getChainItems(tpl) : [];
    const fromIdx = preItems.findIndex((x) => x.type === "leg" && x.leg_id === legId);
    const clampedTo = Math.max(0, Math.min(toIndex, Math.max(0, preItems.length - 1)));
    try {
      await applyDraftOpWithState(
        "move_leg",
        { template_id: tplId, leg_id: legId, to_index: toIndex },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) {
            const curItems = getChainItems(t);
            const existing = curItems.find((x) => x.type === "leg" && x.leg_id === legId) ?? { type: "leg" as const, leg_id: legId };
            const items = curItems.filter((x) => !(x.type === "leg" && x.leg_id === legId));
            items.splice(Math.max(0, Math.min(toIndex, items.length)), 0, existing);
            setTemplateItems(t, items);
          }
          return prev;
        },
        this.version,
      );
      if (fromIdx >= 0) this._remapSelectionAfterMove(tplId, fromIdx, clampedTo);
    } catch (err) {
      pushToast({ variant: "error", title: "Không di chuyển được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _moveChainItem(tplId: string, fromIdx: number, toIdx: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    if (!tpl) return;
    const items = [...getChainItems(tpl)];
    if (fromIdx < 0 || fromIdx >= items.length) return;
    const clampedTo = Math.max(0, Math.min(toIdx, items.length - 1));
    if (clampedTo === fromIdx) return;
    const item = items[fromIdx]!;
    if (item.type === "leg" && items.every((x) => x.type === "leg")) {
      await this._moveLeg(tplId, item.leg_id, clampedTo);
      return;
    }
    items.splice(fromIdx, 1);
    items.splice(clampedTo, 0, item);
    const ok = await this._commitChainItems(tplId, items, "Không di chuyển được mục trong dây");
    if (!ok) return;
    this._remapSelectionAfterMove(tplId, fromIdx, clampedTo);
  }

  private async _addLeg(tplId: string, legId: string): Promise<void> {
    try {
      await applyDraftOpWithState(
        "add_leg",
        { template_id: tplId, leg_id: legId },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t && !t.leg_ids.includes(legId)) {
            const nextItems = [...getChainItems(t), { type: "leg" as const, leg_id: legId }];
            setTemplateItems(t, nextItems);
            t.new_leg_ids = [...(t.new_leg_ids || []), legId];
          }
          return prev;
        },
        this.version,
      );
      this.selectedLegId = legId;
      this.selectedTplId = tplId;
      this.selectedChainNode = null;
      this.hookDraft = null;
    } catch (err) {
      pushToast({ variant: "error", title: "Không thêm được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _removeLeg(tplId: string, legId: string): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const removedIdx = tpl ? getChainItems(tpl).findIndex((x) => x.type === "leg" && x.leg_id === legId) : -1;
    try {
      await applyDraftOpWithState(
        "remove_leg",
        { template_id: tplId, leg_id: legId },
        (prev) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) {
            const nextItems = getChainItems(t).filter((x) => !(x.type === "leg" && x.leg_id === legId));
            setTemplateItems(t, nextItems);
          }
          return prev;
        },
        this.version,
      );
      this._remapSelectionAfterRemove(tplId, removedIdx);
    } catch (err) {
      pushToast({ variant: "error", title: "Không gỡ được leg", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _addHook(tplId: string, presetId: string): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    if (!tpl) return;
    const hook_type = HOOK_ADD_ITEMS.find((item) => item.id === presetId)?.id;
    if (!hook_type) return;
    const hook: ChainHookItem = { type: "hook", hook_type, id: `hook-${Date.now()}` };
    if (hook_type === "time_lock") {
      hook.mode = "allow";
      hook.time_windows = defaultTimeWindows();
    } else if (hook_type === "set_headers") {
      hook.headers = {};
    } else if (hook_type === "override_ua") {
      hook.ua_mode = "override";
      hook.user_agent = "";
    }
    const items = [...getChainItems(tpl)];
    const insertIdx = items.length;
    items.push(hook);
    const ok = await this._commitChainItems(tplId, items, "Không thêm được Hook");
    if (!ok) return;
    this.selectedTplId = tplId;
    this.selectedChainNode = { tplId, index: insertIdx };
    this.hookDraft = hookToFormDraft(hook);
  }

  private async _saveHook(tplId: string, index: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const hd = this.hookDraft;
    if (!tpl || !hd) return;
    if (hd.hook_type === "time_lock") {
      const errors = validateTimeWindows(hd.time_windows);
      const invalidIndex = errors.findIndex((e) => Object.keys(e).length > 0);
      if (!hd.time_windows.length || invalidIndex >= 0) {
        this.hookDraft = { ...hd, time_touched: errors.flatMap((e, i) => Object.keys(e).map((key) => `${i}.${key}`)) };
        await this.updateComplete;
        const invalidKey = Object.keys(errors[invalidIndex] ?? {})[0];
        this.querySelector<HTMLInputElement>(`[data-time-window="${invalidIndex}"] [data-time-field="${invalidKey}"] input`)?.focus();
        if (!hd.time_windows.length) pushToast({ variant: "error", title: "Cần ít nhất một khoảng giờ" });
        return;
      }
    }
    const items = [...getChainItems(tpl)];
    const prev = items[index];
    if (!prev || prev.type !== "hook") return;
    const nextHook: ChainHookItem = {
      type: "hook",
      hook_type: hd.hook_type,
      id: prev.id || `hook-${Date.now()}`,
      ...(prev.label ? { label: prev.label } : {}),
    };
    if (hd.hook_type === "time_lock") {
      nextHook.mode = hd.mode;
      nextHook.time_windows = timeWindowsToWire(hd.time_windows);
    } else if (hd.hook_type === "override_ua" || hd.hook_type === "set_headers") {
      const { headers, error } = parseExtraHeadersText(hd.headers_text);
      if (error) {
        pushToast({ variant: "error", title: error });
        return;
      }
      if (Object.keys(headers).length) nextHook.headers = headers;
      if (hd.hook_type === "override_ua") {
        nextHook.ua_mode = hd.ua_mode;
        if (hd.user_agent.trim()) nextHook.user_agent = hd.user_agent.trim();
      }
    }
    items[index] = nextHook;
    const ok = await this._commitChainItems(tplId, items, "Lưu Hook thất bại");
    if (!ok) return;
    pushToast({ variant: "success", title: "Đã lưu Hook vào bản nháp" });
  }

  private async _addSubchain(tplId: string, subTplId: string): Promise<void> {
    const tpls = this._templates();
    if (wouldSubchainCreateCycle(tpls, tplId, subTplId)) {
      pushToast({ variant: "error", title: "Không thể chèn dây con vì sẽ tạo vòng lặp" });
      return;
    }
    const tpl = tpls.find((t) => t.id === tplId);
    if (!tpl) return;
    const items = [...getChainItems(tpl), { type: "template" as const, template_id: subTplId }];
    const ok = await this._commitChainItems(tplId, items, "Không thêm được dây con");
    if (!ok) return;
    this.selectedTplId = tplId;
    this.selectedChainNode = { tplId, index: items.length - 1 };
    this.hookDraft = null;
  }

  private async _removeChainItem(tplId: string, index: number): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    if (!tpl) return;
    const items = [...getChainItems(tpl)];
    const target = items[index];
    if (!target) return;
    if (target.type === "leg") {
      await this._removeLeg(tplId, target.leg_id);
      return;
    }
    items.splice(index, 1);
    const ok = await this._commitChainItems(tplId, items, "Không xóa được bước trong dây");
    if (!ok) return;
    this._remapSelectionAfterRemove(tplId, index);
  }

  private async _setChainLegEnabled(tplId: string, legId: string, nextEnabled?: boolean): Promise<void> {
    const tpl = this._templates().find((t) => t.id === tplId);
    const curItem = tpl
      ? getChainItems(tpl).find((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg" && it.leg_id === legId)
      : undefined;
    const effNext = typeof nextEnabled === "boolean" ? nextEnabled : curItem?.enabled === false;
    try {
      await applyDraftOpWithState(
        "set_attribute",
        { template_id: tplId, leg_id: legId, attr: "enabled", value: effNext },
        (prev, res) => {
          const t = prev.templates.find((x) => x.id === tplId);
          if (t) {
            if (Array.isArray(res.items)) {
              setTemplateItems(t, res.items as ChainItem[]);
            } else {
              const nextItems = getChainItems(t).map((it) => {
                if (it.type !== "leg" || it.leg_id !== legId) return it;
                return effNext ? { type: "leg" as const, leg_id: legId } : { type: "leg" as const, leg_id: legId, enabled: false };
              });
              setTemplateItems(t, nextItems);
            }
          }
          return prev;
        },
        this.version,
      );
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật trạng thái leg trên dây thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _setLegAttr(legId: string, attr: string, value: unknown): Promise<void> {
    try {
      await applyDraftOpWithState(
        "set_attribute",
        { leg_id: legId, attr, value },
        (prev) => {
          const cur = (prev.leg_overrides[legId] ??= { base_entity_revision: 1, fields: {} });
          if (CAP_KEYS.includes(attr as NhLegCapChip["key"])) {
            const caps = { ...((cur.fields.capabilities as Record<string, unknown>) || {}) };
            const prevBase = this.legs.find((l) => l.id === legId);
            const prevCap = prevBase?.capabilities?.[attr] ?? { supported: true, mode: "block" };
            const catSup = prevBase?.catalog_capabilities?.[attr]?.supported !== false;
            caps[attr] = { ...prevCap, supported: catSup && prevCap.supported !== false, mode: value };
            cur.fields.capabilities = caps;
          } else { cur.fields[attr] = value; }
          return prev;
        },
        this.version,
      );
    } catch (err) {
      pushToast({ variant: "error", title: "Cập nhật leg thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _commit(): Promise<void> {
    this.busy = true;
    try {
      const res = await commitActiveDraft("Studio: lưu thay đổi cấu hình");
      this.hookDraft = null;
      this.querySelector<NhDialog>("#studio-diff-dlg")?.close();
      pushToast({ variant: "success", title: "Đã áp dụng cấu hình mới" });
      const warns = Array.isArray(res?.warnings) ? (res.warnings as string[]) : [];
      if (warns.length > 0) {
        pushToast({ variant: "warning", title: `Cảnh báo cấu hình (${warns.length})`, description: warns.join(" · ") });
      }
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Áp dụng cấu hình thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private async _discardDraft(): Promise<void> {
    try {
      await discardActiveDraft();
    } catch (err) {
      pushToast({ variant: "error", title: "Hủy bản nháp thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.selectedChainNode = null;
      this.hookDraft = null;
    }
  }

  private async _undo(): Promise<void> {
    try {
      await apiPost("/api/routing/undo", {});
      clearEmptyActiveDraft();
      this.selectedChainNode = null;
      this.hookDraft = null;
      pushToast({ variant: "success", title: "Đã hoàn tác 1 phiên bản" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Hoàn tác thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _reactivateCred(credId: string): Promise<void> {
    if (this.busy) return;
    this.busy = true;
    try {
      await apiPatch(`/api/keys/${encodeURIComponent(credId)}`, { status: "active" });
      pushToast({ variant: "success", title: "Đã kích hoạt lại API Key" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Kích hoạt lại Key thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private _legCardStatus(leg: StudioLeg): { status: "active" | "paused" | "gate-blocked"; gateReason: string } {
    if (!leg.enabled) return { status: "paused", gateReason: "" };
    if ((this.providersStatusMap[leg.provider_id] ?? "active") !== "active") {
      return { status: "gate-blocked", gateReason: "Provider tạm dừng" };
    }
    if (Array.isArray(leg.credentials) && !leg.credentials.some((c) => c.status === "active" || c.status === "cooldown")) {
      return { status: "gate-blocked", gateReason: "Chưa có key khả dụng" };
    }
    return { status: "active", gateReason: "" };
  }

  private _renderInspector() {
    const tpls = this._templates();
    const selNode = this.selectedChainNode;
    const nodeTpl = selNode ? tpls.find((t) => t.id === selNode.tplId) : undefined;
    const nodeItem = selNode && nodeTpl ? getChainItems(nodeTpl)[selNode.index] : undefined;

    const leg = this._effectiveLeg(this.selectedLegId);
    const tpl = nodeTpl
      ?? tpls.find((t) => t.id === this.selectedTplId)
      ?? tpls.find((t) => getChainItems(t).some((it) => it.type === "leg" && it.leg_id === this.selectedLegId));
    const tplHeader = tpl
      ? html`<div class="nh-inspector-bounds" data-tpl-header=${tpl.id}>
          <div class="nh-row-wrap" style="gap:0.375rem;">
            <span class="nh-kpi-sub" style="font-weight:600;">Dây:</span>
            ${tpls.length > 1
              ? html`<select
                  class="nh-select"
                  style="width:auto;min-width:8rem;"
                  aria-label="Chọn dây định tuyến"
                  .value=${tpl.id}
                  @change=${(e: Event) => {
                    this.selectedTplId = (e.target as HTMLSelectElement).value;
                    this.selectedChainNode = null;
                    this.hookDraft = null;
                  }}
                >
                  ${tpls.map((t) => html`<option value=${t.id} ?selected=${t.id === tpl.id}>${t.name}</option>`)}
                </select>`
              : html`<strong>${tpl.name}</strong>`}
          </div>
        </div>`
      : nothing;

    if (selNode && nodeTpl && nodeItem?.type === "hook") {
      const draft = this.hookDraft ?? hookToFormDraft(nodeItem);
      return html`<div class="nh-stack">
        ${tplHeader}
        ${renderHookInspector({
          tpl: nodeTpl,
          index: selNode.index,
          hookDraft: draft,
          busy: this.busy,
          onChange: (patch) => { this.hookDraft = { ...(this.hookDraft ?? draft), ...patch }; },
          onSave: () => void this._saveHook(nodeTpl.id, selNode.index),
          onRemove: () => void this._removeChainItem(nodeTpl.id, selNode.index),
        })}
      </div>`;
    }

    if (selNode && nodeTpl && nodeItem?.type === "template") {
      return html`<div class="nh-stack">
        ${tplHeader}
        ${renderSubchainInspector({
          tpl: nodeTpl,
          item: nodeItem,
          index: selNode.index,
          templates: tpls,
          busy: this.busy,
          onOpenSubtemplate: (subId) => {
            this.selectedTplId = subId;
            this.selectedChainNode = null;
            this.hookDraft = null;
            const sub = tpls.find((x) => x.id === subId);
            const firstLeg = sub ? getChainItems(sub).find((x) => x.type === "leg") : undefined;
            if (firstLeg && firstLeg.type === "leg") this.selectedLegId = firstLeg.leg_id;
          },
          onRemove: () => void this._removeChainItem(nodeTpl.id, selNode.index),
        })}
      </div>`;
    }

    if (!leg) {
      return html`<div class="nh-stack">
        ${tplHeader}
        <nh-empty-state heading="Chọn 1 Leg" description="Bấm vào thẻ leg trên canvas để chỉnh cổng và kịch bản lỗi."></nh-empty-state>
      </div>`;
    }
    const cardSt = this._legCardStatus(leg);
    const maxCtx = Number(leg.max_context || 200000);
    const allowCtx = Number(leg.allow_context_up_to ?? maxCtx);
    const maxOut = Number(leg.max_output || 8192);
    const allowOut = Number(leg.allow_output_up_to ?? maxOut);
    const pTurn = this.providersTurnMap[leg.provider_id];
    const hasLegTurn = leg.allow_requests_per_turn != null || (leg.max_requests_per_turn ?? 0) > 0;
    const effScope: TurnLimitScope = hasLegTurn
      ? (leg.turn_limit_scope === "session" ? "session" : "turn")
      : (pTurn?.scope === "session" ? "session" : "turn");
    const scopeLabel = effScope === "session" ? "Theo phiên" : "Theo lượt prompt";
    const legTurnTxt = leg.allow_requests_per_turn != null
      ? `≤ ${leg.allow_requests_per_turn}/${leg.max_requests_per_turn ?? leg.allow_requests_per_turn} ${effScope === "session" ? "phiên" : "lượt"} · ${scopeLabel}`
      : (pTurn?.allow != null
          ? `theo Provider (≤ ${pTurn.allow}/${pTurn.max ?? pTurn.allow} ${effScope === "session" ? "phiên" : "lượt"} · ${scopeLabel})`
          : "Không giới hạn");
    const clientGaps: string[] = [];
    if (tpl) {
      for (const rt of ["VISION", "IMAGE", "VIDEO"] as const) {
        const capOk = leg.catalog_capabilities?.[rt]?.supported !== false
          && leg.capabilities?.[rt]?.supported !== false
          && leg.capabilities?.[rt]?.mode === "allow";
        if (!capOk) continue;
        const missing = this.clients.filter((c) => !c.is_internal && c.enabled !== false && c.assignments?.TEXT_TOOL === tpl.id && !c.assignments?.[rt]);
        if (missing.length > 0) clientGaps.push(`${rt} chưa nối cho ${missing.map((m) => m.name).join(", ")}`);
      }
    }
    const tplLegItem = tpl
      ? getChainItems(tpl).find((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg" && it.leg_id === leg.id)
      : undefined;
    const chainLegEnabled = tplLegItem ? tplLegItem.enabled !== false : true;
    const effLegEnabled = leg.enabled && chainLegEnabled;
    const inspStatusLabel = !leg.enabled ? "Tắt toàn hệ thống" : !chainLegEnabled ? "Tắt trên dây này" : "Đang bật";
    return html`<div class="nh-stack">
      ${tplHeader}
      <div class="nh-between" style="align-items:flex-start;">
        <div>
          <div class="nh-row-wrap" style="gap:0.375rem;">
            <strong>${leg.name || leg.id}</strong>
            <nh-badge size="xs" variant="neutral" label=${leg.id}></nh-badge>
          </div>
          <div class="nh-kpi-sub">${this.providersMap[leg.provider_id] || leg.provider_id} · ${leg.model_id}</div>
        </div>
        <nh-badge size="sm" variant=${effLegEnabled ? "success" : "neutral"} dot label=${inspStatusLabel}></nh-badge>
      </div>
      ${cardSt.status === "gate-blocked"
        ? html`<nh-note-box variant="warning" heading="Leg đang bị cổng chặn" message=${`${cardSt.gateReason}. Kiểm tra lại ở tab Providers.`}></nh-note-box>`
        : nothing}
      ${(() => {
        const nowSec = Date.now() / 1000;
        const blockedCreds = (leg.credentials ?? []).filter((c) => {
          if (!c.id) return false;
          const st = (c.status || "active").toLowerCase();
          if (st === "active") return false;
          if (st === "cooldown" && typeof c.cooldown_until === "number" && c.cooldown_until > 0 && c.cooldown_until <= nowSec) {
            return false;
          }
          return true;
        });
        if (blockedCreds.length === 0) return nothing;
        return html`<div class="nh-inspector-bounds" data-inspector-blocked-keys=${leg.id}>
          <div class="nh-stack" style="gap:0.375rem;">
            <span class="nh-kpi-sub" style="font-weight:600;color:var(--error-strong);">Key đang bị khóa / tạm ngưng (${blockedCreds.length})</span>
            ${blockedCreds.map((c) => {
              const st = (c.status || "dead").toLowerCase();
              const stLabel = st === "dead" ? "Dead" : st === "cooldown" ? "Cooldown" : st === "disabled" ? "Đã tắt" : st === "reauth_required" ? "Cần đăng nhập lại" : (c.status || st);
              const errTxt = (c.last_error || "").trim();
              const shortErr = errTxt.length > 110 ? `${errTxt.slice(0, 110)}…` : errTxt;
              return html`<div class="nh-stack" style="gap:0.25rem;padding:0.375rem 0.5rem;border:1px solid var(--border);border-radius:var(--radius-control);background:var(--surface);">
                <div class="nh-between">
                  <div class="nh-row-wrap" style="gap:0.375rem;">
                    <span style="font-size:0.75rem;font-weight:600;">${c.label || c.masked_value || c.id}</span>
                    <nh-badge size="xs" variant=${st === "dead" ? "error" : st === "disabled" ? "neutral" : "warning"} dot label=${stLabel}></nh-badge>
                  </div>
                  <nh-button size="sm" variant="primary" label="Kích hoạt lại" ?disabled=${this.busy} @nh-click=${() => void this._reactivateCred(c.id!)}></nh-button>
                </div>
                ${shortErr ? html`<span class="nh-key-item__error">${shortErr}</span>` : nothing}
              </div>`;
            })}
          </div>
        </div>`;
      })()}
      ${clientGaps.length > 0
        ? html`<nh-note-box variant="info" heading="Mở ở Leg nhưng chưa nối ở Clients" message=${`${clientGaps.join(" · ")} — request loại này sẽ bị trả 422 tới khi nối ở tab Clients.`}></nh-note-box>`
        : nothing}
      ${tpl && tplLegItem
        ? html`<nh-form-field
            kind="switch"
            label=${`Bật leg trên dây "${tpl.name}"`}
            hint=${!leg.enabled ? "Leg đang tắt toàn hệ thống — bật công tắc bên dưới trước." : "Tắt để tạm bỏ qua leg trên dây này mà không cần gỡ ra."}
            .checked=${effLegEnabled}
            ?disabled=${!leg.enabled}
            @nh-change=${(e: CustomEvent) => void this._setChainLegEnabled(tpl.id, leg.id, Boolean(e.detail.checked))}
          ></nh-form-field>`
        : nothing}
      <nh-form-field kind="switch" label="Cho phép tham gia định tuyến" hint="Áp dụng toàn hệ thống cho mọi dây dùng leg này." .checked=${leg.enabled} @nh-change=${(e: CustomEvent) => void this._setLegAttr(leg.id, "enabled", e.detail.checked)}></nh-form-field>
      <div class="nh-stack">
        <span class="nh-kpi-sub" style="font-weight:600;">Cổng năng lực (AND Gate)</span>
        ${CAP_KEYS.map((k) => {
          const meta = LEG_CAP_META[k];
          const catSup = leg.catalog_capabilities?.[k]?.supported !== false;
          const legSup = leg.capabilities?.[k]?.supported !== false;
          const unsupported = !catSup || !legSup;
          const allowed = !unsupported && leg.capabilities?.[k]?.mode !== "block";
          return html`<div class="nh-cap-gate-row nh-cap-gate-row--compact">
            <div class="nh-cap-gate-row__info nh-cap-gate-row__info--inline">
              <span class="nh-cap-gate-row__name">${meta.name}</span>
              <span class="nh-cap-gate-row__desc">${meta.desc}</span>
            </div>
            <nh-segmented
              size="sm"
              variant="allow-block"
              label=${`Cổng ${meta.name} (${meta.desc})`}
              hint=${unsupported ? "catalog không hỗ trợ" : ""}
              .value=${allowed ? "allow" : "block"}
              ?disabled=${unsupported}
              @nh-change=${(e: CustomEvent) => void this._setLegAttr(leg.id, k, e.detail.value)}
            ></nh-segmented>
          </div>`;
        })}
      </div>
      <div class="nh-inspector-bounds">
        <div class="nh-between">
          <span class="nh-kpi-sub">Context ≤ <strong>${formatTokens(allowCtx)}</strong>/${formatTokens(maxCtx)} · Output ≤ <strong>${formatTokens(allowOut)}</strong>/${formatTokens(maxOut)} · Giới hạn: <strong>${legTurnTxt}</strong></span>
          <button type="button" class="nh-link-btn" @click=${() => navigateTo({ tab: "providers" })}>Sửa ở Providers →</button>
        </div>
      </div>
      <div class="nh-row-wrap" style="gap:0.5rem;">
        <nh-button size="sm" variant="secondary" label="Cấu hình kịch bản lỗi 7 lớp…" .icon=${icons.sliders(13)} @nh-click=${() => { this.scriptDlgOpen = true; }}></nh-button>
        <nh-button size="sm" variant="ghost" label="Xem Logs leg này →" @nh-click=${() => navigateTo({ tab: "logs", legId: leg.id, logFilter: { leg_id: leg.id } })}></nh-button>
      </div>
    </div>`;
  }

  private _isLegTurnLimitEligible(leg: StudioLeg | undefined): boolean {
    return Boolean(
      leg && (
        (leg.max_requests_per_turn ?? 0) > 0 ||
        (this.providersTurnMap[leg.provider_id]?.max ?? 0) > 0 ||
        leg.credentials?.some((c) => (c.max_requests_per_turn ?? 0) > 0)
      ),
    );
  }

  render() {
    const tpls = this._templates();
    const selLeg = this._effectiveLeg(this.selectedLegId);
    const turnLimitEligible = this._isLegTurnLimitEligible(selLeg);
    const otherLegs = this.legs
      .filter((l) => l.id !== selLeg?.id)
      .map((l) => {
        const eff = this._effectiveLeg(l.id) ?? l;
        return {
          legId: eff.id,
          label: `${this.providersMap[eff.provider_id] || eff.provider_id} · ${eff.name || eff.model_id}`,
          providerId: eff.provider_id,
          preset: eff.error_script_preset || "standard",
          script: eff.error_script || {},
          turnLimitEligible: this._isLegTurnLimitEligible(eff),
        };
      });

    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Routing Studio</h1>
          <p class="nh-page-subtitle">Phiên bản v${this.version} · Kéo thẻ để sắp xếp thứ tự fallback hoặc sửa cổng trực tiếp</p>
        </div>
        <div class="nh-toolbar">
          <nh-button size="sm" variant="secondary" label="Mô phỏng" .icon=${icons.play(13)} @nh-click=${() => { this.simResult = null; this._showDlg("studio-sim-dlg"); }}></nh-button>
          <nh-button size="sm" variant="secondary-danger" label="Hoàn tác" .icon=${icons.undo(13)} @nh-click=${() => void this._undo()}></nh-button>
        </div>
      </div>

      ${this.draft && this.draft.changes_count > 0
        ? html`<nh-process-bar
            variant="draft"
            label=${`Có ${this.draft.changes_count} thay đổi chưa áp dụng`}
            summary=${this.draft.summary_lines.slice(0, 2).join(" · ")}
            .actions=${html`
              <nh-button size="sm" variant="secondary" label="Xem thay đổi" @nh-click=${() => this._showDlg("studio-diff-dlg")}></nh-button>
              <nh-button size="sm" variant="secondary-danger" label="Hủy thay đổi" @nh-click=${() => void this._discardDraft()}></nh-button>
              <nh-button size="sm" variant="primary" label="Áp dụng" ?loading=${this.busy} @nh-click=${() => void this._commit()}></nh-button>
            `}
          ></nh-process-bar>`
        : nothing}

      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      <div class="nh-grid-main-side">
        <div class="nh-stack">
          ${this.loading && tpls.length === 0
            ? html`<nh-loading variant="skeleton" preset="table-row" rows="3"></nh-loading>`
            : tpls.map((tpl) => {
            const chainItems = getChainItems(tpl);
            const directLegItems = chainItems.filter((it): it is Extract<ChainItem, { type: "leg" }> => it.type === "leg");
            const directLegIds = new Set(directLegItems.map((it) => it.leg_id));
            const disabledLegCount = directLegItems.filter((it) => it.enabled === false).length;
            const availLegs = this.legs.filter((l) => !directLegIds.has(l.id));
            const availSubchains = tpls.filter((t2) => !wouldSubchainCreateCycle(tpls, tpl.id, t2.id));
            const hookCount = chainItems.filter((it) => it.type === "hook").length;
            const subCount = chainItems.filter((it) => it.type === "template").length;
            const metaParts = [disabledLegCount > 0 ? `${directLegIds.size} leg (${disabledLegCount} tắt)` : `${directLegIds.size} leg`];
            if (hookCount > 0) metaParts.push(`${hookCount} hook`);
            if (subCount > 0) metaParts.push(`${subCount} dây con`);

            return html`<nh-collapsible
              variant="lane"
              open
              heading=${`Template: ${tpl.name}`}
              summary-meta=${metaParts.join(" · ")}
              .actions=${html`
                <nh-popover mode="dropdown" trigger-label="+ Thêm leg" trigger-size="sm" searchable .items=${availLegs.map((l) => ({ id: l.id, label: l.name ? `${l.name} (${l.id})` : l.id, description: `${this.providersMap[l.provider_id] || ""} · ${l.model_id}` }))} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addLeg(tpl.id, e.detail.id)}></nh-popover>
                <nh-popover mode="dropdown" trigger-label="+ Hook" trigger-size="sm" .items=${HOOK_ADD_ITEMS} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addHook(tpl.id, e.detail.id)}></nh-popover>
                <nh-popover mode="dropdown" trigger-label="+ Dây con" trigger-size="sm" searchable ?disabled=${availSubchains.length === 0} .items=${availSubchains.map((t2) => ({ id: t2.id, label: t2.name, description: `${expandTemplateLegIds(t2.id, tpls).length} leg` }))} @nh-popover-select=${(e: CustomEvent<{ id: string }>) => void this._addSubchain(tpl.id, e.detail.id)}></nh-popover>
                <nh-button size="sm" variant="ghost" label="Nhân bản" @nh-click=${() => { this.cloneSourceId = tpl.id; this.createName = `${tpl.name} (bản sao)`; this._showDlg("studio-create-tpl-dlg"); }}></nh-button>
                <nh-button size="sm" variant="ghost" label="Đổi tên" @nh-click=${() => { this.renameTplId = tpl.id; this.renameName = tpl.name; this._showDlg("studio-rename-tpl-dlg"); }}></nh-button>
                <nh-button size="sm" variant="ghost" label="Xóa" ?disabled=${tpls.length <= 1} @nh-click=${() => { this.deleteTplId = tpl.id; this.deleteTplName = tpl.name; this._showDlg("studio-del-tpl-dlg"); }}></nh-button>
              `}
              .body=${html`<div
                class="nh-studio-chain"
                @click=${() => { this.selectedTplId = tpl.id; }}
                @pointerdown=${(e: PointerEvent) => {
                  this._dragCleanup?.();
                  this._dragCleanup = handleChainItemPointerDown(e, e.currentTarget as HTMLElement, (fromIdx, toIdx) => void this._moveChainItem(tpl.id, fromIdx, toIdx));
                }}
              >
                ${chainItems.length === 0
                  ? html`<nh-empty-state heading="Dây rỗng" description="Thêm ít nhất 1 leg, hook hoặc dây con để phục vụ route."></nh-empty-state>`
                  : chainItems.map((item, idx) => {
                      const arrow = idx > 0 ? html`<span class="nh-studio-arrow" aria-hidden="true">${icons.arrowRight(15)}</span>` : nothing;
                      const isNodeSelected = this.selectedChainNode?.tplId === tpl.id && this.selectedChainNode.index === idx;
                      if (item.type === "hook") {
                        return html`<div class="nh-studio-chain-item">
                          ${arrow}
                          ${renderHookChainNode({
                            item,
                            idx,
                            total: chainItems.length,
                            selected: isNodeSelected,
                            onSelect: () => {
                              this.selectedTplId = tpl.id;
                              this.selectedChainNode = { tplId: tpl.id, index: idx };
                              this.hookDraft = hookToFormDraft(item);
                            },
                            onMove: (delta) => void this._moveChainItem(tpl.id, idx, idx + delta),
                            onRemove: () => void this._removeChainItem(tpl.id, idx),
                          })}
                        </div>`;
                      }
                      if (item.type === "template") {
                        return html`<div class="nh-studio-chain-item">
                          ${arrow}
                          ${renderSubchainNode({
                            item,
                            templates: tpls,
                            idx,
                            total: chainItems.length,
                            selected: isNodeSelected,
                            onSelect: () => {
                              this.selectedTplId = tpl.id;
                              this.selectedChainNode = { tplId: tpl.id, index: idx };
                              this.hookDraft = null;
                            },
                            onMove: (delta) => void this._moveChainItem(tpl.id, idx, idx + delta),
                            onRemove: () => void this._removeChainItem(tpl.id, idx),
                          })}
                        </div>`;
                      }
                      const leg = this._effectiveLeg(item.leg_id);
                      if (!leg) return nothing;
                      const itemEnabled = item.enabled !== false;
                      const caps: NhLegCapChip[] = CAP_KEYS.map((k) => ({
                        key: k,
                        allowed: leg.catalog_capabilities?.[k]?.supported !== false
                          && leg.capabilities?.[k]?.supported !== false
                          && leg.capabilities?.[k]?.mode !== "block",
                      }));
                      const cardSt = this._legCardStatus(leg);
                      const isCardSelected = !this.selectedChainNode
                        && this.selectedLegId === leg.id
                        && (!this.selectedTplId || this.selectedTplId === tpl.id
                          || !tpls.some((t2) => t2.id === this.selectedTplId && getChainItems(t2).some((x) => x.type === "leg" && x.leg_id === leg.id)));
                      return html`<div class="nh-studio-chain-item">
                        ${arrow}
                        <nh-leg-card
                          leg-id=${leg.id}
                          name=${leg.name}
                          provider-name=${this.providersMap[leg.provider_id] || leg.provider_id}
                          model-id=${leg.model_id}
                          key-count=${leg.credentials?.length ?? 0}
                          .capabilities=${caps}
                          status=${cardSt.status}
                          gate-reason=${cardSt.gateReason}
                          ?chain-disabled=${leg.enabled && !itemEnabled}
                          ?toggle-disabled=${!leg.enabled}
                          toggle-title=${!leg.enabled ? "Leg đang tắt toàn hệ thống — bật lại trong Inspector" : (itemEnabled ? "Tạm tắt leg trên dây này" : "Bật lại leg trên dây này")}
                          paused-reason=${!leg.enabled ? "đã tắt toàn hệ thống — bật ở Inspector" : (!itemEnabled ? "đã tắt trên dây này — bị bỏ qua" : "")}
                          ?selected=${isCardSelected}
                          ?draft-new=${(tpl.new_leg_ids || []).includes(leg.id)}
                          draggable
                          ?can-move-prev=${idx > 0}
                          ?can-move-next=${idx < chainItems.length - 1}
                          @nh-leg-select=${() => { this.selectedLegId = leg.id; this.selectedTplId = tpl.id; this.selectedChainNode = null; this.hookDraft = null; }}
                          @nh-leg-move=${(e: CustomEvent<{ direction: "prev" | "next" }>) => void this._moveChainItem(tpl.id, idx, idx + (e.detail.direction === "prev" ? -1 : 1))}
                          @nh-leg-toggle=${(e: CustomEvent<{ enabled?: boolean }>) => void this._setChainLegEnabled(tpl.id, leg.id, e.detail?.enabled)}
                          @nh-leg-remove=${() => void this._removeLeg(tpl.id, leg.id)}
                        ></nh-leg-card>
                      </div>`;
                    })}
              </div>`}
            ></nh-collapsible>`;
          })}
          ${!this.loading || tpls.length > 0
            ? html`<div class="nh-studio-add-lane">
                <nh-button variant="primary" size="sm" label="Template mới" .icon=${icons.plus(14)} @nh-click=${() => {
                  this.cloneSourceId = "";
                  this.createName = "";
                  this._showDlg("studio-create-tpl-dlg");
                }}></nh-button>
              </div>`
            : nothing}
        </div>

        <aside class="nh-card nh-studio-inspector" aria-label="Inspector thuộc tính Leg">
          <h2 class="nh-card__title">Inspector</h2>
          ${this._renderInspector()}
        </aside>
      </div>

      <nh-error-script-dialog
        ?open=${this.scriptDlgOpen}
        leg-id=${selLeg?.id || ""}
        provider-id=${selLeg?.provider_id || ""}
        provider-label=${selLeg ? (this.providersMap[selLeg.provider_id] || "") : ""}
        model-id=${selLeg?.model_id || ""}
        key-count=${selLeg?.credentials?.length ?? 0}
        ?turn-limit-eligible=${turnLimitEligible}
        .preset=${selLeg?.error_script_preset || "standard"}
        .script=${selLeg?.error_script || {}}
        .otherLegs=${otherLegs}
        @nh-close=${() => { this.scriptDlgOpen = false; }}
        @nh-save-script=${(e: CustomEvent<{ legId: string; preset: ErrorPresetKey; script: NhErrorScriptMap; targetLegIds?: string[] }>) => {
          this.scriptDlgOpen = false;
          const targets = [e.detail.legId, ...(e.detail.targetLegIds ?? []).filter((id) => id && id !== e.detail.legId)];
          void (async () => {
            for (const tid of targets) {
              await applyDraftOpWithState(
                "set_error_script",
                { leg_id: tid, preset: e.detail.preset, rules: e.detail.script },
                (prev, res) => {
                  const cur = (prev.leg_overrides[tid] ??= { base_entity_revision: 1, fields: {} });
                  cur.fields.error_script_preset = (res.error_script_preset as ErrorPresetKey | undefined) ?? e.detail.preset;
                  cur.fields.error_script = (res.error_script as NhErrorScriptMap | undefined) ?? e.detail.script;
                  return prev;
                },
                this.version,
              );
            }
            if (targets.length > 1) {
              pushToast({ variant: "success", title: `Đã lưu kịch bản lỗi cho ${targets.length} Leg vào bản nháp` });
            }
          })().catch((err) => {
            pushToast({ variant: "error", title: "Lưu kịch bản lỗi thất bại", description: err instanceof Error ? err.message : String(err) });
          });
        }}
      ></nh-error-script-dialog>

      ${renderStudioDialogs({
        createName: this.createName,
        cloneSourceId: this.cloneSourceId,
        renameName: this.renameName,
        deleteTplName: this.deleteTplName,
        draft: this.draft,
        clients: this.clients,
        simClient: this.simClient,
        simType: this.simType,
        simHasTool: this.simHasTool,
        simMaxContext: this.simMaxContext,
        simMaxOutput: this.simMaxOutput,
        simTurnRequests: this.simTurnRequests,
        simTurnLimitScope: this.simTurnLimitScope,
        simResult: this.simResult,
        busy: this.busy,
        onCreateName: (v) => { this.createName = v; },
        onCreateSubmit: () => void this._submitCreateOrClone(),
        onCreateClose: () => this.querySelector<NhDialog>("#studio-create-tpl-dlg")?.close(),
        onRenameInput: (v) => { this.renameName = v; },
        onRenameSubmit: () => void this._submitRename(),
        onRenameClose: () => this.querySelector<NhDialog>("#studio-rename-tpl-dlg")?.close(),
        onDeleteTplConfirm: () => void this._submitDeleteTpl(),
        onDeleteTplCancel: () => this.querySelector<NhDialog>("#studio-del-tpl-dlg")?.close(),
        onDiffClose: () => this.querySelector<NhDialog>("#studio-diff-dlg")?.close(),
        onCommitFromDiff: () => void this._commit(),
        onSimClient: (v) => { this.simClient = v; },
        onSimType: (v) => { this.simType = v; },
        onSimHasTool: (v) => { this.simHasTool = v; },
        onSimMaxContext: (v) => { this.simMaxContext = v; },
        onSimMaxOutput: (v) => { this.simMaxOutput = v; },
        onSimTurnRequests: (v) => { this.simTurnRequests = v; },
        onSimTurnLimitScope: (v) => { this.simTurnLimitScope = v; },
        onSimRun: () => void this._runSim(),
        onSimClose: () => this.querySelector<NhDialog>("#studio-sim-dlg")?.close(),
      })}
    </div>`;
  }

  private async _submitCreateOrClone(): Promise<void> {
    this.busy = true;
    try {
      const tool = this.cloneSourceId ? "clone_template" : "create_template";
      const args = this.cloneSourceId ? { from_template: this.cloneSourceId, name: this.createName.trim() } : { name: this.createName.trim() };
      await applyDraftOpWithState(tool, args, (prev, res) => {
        const tplObj = res.template as { id?: string; items?: ChainItem[] } | undefined;
        const id = String(tplObj?.id ?? res.template_id ?? `tpl-${Date.now()}`);
        const src = this.cloneSourceId ? prev.templates.find((t) => t.id === this.cloneSourceId) : undefined;
        const clonedItems = Array.isArray(tplObj?.items)
          ? structuredClone(tplObj.items)
          : (src ? structuredClone(getChainItems(src)) : []);
        const legIds = extractLegIds(clonedItems);
        prev.templates = [
          { id, name: this.createName.trim(), sort_order: 0, leg_ids: legIds, items: clonedItems },
          ...prev.templates,
        ].map((x, i) => ({ ...x, sort_order: i }));
        return prev;
      }, this.version);
      this.querySelector<NhDialog>("#studio-create-tpl-dlg")?.close();
    } catch (err) {
      pushToast({ variant: "error", title: "Thao tác template thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _submitRename(): Promise<void> {
    this.busy = true;
    try {
      await applyDraftOpWithState("rename_template", { template_id: this.renameTplId, name: this.renameName.trim() }, (prev) => {
        const t = prev.templates.find((x) => x.id === this.renameTplId);
        if (t) t.name = this.renameName.trim();
        return prev;
      }, this.version);
      this.querySelector<NhDialog>("#studio-rename-tpl-dlg")?.close();
    } catch (err) {
      pushToast({ variant: "error", title: "Đổi tên template thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _submitDeleteTpl(): Promise<void> {
    if (!this.deleteTplId) return;
    this.busy = true;
    try {
      await applyDraftOpWithState("delete_template", { template_id: this.deleteTplId }, (p) => {
        p.templates = p.templates.filter((x) => x.id !== this.deleteTplId);
        return p;
      }, this.version);
      if (this.selectedChainNode?.tplId === this.deleteTplId) {
        this.selectedChainNode = null;
        this.hookDraft = null;
      }
      if (this.selectedTplId === this.deleteTplId) {
        this.selectedTplId = "";
      }
      this.querySelector<NhDialog>("#studio-del-tpl-dlg")?.close();
      pushToast({ variant: "success", title: `Đã xóa Template "${this.deleteTplName}"` });
    } catch (err) {
      pushToast({ variant: "error", title: "Xóa template thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private async _runSim(): Promise<void> {
    const parseNonNegInt = (raw: string, label: string): number | undefined => {
      const t = raw.trim();
      if (!t) return undefined;
      const n = Number(t);
      if (!Number.isInteger(n) || n < 0) throw new Error(`${label} phải là số nguyên >= 0`);
      return n;
    };
    this.busy = true;
    try {
      const simTarget = this.simClient || this.clients[0]?.name || "";
      const body: Record<string, unknown> = {
        ...(simTarget ? { client: simTarget } : { template_id: this._templates()[0]?.id }),
        request_type: this.simType,
        has_tool: this.simType === "TEXT_TOOL" ? this.simHasTool : false,
      };
      const ctxTok = parseNonNegInt(this.simMaxContext, "Context ước lượng");
      if (ctxTok !== undefined) body.estimated_context_tokens = ctxTok;
      const maxOut = parseNonNegInt(this.simMaxOutput, "Max output");
      if (maxOut !== undefined) body.requested_max_output = maxOut;
      const turnReq = parseNonNegInt(this.simTurnRequests, "Số lượt đã gọi");
      if (turnReq !== undefined) body.turn_request_count = turnReq;
      body.turn_limit_scope = this.simTurnLimitScope;

      const d = await ensureActiveDraft(this.version);
      try {
        this.simResult = await apiPost<Record<string, unknown>>(
          `/api/routing/drafts/${encodeURIComponent(d.draft_id)}/simulate`,
          body,
        );
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setActiveDraft(null);
          const fresh = await ensureActiveDraft(this.version);
          this.simResult = await apiPost<Record<string, unknown>>(
            `/api/routing/drafts/${encodeURIComponent(fresh.draft_id)}/simulate`,
            body,
          );
        } else {
          throw err;
        }
      }
    } catch (err) {
      pushToast({ variant: "error", title: "Mô phỏng thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }
}
