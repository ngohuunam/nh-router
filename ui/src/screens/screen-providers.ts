import { LitElement, html, nothing, type PropertyValues } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { apiDelete, apiGet, apiPatch, apiPost } from "../api/client";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/collapsible";
import type { NhDialog } from "../components/common/dialog";
import "../components/common/empty-state";
import "../components/common/form-field";
import "../components/common/loading";
import "../components/common/quick-filter";
import "../components/providers/external-link";
import "../components/providers/masked-secret";
import { writeClipboardText } from "../components/providers/masked-secret/nh-masked-secret.helpers";
import "../components/providers/oauth-row";
import "../components/providers/quota-bar";
import { formatTokens, formatVnd } from "../lib/format-vi";
import { icons } from "../lib/icons";
import { getProtocolDisplayInfo, previewProviderUrls } from "../lib/provider-protocol";
import { createReadyLatch, readScreenCache, writeScreenCache } from "../lib/screen-cache";
import { navigateTo, pushToast } from "../lib/toast-bus";
import { patchUserUiState, readUserUiState } from "../lib/ui-state";
import { getNewLegErrorScript } from "../lib/error-script-library";
import { handleKeyItemPointerDown } from "./screen-studio-drag";
import { PRESET_SCRIPTS, cloneErrorScript, type ErrorPresetKey, type NhErrorScriptMap } from "../components/studio/error-script-dialog";
import {
  LEG_CAP_KEYS,
  formatExtraHeadersText,
  formatPromptRulesText,
  parseExtraHeadersText,
  parsePromptRulesText,
  renderProviderDialogs,
  syncTurnLimitPair,
  type LegCapKey,
  type LegCapsMap,
  type LegFieldKey,
  type LegFormState,
  type ProviderFieldKey,
  type ProviderFormState,
  type TriBoolChoice,
  type TurnLimitScope,
  type UaMode,
} from "./screen-providers-dialogs";

interface ProviderItem {
  id: string;
  name: string;
  prefix: string;
  base_url: string;
  protocol: string;
  auth_mode: string;
  billing_mode: string;
  status: string;
  topup_url?: string;
  manage_url?: string;
  plan_name?: string;
  quota_unit?: string;
  quota_limit?: number;
  quota_used_api?: number | null;
  reset_day?: number;
  last_balance_vnd?: number | null;
  last_ping_ms?: number | null;
  last_ping_status?: string;
  max_requests_per_turn?: number | null;
  allow_requests_per_turn?: number | null;
  turn_limit_scope?: TurnLimitScope;
  turn_limit_error_patterns?: string[];
  protocol_capabilities?: Record<string, unknown>;
  extra?: Record<string, unknown>;
}

interface CredItem {
  id: string;
  cred_type: "api_key" | "oauth";
  label: string;
  masked_value: string;
  key_fingerprint?: string;
  oauth_email?: string;
  status: string;
  sort_order?: number;
  last_error?: string;
  cooldown_until?: number | null;
  max_requests_per_turn?: number | null;
  allow_requests_per_turn?: number | null;
  turn_limit_scope?: TurnLimitScope;
  oauth_meta?: { provider?: string; account_id?: string; plan_type?: string };
}

interface LegItem {
  id: string;
  provider_id: string;
  name: string;
  model_id: string;
  enabled: boolean;
  max_context: number;
  allow_context_up_to?: number;
  max_output?: number;
  allow_output_up_to?: number;
  max_requests_per_turn?: number | null;
  allow_requests_per_turn?: number | null;
  turn_limit_scope?: TurnLimitScope;
  capabilities?: Record<string, { supported?: boolean; mode?: string }>;
  catalog_capabilities?: Record<string, { supported?: boolean; mode?: string }>;
  protocol_capabilities?: Record<string, unknown>;
  antigravity_config?: Record<string, unknown>;
  credentials?: CredItem[];
  error_script_preset?: ErrorPresetKey;
  error_script?: NhErrorScriptMap;
}

function readReasoningWithToolsChoice(raw?: Record<string, unknown>): TriBoolChoice {
  const val = raw?.supports_chat_tools_with_reasoning;
  if (val === true) return "true";
  if (val === false) return "false";
  return "";
}

function buildProtocolCaps(raw: Record<string, unknown>, choice: TriBoolChoice): Record<string, unknown> {
  const next: Record<string, unknown> = { ...raw };
  if (choice === "true") next.supports_chat_tools_with_reasoning = true;
  else if (choice === "false") next.supports_chat_tools_with_reasoning = false;
  else delete next.supports_chat_tools_with_reasoning;
  return next;
}

export function defaultLegCaps(
  raw?: Record<string, { supported?: boolean; mode?: string }>,
  rawCatCaps?: Record<string, { supported?: boolean; mode?: string }>,
): LegCapsMap {
  const out = {} as LegCapsMap;
  for (const k of LEG_CAP_KEYS) {
    const defMode = k === "TEXT" || k === "TOOL" ? "allow" : "block";
    const curMode = raw?.[k]?.mode;
    const catSup = rawCatCaps?.[k]?.supported;
    const legSup = raw?.[k]?.supported;
    const supported = catSup !== undefined ? catSup !== false : legSup !== false;
    out[k] = {
      supported,
      mode: supported && (curMode === "allow" || curMode === "block" ? curMode : defMode) === "allow" ? "allow" : "block",
    };
  }
  return out;
}

const EMPTY_PROV: ProviderFormState = {
  id: "",
  name: "",
  prefix: "",
  base_url: "",
  protocol: "anthropic",
  auth_mode: "api_key",
  billing_mode: "topup",
  status: "active",
  topup_url: "",
  manage_url: "",
  plan_name: "",
  quota_limit: "0",
  max_requests_per_turn: "",
  allow_requests_per_turn: "",
  turn_limit_scope: "turn",
  turn_limit_error_patterns: "",
  ua_mode: "passthrough",
  user_agent: "",
  extra_headers_text: "",
  prompt_rules_text: "",
  supports_chat_tools_with_reasoning: "",
  raw_extra: {},
  raw_protocol_capabilities: {},
};
const EMPTY_LEG: LegFormState = {
  id: "",
  provider_id: "",
  name: "",
  model_id: "",
  enabled: true,
  max_context: "200000",
  allow_context_up_to: "200000",
  max_output: "65536",
  allow_output_up_to: "65536",
  max_requests_per_turn: "",
  allow_requests_per_turn: "",
  turn_limit_scope: "turn",
  capabilities: defaultLegCaps(),
  supports_chat_tools_with_reasoning: "",
  raw_protocol_capabilities: {},
  error_script_preset: "standard",
  error_script: cloneErrorScript(PRESET_SCRIPTS.standard),
  antigravity_enabled: false,
  antigravity_alias: "",
  antigravity_display_name: "",
  antigravity_roles: "orchestrator,executor",
  raw_antigravity_config: {},
  copy_keys_from_leg_id: "",
  copy_provider_keys: false,
};

@customElement("nh-screen-providers")
export class NhScreenProviders extends LitElement {
  @property({ type: Number }) refreshTick = 0;

  @state() private providers: ProviderItem[] = [];
  @state() private legs: LegItem[] = [];
  @state() private loading = true;
  @state() private error = "";
  @state() private busy = false;
  @state() private query = "";
  @state() private billingFilter = "all";
  @state() private revealed: Record<string, string> = {};
  @state() private provForm: ProviderFormState = { ...EMPTY_PROV };
  @state() private provIsEdit = false;
  @state() private legForm: LegFormState = { ...EMPTY_LEG, capabilities: defaultLegCaps() };
  @state() private legIsEdit = false;
  @state() private legScriptDlgOpen = false;
  @state() private legCopyCredIds: string[] = [];
  @state() private probedModels: string[] = [];
  @state() private keyTargetLegId = "";
  @state() private keyEditCredId = "";
  @state() private keyLabel = "";
  @state() private keySecret = "";
  @state() private keyMaxTurns = "";
  @state() private keyAllowTurns = "";
  @state() private keyTurnLimitScope: TurnLimitScope = "turn";
  @state() private keyCopyFromId = "";
  @state() private keyStatus = "active";
  @state() private keyInitialStatus = "active";
  @state() private expandedProviders: Record<string, boolean> = {};
  @state() private expandedLegs: Record<string, boolean> = {};
  @state() private expiredCooldownIds: Record<string, boolean> = {};
  @state() private pendingDeleteCred: CredItem | null = null;

  private _loadSeq = 0;
  private _probeSeq = 0;
  private _ready = createReadyLatch();
  private _keyDragCleanup: (() => void) | null = null;

  get whenReady(): Promise<void> {
    return this._ready.promise;
  }

  private _onSse = (e: Event): void => {
    const det = (e as CustomEvent<{ ev?: string }>).detail;
    if (det?.ev === "snapshot_reloaded" || det?.ev === "routing_committed") void this._load(false);
  };

  private _hydrateFromUserState(): void {
    const saved = readUserUiState().providers;
    this.billingFilter = saved?.billingFilter || "all";
    this.expandedProviders = saved?.expandedProviders ? { ...saved.expandedProviders } : {};
    this.expandedLegs = saved?.expandedLegs ? { ...saved.expandedLegs } : {};
  }

  private _persistProviderUiState(): void {
    patchUserUiState({
      providers: {
        billingFilter: this.billingFilter,
        expandedProviders: this.expandedProviders,
        expandedLegs: this.expandedLegs,
      },
    });
  }

  private _onUserChanged = (): void => {
    this._hydrateFromUserState();
  };

  protected createRenderRoot() { return this; }

  connectedCallback() {
    super.connectedCallback();
    this._hydrateFromUserState();
    window.addEventListener("nh-sse-event", this._onSse);
    window.addEventListener("nh-user-changed", this._onUserChanged);
    const cached = readScreenCache<{ providers: ProviderItem[]; legs: LegItem[] }>(this, "providers:data");
    if (cached) {
      this.providers = cached.providers;
      this.legs = cached.legs;
      this.loading = false;
      this._ready.resolve();
      void this._load(false);
    } else {
      void this._load(true);
    }
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._loadSeq += 1;
    this._keyDragCleanup?.();
    this._keyDragCleanup = null;
    this._ready.resolve();
    window.removeEventListener("nh-sse-event", this._onSse);
    window.removeEventListener("nh-user-changed", this._onUserChanged);
    this.revealed = {};
  }

  protected updated(changed: PropertyValues<this>) {
    if (changed.has("refreshTick") && changed.get("refreshTick") !== undefined) void this._load(false);
  }

  private async _load(showSkeleton: boolean): Promise<void> {
    const seq = ++this._loadSeq;
    if (showSkeleton) this.loading = true;
    this.error = "";
    try {
      const cat = await apiGet<{ providers: ProviderItem[]; legs: LegItem[] }>("/api/routing/catalog");
      if (seq !== this._loadSeq) return;
      this.expiredCooldownIds = {};
      this.providers = cat.providers ?? [];
      this.legs = cat.legs ?? [];
      writeScreenCache(this, "providers:data", { providers: this.providers, legs: this.legs });
    } catch (err) {
      if (seq !== this._loadSeq) return;
      this.error = err instanceof Error ? err.message : String(err);
    } finally {
      if (seq === this._loadSeq) {
        this.loading = false;
        this._ready.resolve();
      }
    }
  }

  private _isProviderOpen(pId: string, hasBlockedKeys: boolean, hasSearch: boolean): boolean {
    return this.expandedProviders[pId] ?? (hasBlockedKeys || hasSearch);
  }

  private _isLegOpen(legId: string, hasBlockedKeys: boolean): boolean {
    return this.expandedLegs[legId] ?? hasBlockedKeys;
  }

  private _pinOpen(pId?: string, lId?: string): void {
    if (pId) this.expandedProviders = { ...this.expandedProviders, [pId]: true };
    if (lId) this.expandedLegs = { ...this.expandedLegs, [lId]: true };
    if (pId || lId) this._persistProviderUiState();
  }

  private _toggleProvider(pId: string, currentOpen: boolean): void {
    this.expandedProviders = { ...this.expandedProviders, [pId]: !currentOpen };
    this._persistProviderUiState();
  }

  private _setAllProvidersOpen(ids: string[], open: boolean): void {
    const next = { ...this.expandedProviders };
    for (const id of ids) next[id] = open;
    this.expandedProviders = next;
    this._persistProviderUiState();
  }

  private _showDlg(id: string): void {
    const dlg = this.querySelector<NhDialog>(`#${id}`);
    if (dlg) { if (dlg.hasUpdated) dlg.show(); else void dlg.updateComplete.then(() => dlg.show()); }
  }

  private _uniqueProviderCreds(providerId: string, excludeLegId = ""): Array<CredItem & { leg_id: string }> {
    const seen = new Set<string>();
    const out: Array<CredItem & { leg_id: string }> = [];
    for (const lg of this.legs) {
      if (lg.provider_id !== providerId || (excludeLegId && lg.id === excludeLegId)) continue;
      for (const c of lg.credentials ?? []) {
        const dedupKey = c.key_fingerprint || `${c.cred_type}:${c.label}:${c.masked_value}`;
        if (seen.has(dedupKey)) continue;
        seen.add(dedupKey);
        out.push({ ...c, leg_id: lg.id });
      }
    }
    return out;
  }

  private _clearRevealed(credId: string): void {
    if (!(credId in this.revealed)) return;
    const next = { ...this.revealed };
    delete next[credId];
    this.revealed = next;
  }

  private async _revealKey(credId: string): Promise<void> {
    try {
      const res = await apiPost<{ secret: string }>(`/api/keys/${encodeURIComponent(credId)}/reveal`, { confirmed: true });
      this.revealed = { ...this.revealed, [credId]: res.secret };
    } catch (err) {
      pushToast({ variant: "error", title: "Không mở khóa được key", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _copyKey(credId: string): Promise<void> {
    try {
      let secret = this.revealed[credId];
      if (!secret) {
        const res = await apiPost<{ secret: string }>(`/api/keys/${encodeURIComponent(credId)}/reveal`, { confirmed: true });
        secret = res.secret;
      }
      await writeClipboardText(secret);
      pushToast({ variant: "success", title: "Đã sao chép API Key" });
    } catch (err) {
      pushToast({ variant: "error", title: "Sao chép key thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _testKey(credId: string, pId?: string, lId?: string): Promise<void> {
    try {
      const res = await apiPost<{ ok?: boolean; reactivated?: boolean; error?: string; latency_ms?: number }>(`/api/keys/${encodeURIComponent(credId)}/test`, {});
      pushToast({
        variant: res.ok ? "success" : "warning",
        title: res.ok
          ? (res.reactivated ? "Key hoạt động bình thường (đã tự kích hoạt lại)" : "Key hoạt động bình thường")
          : `Kết quả probe: ${res.error || "cần kiểm tra"}`,
      });
      if (res.ok) {
        this._pinOpen(pId, lId);
        await this._load(false);
      }
    } catch (err) {
      pushToast({ variant: "error", title: "Test key thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private async _reactivateKey(credId: string, pId?: string, lId?: string): Promise<void> {
    this.busy = true;
    try {
      await apiPatch(`/api/keys/${encodeURIComponent(credId)}`, { status: "active" });
      this._pinOpen(pId, lId);
      pushToast({ variant: "success", title: "Đã kích hoạt lại API Key" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Kích hoạt lại Key thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.busy = false;
    }
  }

  private _replaceKey(legId: string, updated: CredItem): void {
    this.legs = this.legs.map((leg) => leg.id === legId
      ? { ...leg, credentials: (leg.credentials ?? []).map((cred) => cred.id === updated.id ? updated : cred) }
      : leg);
  }

  private async _toggleKey(cred: CredItem, pId: string, lId: string, active: boolean): Promise<void> {
    if (this.busy) return;
    const previous = { ...cred };
    this.busy = true;
    this._pinOpen(pId, lId);
    this._replaceKey(lId, { ...cred, status: active ? "active" : "disabled" });
    try {
      await apiPatch(`/api/keys/${encodeURIComponent(cred.id)}`, { status: active ? "active" : "disabled" });
      pushToast({
        variant: "success",
        title: active ? `Đã bật key ${cred.label}` : `Đã tắt key ${cred.label}`,
        description: active ? "Key sẽ được dùng lại theo thứ tự hiện tại." : "Key được giữ nguyên trong leg nhưng tạm ngừng tham gia gọi upstream.",
      });
    } catch (err) {
      this._replaceKey(lId, previous);
      pushToast({
        variant: "error",
        title: active ? "Bật key thất bại" : "Tắt key thất bại",
        description: err instanceof Error ? err.message : String(err),
      });
    } finally {
      await this._load(false);
      this.busy = false;
    }
  }

  private async _reorderKeys(
    legId: string,
    fromIndex: number,
    toIndex: number,
    kind: "up" | "down" | "drag",
  ): Promise<void> {
    if (this.busy) return;
    const leg = this.legs.find((item) => item.id === legId);
    const previous = leg?.credentials ?? [];
    if (fromIndex === toIndex || fromIndex < 0 || toIndex < 0 || fromIndex >= previous.length || toIndex >= previous.length) return;
    const next = [...previous];
    const [moved] = next.splice(fromIndex, 1);
    if (!moved) return;
    next.splice(toIndex, 0, moved);
    const credIds = next.map((cred) => cred.id);
    this.busy = true;
    this._pinOpen(leg?.provider_id, legId);
    this.legs = this.legs.map((item) => item.id === legId
      ? { ...item, credentials: next.map((cred, index) => ({ ...cred, sort_order: index })) }
      : item);
    try {
      const res = await apiPost<{ credentials?: CredItem[] }>(`/api/legs/${encodeURIComponent(legId)}/keys/reorder`, { cred_ids: credIds });
      if (res.credentials?.length) this.legs = this.legs.map((item) => item.id === legId ? { ...item, credentials: res.credentials } : item);
      const title = kind === "up" ? `Đã đưa key ${moved.label} lên` : kind === "down" ? `Đã đưa key ${moved.label} xuống` : `Đã đổi thứ tự gọi key`;
      pushToast({ variant: "success", title, description: `Thứ tự mới: ${credIds.map((id) => next.find((cred) => cred.id === id)?.label ?? id).join(" → ")}` });
    } catch (err) {
      this.legs = this.legs.map((item) => item.id === legId ? { ...item, credentials: previous } : item);
      pushToast({
        variant: "error",
        title: "Đổi thứ tự gọi key thất bại",
        description: err instanceof Error ? err.message : String(err),
      });
    } finally {
      await this._load(false);
      this.busy = false;
    }
  }

  private _onKeyHandlePointerDown = (event: PointerEvent): void => {
    if (this.busy) return;
    const target = event.target as HTMLElement | null;
    const list = target?.closest<HTMLElement>(".nh-key-list");
    const legId = list?.dataset.legId || "";
    if (!list || !legId) return;
    this._keyDragCleanup?.();
    this._keyDragCleanup = handleKeyItemPointerDown(event, list, (fromIndex, toIndex) => {
      this._keyDragCleanup = null;
      void this._reorderKeys(legId, fromIndex, toIndex, "drag");
    });
  };

  private _renderKeyToggle(cred: CredItem, pId: string, lId: string, effSt: string) {
    const active = effSt === "active";
    return html`<label class="nh-key-toggle" title=${active ? `Tắt key ${cred.label}` : `Bật key ${cred.label}`}>
      <input
        type="checkbox"
        role="switch"
        aria-label=${`Bật/tắt key ${cred.label}`}
        .checked=${active}
        ?disabled=${this.busy}
        @change=${(event: Event) => {
          const input = event.currentTarget as HTMLInputElement;
          void this._toggleKey(cred, pId, lId, input.checked);
        }}
      />
      <span class="nh-key-toggle__track" aria-hidden="true"><span class="nh-key-toggle__thumb"></span></span>
    </label>`;
  }

  private _renderKeyMoves(cred: CredItem, legId: string, index: number, total: number) {
    if (total < 2) return nothing;
    return html`
      <button type="button" class="nh-key-icon-btn" aria-label=${`Đưa key ${cred.label} lên`} title="Ưu tiên gọi trước"
        ?disabled=${this.busy || index === 0} @click=${() => void this._reorderKeys(legId, index, index - 1, "up")}>${icons.arrowUp(15)}</button>
      <button type="button" class="nh-key-icon-btn" aria-label=${`Đưa key ${cred.label} xuống`} title="Gọi sau key kế tiếp"
        ?disabled=${this.busy || index === total - 1} @click=${() => void this._reorderKeys(legId, index, index + 1, "down")}>${icons.arrowDown(15)}</button>`;
  }

  private _effectiveCredStatus(c: { id?: string; status?: string; cooldown_until?: number | null }): string {
    const st = (c.status || "active").toLowerCase();
    if (st === "cooldown") {
      if (c.id && this.expiredCooldownIds[c.id]) return "active";
      if (typeof c.cooldown_until === "number" && c.cooldown_until > 0 && c.cooldown_until <= Date.now() / 1000) {
        return "active";
      }
    }
    return st;
  }

  private _renderCredStatusBadge(c: CredItem, pId?: string, lId?: string) {
    const st = this._effectiveCredStatus(c);
    if (st === "active") return html`<nh-badge size="xs" variant="success" dot label="Active"></nh-badge>`;
    if (st === "cooldown") {
      const rem = c.cooldown_until ? Math.max(0, Math.ceil(c.cooldown_until - Date.now() / 1000)) : 0;
      return rem > 0
        ? html`<nh-badge size="xs" variant="warning" dot label="Cooldown" cooldown-seconds=${rem} active-label="Active" @nh-cooldown-end=${() => {
            this._pinOpen(pId, lId);
            if (c.id) this.expiredCooldownIds = { ...this.expiredCooldownIds, [c.id]: true };
          }}></nh-badge>`
        : html`<nh-badge size="xs" variant="warning" dot label="Cooldown"></nh-badge>`;
    }
    if (st === "dead") return html`<nh-badge size="xs" variant="error" dot label="Dead"></nh-badge>`;
    if (st === "disabled") return html`<nh-badge size="xs" variant="neutral" dot label="Đã tắt"></nh-badge>`;
    if (st === "reauth_required") return html`<nh-badge size="xs" variant="warning" dot label="Cần đăng nhập lại"></nh-badge>`;
    return html`<nh-badge size="xs" variant="neutral" dot label=${c.status}></nh-badge>`;
  }

  private async _probeProvider(pid: string): Promise<void> {
    const seq = ++this._probeSeq;
    this.probedModels = [];
    try {
      const res = await apiPost<{ ok?: boolean; models?: string[]; error?: string }>(`/api/providers/${encodeURIComponent(pid)}/probe`, {});
      if (seq === this._probeSeq) this.probedModels = Array.isArray(res.models) ? res.models : [];
      pushToast({ variant: res.ok ? "success" : "warning", title: res.ok ? `Đã đồng bộ (${res.models?.length ?? 0} model)` : `Probe: ${res.error || "thất bại"}` });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Probe thất bại", description: err instanceof Error ? err.message : String(err) });
    }
  }

  private _turnLimitBody(maxRaw: string, allowRaw: string): Record<string, number | null> {
    const mt = maxRaw.trim() ? Number(maxRaw.trim()) : null;
    const at = allowRaw.trim() ? Number(allowRaw.trim()) : null;
    if (mt === null && at === null) return { max_requests_per_turn: null, allow_requests_per_turn: null };
    return {
      ...(mt !== null ? { max_requests_per_turn: mt } : {}),
      allow_requests_per_turn: at !== null ? at : Math.max(1, mt! - 2),
    };
  }

  private _updateProvField(k: ProviderFieldKey, v: string): void {
    const prev = this.provForm;
    const next = { ...prev, [k]: v };
    if (k === "max_requests_per_turn") {
      next.allow_requests_per_turn = syncTurnLimitPair(prev.max_requests_per_turn, prev.allow_requests_per_turn, v);
    }
    this.provForm = next;
  }

  private async _saveProvider(): Promise<void> {
    const pf = this.provForm;
    this.busy = true;
    try {
      const parsedHeaders = parseExtraHeadersText(pf.extra_headers_text);
      if (parsedHeaders.error) throw new Error(parsedHeaders.error);
      const extra: Record<string, unknown> = { ...(pf.raw_extra ?? {}) };
      // PATCH merges extra on the server. Never replay stale Provider flags over a CLI update.
      delete extra.buffered_stream_recovery;
      delete extra.buffered_stream_max_duration_s;
      extra.ua_mode = pf.ua_mode || "passthrough";
      const uaTrim = pf.user_agent.trim();
      // PATCH preserves omitted fields. Clear only values present when the form opened.
      if (uaTrim || "user_agent" in extra) extra.user_agent = uaTrim || null;
      if (Object.keys(parsedHeaders.headers).length > 0 || "extra_headers" in extra || "headers" in extra) {
        extra.extra_headers = parsedHeaders.headers;
      }
      delete extra.headers;
      const promptRules = parsePromptRulesText(pf.prompt_rules_text);
      if (promptRules.error) throw new Error(promptRules.error);
      // An empty list clears stored rules; omit the key when none existed.
      if (promptRules.rules.length > 0 || "prompt_replacements" in extra) extra.prompt_replacements = promptRules.rules;
      const body: Record<string, unknown> = {
        name: pf.name,
        prefix: pf.prefix,
        base_url: pf.base_url,
        protocol: pf.protocol,
        auth_mode: pf.auth_mode,
        billing_mode: pf.billing_mode,
        topup_url: pf.topup_url,
        manage_url: pf.manage_url,
        plan_name: pf.plan_name,
        quota_limit: Number(pf.quota_limit || 0),
        turn_limit_scope: pf.turn_limit_scope === "session" ? "session" : "turn",
        turn_limit_error_patterns: pf.turn_limit_error_patterns.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
        protocol_capabilities: buildProtocolCaps(pf.raw_protocol_capabilities, pf.supports_chat_tools_with_reasoning),
        extra,
        ...this._turnLimitBody(pf.max_requests_per_turn, pf.allow_requests_per_turn),
      };
      if (this.provIsEdit) body.status = pf.status || "active";
      const result: { legacy_stream_warning?: string } = this.provIsEdit
        ? await apiPatch(`/api/providers/${encodeURIComponent(pf.id)}`, body)
        : await apiPost("/api/providers", body);
      this.querySelector<NhDialog>("#prov-dlg")?.close();
      pushToast({ variant: result.legacy_stream_warning ? "warning" : "success",
        title: this.provIsEdit ? "Đã lưu Provider" : "Đã tạo Provider", description: result.legacy_stream_warning });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Lưu Provider thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private _updateLegField(k: LegFieldKey, v: string): void {
    const prev = this.legForm;
    const next = { ...prev, [k]: v };
    if (k === "max_context") {
      const oldMax = Number(prev.max_context);
      const oldAllow = Number(prev.allow_context_up_to);
      const newMax = Number(v);
      if (Number.isFinite(newMax) && newMax > 0 && (prev.allow_context_up_to === prev.max_context || oldAllow > newMax || oldAllow === oldMax)) {
        next.allow_context_up_to = v;
      }
    } else if (k === "max_output") {
      const oldMax = Number(prev.max_output);
      const oldAllow = Number(prev.allow_output_up_to);
      const newMax = Number(v);
      if (Number.isFinite(newMax) && newMax > 0 && (prev.allow_output_up_to === prev.max_output || oldAllow > newMax || oldAllow === oldMax)) {
        next.allow_output_up_to = v;
      }
    } else if (k === "max_requests_per_turn") {
      next.allow_requests_per_turn = syncTurnLimitPair(prev.max_requests_per_turn, prev.allow_requests_per_turn, v);
    }
    this.legForm = next;
  }

  private _buildLegFormFromItem(l: LegItem, cloneMode: boolean): LegFormState {
    const mc = Number(l.max_context || 200000);
    const ac = Number(l.allow_context_up_to ?? mc);
    const mo = Number(l.max_output || 65536);
    const ao = Number(l.allow_output_up_to ?? mo);
    return {
      id: cloneMode ? "" : l.id,
      provider_id: l.provider_id,
      name: cloneMode ? `${l.name || l.model_id} (bản sao)` : l.name,
      model_id: l.model_id,
      enabled: cloneMode ? true : l.enabled !== false,
      max_context: String(mc),
      allow_context_up_to: String(ac),
      max_output: String(mo),
      allow_output_up_to: String(ao),
      max_requests_per_turn: l.max_requests_per_turn != null ? String(l.max_requests_per_turn) : "",
      allow_requests_per_turn: l.allow_requests_per_turn != null ? String(l.allow_requests_per_turn) : "",
      turn_limit_scope: l.turn_limit_scope === "session" ? "session" : "turn",
      capabilities: defaultLegCaps(l.capabilities, l.catalog_capabilities),
      supports_chat_tools_with_reasoning: readReasoningWithToolsChoice(l.protocol_capabilities),
      raw_protocol_capabilities: l.protocol_capabilities && typeof l.protocol_capabilities === "object" ? { ...l.protocol_capabilities } : {},
      error_script_preset: l.error_script_preset || "standard",
      error_script: cloneErrorScript(l.error_script && typeof l.error_script === "object" ? l.error_script : PRESET_SCRIPTS.standard),
      antigravity_enabled: !cloneMode && Boolean(l.antigravity_config?.enabled),
      antigravity_alias: cloneMode ? "" : String(l.antigravity_config?.alias || ""),
      antigravity_display_name: String(l.antigravity_config?.display_name || ""),
      antigravity_roles: Array.isArray(l.antigravity_config?.roles)
        ? (l.antigravity_config!.roles as unknown[]).map((x) => String(x)).join(",")
        : "orchestrator,executor",
      raw_antigravity_config: l.antigravity_config && typeof l.antigravity_config === "object" ? { ...l.antigravity_config } : {},
      copy_keys_from_leg_id: cloneMode ? l.id : "",
      copy_provider_keys: cloneMode && (l.credentials?.length ?? 0) > 0,
    };
  }

  private async _saveLeg(): Promise<void> {
    this.busy = true;
    try {
      const lf = this.legForm;
      const mc = Number(lf.max_context || 200000);
      const mo = Number(lf.max_output || 65536);
      const body: Record<string, unknown> = {
        provider_id: lf.provider_id,
        name: lf.name || lf.model_id,
        model_id: lf.model_id,
        max_context: mc,
        allow_context_up_to: Number(lf.allow_context_up_to || mc),
        max_output: mo,
        allow_output_up_to: Number(lf.allow_output_up_to || mo),
        capabilities: lf.capabilities,
        catalog_capabilities: lf.capabilities,
        protocol_capabilities: buildProtocolCaps(lf.raw_protocol_capabilities, lf.supports_chat_tools_with_reasoning),
        error_script_preset: lf.error_script_preset,
        error_script: lf.error_script,
        turn_limit_scope: lf.turn_limit_scope === "session" ? "session" : "turn",
        ...this._turnLimitBody(lf.max_requests_per_turn, lf.allow_requests_per_turn),
      };
      const hasAgy = lf.antigravity_enabled || Object.keys(lf.raw_antigravity_config).length > 0;
      if (hasAgy) {
        const ag: Record<string, unknown> = { ...lf.raw_antigravity_config, enabled: lf.antigravity_enabled };
        if (lf.antigravity_alias.trim()) ag.alias = lf.antigravity_alias.trim();
        else delete ag.alias;
        if (lf.antigravity_display_name.trim()) ag.display_name = lf.antigravity_display_name.trim();
        else delete ag.display_name;
        const roles = lf.antigravity_roles.split(",").map((r) => r.trim().toLowerCase()).filter(Boolean);
        ag.roles = roles.length > 0 ? roles : ["orchestrator", "executor"];
        body.antigravity_config = ag;
      }
      if (this.legIsEdit) body.enabled = lf.enabled;
      if (!this.legIsEdit && lf.copy_provider_keys) {
        if (lf.copy_keys_from_leg_id) body.copy_keys_from_leg_id = lf.copy_keys_from_leg_id;
        else if (this.legCopyCredIds.length > 0) body.copy_from_cred_ids = this.legCopyCredIds;
      }
      if (this.legIsEdit) await apiPatch(`/api/legs/${encodeURIComponent(lf.id)}`, body);
      else await apiPost("/api/legs", body);
      this.querySelector<NhDialog>("#leg-dlg")?.close();
      pushToast({ variant: "success", title: this.legIsEdit ? "Đã lưu Leg" : "Đã tạo Leg mới" });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Lưu Leg thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  render() {
    const q = this.query.trim().toLowerCase();
    const hasSearch = Boolean(q);
    const filtered = this.providers.filter((p) => {
      if (this.billingFilter !== "all" && p.billing_mode !== this.billingFilter) return false;
      if (!q) return true;
      return p.name.toLowerCase().includes(q) || this.legs.some((l) => l.provider_id === p.id && l.model_id.toLowerCase().includes(q));
    });
    const filteredIds = filtered.map((p) => p.id);
    const allExpanded = filtered.length > 0 && filtered.every((p) => {
      const pLegs = this.legs.filter((l) => l.provider_id === p.id);
      const hasBlocked = pLegs.some((lg) => (lg.credentials ?? []).some((c) => this._effectiveCredStatus(c) !== "active"));
      return this._isProviderOpen(p.id, hasBlocked, hasSearch);
    });
    const keyTargetLeg = this.legs.find((l) => l.id === this.keyTargetLegId);
    const providerKeyOptions = keyTargetLeg
      ? this._uniqueProviderCreds(keyTargetLeg.provider_id, keyTargetLeg.id).map((c) => ({
          value: c.id,
          label: `${c.label} (${c.masked_value || c.cred_type}) — từ ${c.leg_id}`,
        }))
      : [];

    return html`<div class="nh-stack">
      <div class="nh-page-header">
        <div>
          <h1 class="nh-page-title" tabindex="-1">Nhà cung cấp &amp; Keys</h1>
          <p class="nh-page-subtitle">${this.providers.length} provider · ${this.legs.length} leg đã khai báo</p>
        </div>
        <div class="nh-toolbar">
          ${filtered.length > 0
            ? html`<nh-button variant="ghost" size="sm" label=${allExpanded ? "Thu gọn" : "Mở hết"} @nh-click=${() => this._setAllProvidersOpen(filteredIds, !allExpanded)}></nh-button>`
            : nothing}
          <nh-button variant="secondary" size="sm" label="Quét Local LLM" ?disabled=${this.busy} @nh-click=${() => void this._detectLocalLlms()}></nh-button>
          <nh-button variant="primary" size="sm" label="Thêm Provider" .icon=${icons.plus(14)} @nh-click=${() => {
            this.provForm = { ...EMPTY_PROV };
            this.provIsEdit = false;
            this._showDlg("prov-dlg");
          }}></nh-button>
        </div>
      </div>

      <nh-quick-filter
        placeholder="Tìm theo tên provider hoặc model..."
        .query=${this.query}
        .activeChip=${this.billingFilter}
        .chips=${[{ value: "all", label: "Tất cả", count: this.providers.length }, { value: "topup", label: "Top-up" }, { value: "subscription", label: "Subscription" }]}
        shown-count=${filtered.length}
        total-count=${this.providers.length}
        unit="provider"
        @nh-filter-change=${(e: CustomEvent) => { this.query = e.detail.query; this.billingFilter = e.detail.chip; this._persistProviderUiState(); }}
        @nh-filter-reset=${() => { this.query = ""; this.billingFilter = "all"; this._persistProviderUiState(); }}
      ></nh-quick-filter>

      ${this.loading && this.providers.length === 0 ? html`<nh-loading variant="skeleton" preset="table-row" rows="3"></nh-loading>` : nothing}
      ${this.error ? html`<nh-loading variant="error" error-message=${this.error} @nh-retry=${() => void this._load(true)}></nh-loading>` : nothing}

      ${!this.loading && filtered.length === 0
        ? html`<nh-empty-state heading="Không có Provider phù hợp" description="Thử xóa bộ lọc hoặc tạo Provider mới." action-label="Thêm Provider" @nh-empty-state-action=${() => { this.provForm = { ...EMPTY_PROV }; this.provIsEdit = false; this._showDlg("prov-dlg"); }}></nh-empty-state>`
        : filtered.map((p) => {
            const pLegs = this.legs.filter((l) => l.provider_id === p.id);
            const enabledLegs = pLegs.filter((l) => l.enabled !== false).length;
            const totalCreds = pLegs.reduce((sum, lg) => sum + (lg.credentials?.length ?? 0), 0);
            const provBlockedCount = pLegs.reduce(
              (sum, lg) => sum + (lg.credentials ?? []).filter((c) => this._effectiveCredStatus(c) !== "active").length,
              0,
            );
            const activeCreds = totalCreds - provBlockedCount;
            const isOpen = this._isProviderOpen(p.id, provBlockedCount > 0, hasSearch);
            const uniqueModels = Array.from(new Set(pLegs.map((l) => l.model_id).filter(Boolean)));
            const visibleModels = uniqueModels.slice(0, 4);
            const extraModelsCount = Math.max(0, uniqueModels.length - visibleModels.length);
            const maxCtx = pLegs.reduce((m, l) => Math.max(m, Number(l.allow_context_up_to ?? l.max_context ?? 0)), 0);
            const allowedCapSet = new Set<LegCapKey>();
            for (const lg of pLegs) {
              if (lg.enabled === false) continue;
              const lc = defaultLegCaps(lg.capabilities, lg.catalog_capabilities);
              for (const k of LEG_CAP_KEYS) {
                if (lc[k].supported && lc[k].mode === "allow") allowedCapSet.add(k);
              }
            }
            const capSummary = LEG_CAP_KEYS.filter((k) => allowedCapSet.has(k)).join("+");
            const ex = p.extra && typeof p.extra === "object" && !Array.isArray(p.extra) ? p.extra : {};
            const uaMode = String(ex.ua_mode || "passthrough");
            const uaVal = typeof ex.user_agent === "string" ? ex.user_agent.trim() : "";
            const hdrObj = (ex.extra_headers && typeof ex.extra_headers === "object" && !Array.isArray(ex.extra_headers))
              ? ex.extra_headers as Record<string, unknown>
              : ((ex.headers && typeof ex.headers === "object" && !Array.isArray(ex.headers)) ? ex.headers as Record<string, unknown> : {});
            const hdrCount = Object.keys(hdrObj).length;
            const uaParts: string[] = [];
            if (uaMode === "override" || uaMode === "fallback") uaParts.push(`UA: ${uaMode}${uaVal ? ` (${uaVal})` : ""}`);
            else if (uaVal) uaParts.push(`UA: ${uaVal}`);
            if (hdrCount > 0) uaParts.push(`+${hdrCount} hdr`);
            const uaSummary = uaParts.join(" · ");
            const pingMs = typeof p.last_ping_ms === "number" && p.last_ping_ms > 0 ? Math.round(p.last_ping_ms) : null;
            const pingErr = p.last_ping_status === "error";
            const billingLabel = p.billing_mode === "topup"
              ? "Top-up"
              : (p.plan_name ? `Sub · ${p.plan_name}` : "Subscription");
            const protoInfo = getProtocolDisplayInfo(p.protocol);
            const urlPreview = previewProviderUrls(p.base_url, p.protocol, p.auth_mode);
            const resolvedUrl = urlPreview.invalidUrl || urlPreview.isExample ? p.base_url : urlPreview.requestUrl;
            const metaTooltip = urlPreview.invalidUrl
              ? `Giao thức: ${protoInfo.shortName} (${p.protocol})\nBase URL: ${p.base_url}`
              : `Giao thức: ${protoInfo.shortName} (${p.protocol})\nGọi model: POST ${urlPreview.requestUrl}\nProbe API: GET ${urlPreview.probeUrl}\nXác thực: ${urlPreview.authHeaderSummary}`;
            return html`<section class="nh-card nh-provider-card ${isOpen ? "nh-provider-card--open" : ""}" data-provider-id=${p.id}>
              <div class="nh-card__header nh-provider-card__header">
                <button
                  type="button"
                  class="nh-provider-card__toggle"
                  aria-expanded=${isOpen ? "true" : "false"}
                  @click=${() => this._toggleProvider(p.id, isOpen)}
                >
                  <span class="nh-provider-card__chevron" aria-hidden="true">${icons.chevronRight(15)}</span>
                  <div class="nh-provider-card__identity">
                    <div class="nh-row-wrap">
                      <nh-badge size="sm" variant="info" label=${p.prefix}></nh-badge>
                      <strong>${p.name}</strong>
                      <nh-badge size="sm" variant="neutral" label=${billingLabel}></nh-badge>
                      <nh-badge size="sm" variant=${p.status === "active" ? "success" : "warning"} dot label=${p.status === "active" ? "Đang chạy" : "Tạm dừng"}></nh-badge>
                      ${provBlockedCount > 0 ? html`<nh-badge size="sm" variant="error" dot label=${`${provBlockedCount} key bị khóa`}></nh-badge>` : nothing}
                      ${p.allow_requests_per_turn != null ? html`<nh-badge size="sm" variant="info" label=${`≤${p.allow_requests_per_turn}/${p.max_requests_per_turn ?? p.allow_requests_per_turn} ${p.turn_limit_scope === "session" ? "phiên" : "lượt"}`}></nh-badge>` : nothing}
                    </div>
                    <div class="nh-provider-card__meta" title=${metaTooltip}>
                      <span class="nh-provider-card__proto">${protoInfo.shortName}</span>
                      <span class="nh-provider-card__sep" aria-hidden="true">·</span>
                      <code class="nh-provider-card__url">${resolvedUrl}</code>
                      ${p.billing_mode === "topup" && typeof p.last_balance_vnd === "number"
                        ? html`<span aria-hidden="true">·</span><span>Số dư ${formatVnd(p.last_balance_vnd)}</span>`
                        : nothing}
                      ${pingMs !== null
                        ? html`<span aria-hidden="true">·</span><span class=${pingErr ? "nh-provider-card__stat--err" : ""}>Ping ${pingMs} ms</span>`
                        : nothing}
                    </div>
                    <div class="nh-provider-card__stats">
                      <span>${enabledLegs}/${pLegs.length} leg</span>
                      <span aria-hidden="true">·</span>
                      <span class=${provBlockedCount > 0 ? "nh-provider-card__stat--err" : ""}>${activeCreds}/${totalCreds} key</span>
                      ${maxCtx > 0 ? html`<span aria-hidden="true">·</span><span>ctx ≤${formatTokens(maxCtx)}</span>` : nothing}
                      ${capSummary ? html`<span aria-hidden="true">·</span><span>${capSummary}</span>` : nothing}
                      ${uaSummary ? html`<span aria-hidden="true">·</span><span class="nh-provider-card__stat-ua">${uaSummary}</span>` : nothing}
                    </div>
                    ${visibleModels.length > 0
                      ? html`<div class="nh-provider-card__models">
                          ${visibleModels.map((m) => html`<span class="nh-provider-card__model-chip">${m}</span>`)}
                          ${extraModelsCount > 0 ? html`<span class="nh-provider-card__model-chip">+${extraModelsCount}</span>` : nothing}
                        </div>`
                      : nothing}
                  </div>
                </button>
                <div class="nh-toolbar nh-provider-card__actions">
                  <nh-external-link href=${p.billing_mode === "topup" ? (p.topup_url || "") : (p.manage_url || "")} label=${p.billing_mode === "topup" ? "Nạp tiền" : "Trang gói"}></nh-external-link>
                  <nh-button size="sm" variant="ghost" label="Xem Logs" @nh-click=${() => navigateTo({ tab: "logs", providerId: p.id, logFilter: { provider_id: p.id } })}></nh-button>
                  <nh-button size="sm" variant="ghost" label="Probe API" .icon=${icons.refresh(13)} @nh-click=${() => void this._probeProvider(p.id)}></nh-button>
                  <nh-button size="sm" variant="secondary" label="+ Leg" @nh-click=${() => {
                    const pCreds = this._uniqueProviderCreds(p.id);
                    this.legCopyCredIds = pCreds.map((c) => c.id);
                    this.legForm = { ...EMPTY_LEG, ...getNewLegErrorScript(), provider_id: p.id, capabilities: defaultLegCaps(), copy_keys_from_leg_id: "", copy_provider_keys: this.legCopyCredIds.length > 0 };
                    this.legIsEdit = false;
                    this.legScriptDlgOpen = false;
                    this.probedModels = [];
                    this._showDlg("leg-dlg");
                  }}></nh-button>
                  <nh-button size="sm" variant="ghost" label="Sửa" @nh-click=${() => {
                    const ex = p.extra && typeof p.extra === "object" && !Array.isArray(p.extra) ? p.extra : {};
                    const uaRaw = String(ex.ua_mode || "passthrough");
                    const uaMode: UaMode = uaRaw === "fallback" || uaRaw === "override" ? uaRaw : "passthrough";
                    this.provForm = {
                      id: p.id, name: p.name, prefix: p.prefix, base_url: p.base_url, protocol: p.protocol,
                      auth_mode: p.auth_mode, billing_mode: p.billing_mode, status: p.status || "active",
                      topup_url: p.topup_url || "", manage_url: p.manage_url || "", plan_name: p.plan_name || "",
                      quota_limit: String(p.quota_limit ?? 0),
                      max_requests_per_turn: p.max_requests_per_turn != null ? String(p.max_requests_per_turn) : "",
                      allow_requests_per_turn: p.allow_requests_per_turn != null ? String(p.allow_requests_per_turn) : "",
                      turn_limit_scope: p.turn_limit_scope === "session" ? "session" : "turn",
                      turn_limit_error_patterns: Array.isArray(p.turn_limit_error_patterns) ? p.turn_limit_error_patterns.join("\n") : "",
                      ua_mode: uaMode,
                      user_agent: typeof ex.user_agent === "string" ? ex.user_agent : "",
                      extra_headers_text: formatExtraHeadersText(ex.extra_headers ?? ex.headers),
                      prompt_rules_text: formatPromptRulesText(ex.prompt_replacements),
                      supports_chat_tools_with_reasoning: readReasoningWithToolsChoice(p.protocol_capabilities),
                      raw_extra: { ...ex },
                      raw_protocol_capabilities: p.protocol_capabilities && typeof p.protocol_capabilities === "object" ? { ...p.protocol_capabilities } : {},
                    };
                    this.provIsEdit = true;
                    this._showDlg("prov-dlg");
                  }}></nh-button>
                </div>
              </div>
              ${p.billing_mode === "subscription" && Number(p.quota_limit) > 0
                ? html`<nh-quota-bar
                    label=${p.plan_name || "Hạn mức gói"}
                    used=${p.quota_used_api ?? 0}
                    limit=${p.quota_limit ?? 0}
                    unit=${p.quota_unit || ""}
                    reset-text=${p.reset_day ? `Reset ngày ${p.reset_day}` : ""}
                  ></nh-quota-bar>`
                : nothing}
              <div
                class="nh-provider-card__body"
                hidden=${ifDefined(!isOpen ? "until-found" : undefined)}
                @beforematch=${() => { this.expandedProviders = { ...this.expandedProviders, [p.id]: true }; this._persistProviderUiState(); }}
              >
                <div class="nh-stack">
                  ${pLegs.length === 0
                    ? html`<span class="nh-kpi-sub">Chưa có leg nào — bấm + Leg để khai báo model.</span>`
                    : pLegs.map((l) => {
                  const legCaps = defaultLegCaps(l.capabilities, l.catalog_capabilities);
                  const allowedCaps = LEG_CAP_KEYS.filter((k) => legCaps[k].supported && legCaps[k].mode === "allow");
                  const ctxMeta = `ctx ${formatTokens(l.allow_context_up_to ?? l.max_context)}/${formatTokens(l.max_context)}`;
                  const outMeta = l.max_output
                    ? ` · out ${formatTokens(l.allow_output_up_to ?? l.max_output)}/${formatTokens(l.max_output)}`
                    : "";
                  const turnMeta = l.allow_requests_per_turn != null
                    ? ` · ≤${l.allow_requests_per_turn}/${l.max_requests_per_turn ?? l.allow_requests_per_turn} ${l.turn_limit_scope === "session" ? "phiên" : "lượt"}`
                    : "";
                  const creds = l.credentials ?? [];
                  const blockedCreds = creds.filter((c) => this._effectiveCredStatus(c) !== "active");
                  const activeCount = creds.length - blockedCreds.length;
                  const legBadgeText = !l.enabled
                    ? "Tắt"
                    : (creds.length > 0 && activeCount === 0
                        ? "Key bị khóa"
                        : (blockedCreds.length > 0 ? `${blockedCreds.length} key khóa` : "Bật"));
                  const legBadgeVariant = !l.enabled
                    ? "neutral"
                    : (creds.length > 0 && activeCount === 0 ? "error" : (blockedCreds.length > 0 ? "warning" : "success"));
                  const keyCountTxt = blockedCreds.length > 0 ? `${activeCount}/${creds.length} key hoạt động` : `${creds.length} key`;
                  const legTitle = l.name && l.name !== l.model_id ? `${l.name} (${l.id})` : l.id;
                  return html`<nh-collapsible
                  variant="lane"
                  ?open=${this._isLegOpen(l.id, blockedCreds.length > 0)}
                  @nh-toggle=${(e: CustomEvent<{ open: boolean }>) => {
                    this.expandedLegs = { ...this.expandedLegs, [l.id]: Boolean(e.detail?.open) };
                    this._persistProviderUiState();
                  }}
                  heading=${legTitle}
                  badge-text=${legBadgeText}
                  badge-variant=${legBadgeVariant}
                  summary-meta=${`${l.model_id} · ${ctxMeta}${outMeta}${turnMeta} · ${allowedCaps.join("+") || "block hết"} · ${keyCountTxt}`}
                  .actions=${html`
                    <nh-button size="sm" variant="ghost" label="Xem Logs" @nh-click=${() => navigateTo({ tab: "logs", legId: l.id, logFilter: { leg_id: l.id } })}></nh-button>
                    <nh-button size="sm" variant="ghost" label="+ Key" @nh-click=${() => { this.keyTargetLegId = l.id; this.keyEditCredId = ""; this.keyLabel = ""; this.keySecret = ""; this.keyMaxTurns = ""; this.keyAllowTurns = ""; this.keyTurnLimitScope = "turn"; this.keyCopyFromId = ""; this.keyStatus = "active"; this.keyInitialStatus = "active"; this._showDlg("key-dlg"); }}></nh-button>
                    ${p.auth_mode === "oauth" || p.auth_mode === "both"
                      ? html`<nh-button size="sm" variant="ghost" label="Đăng nhập ChatGPT" ?disabled=${this.busy} @nh-click=${() => void this._startCodexOAuth(l.id)}></nh-button>
                          <nh-button size="sm" variant="ghost" label="Nhập Codex CLI" ?disabled=${this.busy} @nh-click=${() => void this._importCodexAuth(l.id)}></nh-button>`
                      : nothing}
                    <nh-button size="sm" variant="ghost" label="Nhân bản" .icon=${icons.copy(13)} @nh-click=${() => {
                      this.legCopyCredIds = (l.credentials ?? []).map((c) => c.id);
                      this.legForm = this._buildLegFormFromItem(l, true);
                      this.legIsEdit = false;
                      this.legScriptDlgOpen = false;
                      this.probedModels = [];
                      this._showDlg("leg-dlg");
                    }}></nh-button>
                    <nh-button size="sm" variant="ghost" label="Sửa Leg" @nh-click=${() => {
                      this.legCopyCredIds = [];
                      this.legForm = this._buildLegFormFromItem(l, false);
                      this.legIsEdit = true;
                      this.legScriptDlgOpen = false;
                      this._showDlg("leg-dlg");
                    }}></nh-button>
                  `}
                  .body=${html`<div class="nh-stack">
                    ${(l.credentials ?? []).length === 0
                      ? html`<span class="nh-kpi-sub">Chưa gắn API key hoặc OAuth nào.</span>`
                      : html`<div class="nh-key-list" role="list" data-leg-id=${l.id}>
                          ${(l.credentials ?? []).map((c, index, creds) => {
                            const effSt = this._effectiveCredStatus(c);
                            return html`<div class="nh-key-item" role="listitem" data-cred-id=${c.id} data-cred-status=${effSt}>
                              ${creds.length > 1
                                ? html`<button type="button" class="nh-key-icon-btn nh-key-item__handle" aria-label=${`Kéo sắp xếp key ${c.label}`} title="Kéo để đổi thứ tự gọi key" ?disabled=${this.busy} @pointerdown=${this._onKeyHandlePointerDown}>${icons.gripVertical(16)}</button>`
                                : nothing}
                              <div class="nh-key-item__body">
                                ${c.cred_type === "oauth"
                                  ? html`<div class="nh-between nh-row-wrap" style="gap:0.5rem;">
                                      <nh-oauth-row provider-name=${p.name} account-email=${c.oauth_email || c.label} status=${effSt === "active" ? "connected" : "expired"} @nh-oauth-action=${() => void this._probeProvider(p.id)}></nh-oauth-row>
                                      <div class="nh-row-wrap" style="gap:0.25rem;">
                                        ${this._renderKeyMoves(c, l.id, index, creds.length)}
                                        ${c.oauth_meta?.provider === "chatgpt_codex" || p.base_url.includes("chatgpt.com")
                                          ? html`<nh-button size="sm" variant="ghost" label="Quota Codex" @nh-click=${() => void this._checkCodexUsage(c.id)}></nh-button>`
                                          : nothing}
                                      </div>
                                    </div>`
                                  : html`<div class="nh-between nh-row-wrap nh-key-item__row">
                                      <div class="nh-row-wrap nh-key-item__info">
                                        <span style="font-size:0.75rem;font-weight:600;">${c.label}</span>
                                        ${this._renderCredStatusBadge(c, p.id, l.id)}
                                        ${c.allow_requests_per_turn != null ? html`<nh-badge size="xs" variant="info" label=${`≤${c.allow_requests_per_turn}/${c.max_requests_per_turn ?? c.allow_requests_per_turn} ${c.turn_limit_scope === "session" ? "phiên" : "lượt"}`}></nh-badge>` : nothing}
                                        <nh-masked-secret
                                          kind="secret"
                                          server-reveal
                                          label=${c.label}
                                          .masked=${c.masked_value}
                                          .value=${this.revealed[c.id] || ""}
                                          @nh-secret-reveal-request=${() => void this._revealKey(c.id)}
                                          @nh-secret-copy-request=${() => void this._copyKey(c.id)}
                                          @nh-secret-hide=${() => this._clearRevealed(c.id)}
                                        ></nh-masked-secret>
                                      </div>
                                      <div class="nh-row-wrap nh-key-item__actions">
                                        ${this._renderKeyToggle(c, p.id, l.id, effSt)}
                                        ${this._renderKeyMoves(c, l.id, index, creds.length)}
                                        ${effSt !== "active"
                                          ? html`<nh-button size="sm" variant="secondary" label="Kích hoạt lại" ?disabled=${this.busy} @nh-click=${() => void this._reactivateKey(c.id, p.id, l.id)}></nh-button>`
                                          : nothing}
                                        <nh-button size="sm" variant="ghost" label="Sửa" @nh-click=${() => {
                                          this.keyTargetLegId = l.id;
                                          this.keyEditCredId = c.id;
                                          this.keyLabel = c.label;
                                          this.keySecret = "";
                                          this.keyCopyFromId = "";
                                          this.keyMaxTurns = c.max_requests_per_turn != null ? String(c.max_requests_per_turn) : "";
                                          this.keyAllowTurns = c.allow_requests_per_turn != null ? String(c.allow_requests_per_turn) : "";
                                          this.keyTurnLimitScope = c.turn_limit_scope === "session" ? "session" : "turn";
                                          this.keyStatus = effSt;
                                          this.keyInitialStatus = effSt;
                                          this._showDlg("key-dlg");
                                        }}></nh-button>
                                        <nh-button size="sm" variant="ghost" label="Test" @nh-click=${() => void this._testKey(c.id, p.id, l.id)}></nh-button>
                                        <nh-button size="sm" variant="ghost" .icon=${icons.trash(13)} icon-only aria-label=${`Xóa key ${c.label}`} @nh-click=${() => { this.pendingDeleteCred = c; this._showDlg("key-del-dlg"); }}></nh-button>
                                      </div>
                                    </div>
                                    ${effSt !== "active" && c.last_error?.trim() ? html`<div class="nh-key-item__error">${c.last_error}</div>` : nothing}`}
                              </div>
                            </div>`;
                          })}
                        </div>`}
                  </div>`}
                ></nh-collapsible>`;
                })}
                </div>
              </div>
            </section>`;
          })}

      ${renderProviderDialogs({
        provForm: this.provForm,
        provIsEdit: this.provIsEdit,
        provHasLegs: this.legs.some((l) => l.provider_id === this.provForm.id),
        legForm: this.legForm,
        legIsEdit: this.legIsEdit,
        probedModels: this.probedModels,
        cloneKeyCount: this.legCopyCredIds.length,
        providerKeyOptions,
        keyTargetLegId: this.keyTargetLegId,
        keyTargetLegLabel: keyTargetLeg ? `${keyTargetLeg.name || keyTargetLeg.id} (${keyTargetLeg.id})` : this.keyTargetLegId,
        keyEditCredId: this.keyEditCredId,
        keyLabel: this.keyLabel,
        keySecret: this.keySecret,
        keyMaxTurns: this.keyMaxTurns,
        keyAllowTurns: this.keyAllowTurns,
        keyTurnLimitScope: this.keyTurnLimitScope,
        keyCopyFromId: this.keyCopyFromId,
        keyStatus: this.keyStatus,
        deleteConfirmTitle: this.pendingDeleteCred?.label ?? "",
        busy: this.busy,
        onProvField: (k, v) => this._updateProvField(k, v),
        onProvSave: () => void this._saveProvider(),
        onProvDelete: () => {
          if (this.busy) return;
          void (async () => {
            this.busy = true;
            try {
              await apiDelete(`/api/providers/${encodeURIComponent(this.provForm.id)}`);
              this.querySelector<NhDialog>("#prov-dlg")?.close();
              pushToast({ variant: "success", title: "Đã xóa Provider" });
              await this._load(false);
            } catch (e) {
              pushToast({ variant: "error", title: "Xóa Provider thất bại", description: e instanceof Error ? e.message : String(e) });
            } finally { this.busy = false; }
          })();
        },
        onProvClose: () => this.querySelector<NhDialog>("#prov-dlg")?.close(),
        onLegField: (k, v) => this._updateLegField(k, v),
        onLegEnabledToggle: (checked: boolean) => {
          this.legForm = { ...this.legForm, enabled: checked };
        },
        onLegAntigravityToggle: (checked: boolean) => {
          this.legForm = { ...this.legForm, antigravity_enabled: checked };
        },
        onLegCapChange: (k: LegCapKey, mode: "allow" | "block") => {
          const prevSup = this.legForm.capabilities[k]?.supported ?? true;
          this.legForm = {
            ...this.legForm,
            capabilities: {
              ...this.legForm.capabilities,
              [k]: { supported: mode === "allow" ? true : prevSup, mode },
            },
          };
        },
        onLegCopyKeysToggle: (checked: boolean) => {
          this.legForm = { ...this.legForm, copy_provider_keys: checked };
        },
        onLegErrorPresetChange: (preset: ErrorPresetKey) => {
          this.legForm = {
            ...this.legForm,
            error_script_preset: preset,
            error_script: preset === "custom"
              ? this.legForm.error_script
              : cloneErrorScript(PRESET_SCRIPTS[preset]),
          };
        },
        scriptDlgOpen: this.legScriptDlgOpen,
        turnLimitEligible: Number(this.legForm.max_requests_per_turn) > 0
          || Number(this.legForm.allow_requests_per_turn) > 0
          || Number(this.providers.find((p) => p.id === this.legForm.provider_id)?.max_requests_per_turn) > 0,
        legKeyCount: this.legIsEdit
          ? (this.legs.find((l) => l.id === this.legForm.id)?.credentials?.length ?? 0)
          : (this.legForm.copy_provider_keys ? this.legCopyCredIds.length : 0),
        onOpenErrorScript: () => { this.legScriptDlgOpen = true; },
        onSaveErrorScript: (preset: ErrorPresetKey, script: NhErrorScriptMap) => {
          this.legForm = { ...this.legForm, error_script_preset: preset, error_script: cloneErrorScript(script) };
          this.legScriptDlgOpen = false;
        },
        onCloseErrorScript: () => { this.legScriptDlgOpen = false; },
        onLegSave: () => void this._saveLeg(),
        onLegDelete: () => {
          if (this.busy) return;
          void (async () => {
            this.busy = true;
            try {
              await apiDelete(`/api/legs/${encodeURIComponent(this.legForm.id)}`);
              this.querySelector<NhDialog>("#leg-dlg")?.close();
              pushToast({ variant: "success", title: "Đã xóa Leg" });
              await this._load(false);
            } catch (e) {
              pushToast({ variant: "error", title: "Xóa Leg thất bại", description: e instanceof Error ? e.message : String(e) });
            } finally { this.busy = false; }
          })();
        },
        onLegClose: () => this.querySelector<NhDialog>("#leg-dlg")?.close(),
        onProbeModels: () => { if (this.legForm.provider_id) void this._probeProvider(this.legForm.provider_id); },
        onKeyField: (k, v) => {
          if (k === "label") this.keyLabel = v;
          else if (k === "secret") this.keySecret = v;
          else if (k === "turn_limit_scope") this.keyTurnLimitScope = v === "session" ? "session" : "turn";
          else if (k === "max_requests_per_turn") {
            this.keyAllowTurns = syncTurnLimitPair(this.keyMaxTurns, this.keyAllowTurns, v);
            this.keyMaxTurns = v;
          } else if (k === "allow_requests_per_turn") this.keyAllowTurns = v;
        },
        onKeyCopyFromChange: (credId: string) => { this.keyCopyFromId = credId; },
        onKeyStatusToggle: (active: boolean) => { this.keyStatus = active ? "active" : "disabled"; },
        onKeySave: () => {
          if (this.busy) return;
          void (async () => {
            this.busy = true;
            try {
              if (this.keyEditCredId) {
                const patch = {
                  label: this.keyLabel.trim() || "Key",
                  turn_limit_scope: this.keyTurnLimitScope === "session" ? "session" : "turn",
                  ...(this.keyStatus !== this.keyInitialStatus
                    ? { status: this.keyStatus === "active" ? "active" : "disabled" }
                    : {}),
                  ...this._turnLimitBody(this.keyMaxTurns, this.keyAllowTurns),
                };
                await apiPatch(`/api/keys/${encodeURIComponent(this.keyEditCredId)}`, patch);
                this.querySelector<NhDialog>("#key-dlg")?.close();
                pushToast({ variant: "success", title: "Đã cập nhật API Key" });
              } else {
                const trimLabel = this.keyLabel.trim();
                const payload = this.keyCopyFromId
                  ? { copy_from_cred_id: this.keyCopyFromId, ...(trimLabel ? { label: trimLabel } : {}) }
                  : {
                      cred_type: "api_key",
                      label: trimLabel || "Key mới",
                      secret: this.keySecret,
                      turn_limit_scope: this.keyTurnLimitScope === "session" ? "session" : "turn",
                      ...this._turnLimitBody(this.keyMaxTurns, this.keyAllowTurns),
                    };
                await apiPost(`/api/legs/${encodeURIComponent(this.keyTargetLegId)}/keys`, payload);
                this.querySelector<NhDialog>("#key-dlg")?.close();
                pushToast({ variant: "success", title: this.keyCopyFromId ? "Đã chép API Key" : "Đã lưu API Key" });
              }
              const savedLegId = this.keyTargetLegId;
              const savedProvId = this.legs.find((l) => l.id === savedLegId)?.provider_id;
              this._pinOpen(savedProvId, savedLegId);
              await this._load(false);
            } catch (e) {
              pushToast({ variant: "error", title: this.keyEditCredId ? "Cập nhật Key thất bại" : "Lưu Key thất bại", description: e instanceof Error ? e.message : String(e) });
            } finally { this.busy = false; }
          })();
        },
        onKeyClose: () => this.querySelector<NhDialog>("#key-dlg")?.close(),
        onDeleteKeyConfirm: () => {
          if (!this.pendingDeleteCred || this.busy) return;
          const delId = this.pendingDeleteCred.id;
          void (async () => {
            this.busy = true;
            try {
              await apiDelete(`/api/keys/${encodeURIComponent(delId)}`);
              this.pendingDeleteCred = null;
              this.querySelector<NhDialog>("#key-del-dlg")?.close();
              pushToast({ variant: "success", title: "Đã xóa Key" });
              await this._load(false);
            } catch (e) {
              pushToast({ variant: "error", title: "Xóa Key thất bại", description: e instanceof Error ? e.message : String(e) });
            } finally { this.busy = false; }
          })();
        },
        onDeleteKeyCancel: () => { this.pendingDeleteCred = null; this.querySelector<NhDialog>("#key-del-dlg")?.close(); },
      })}
    </div>`;
  }

  private async _detectLocalLlms(): Promise<void> {
    this.busy = true;
    try {
      const res = await apiPost<{
        detected?: Array<{ kind: string; models?: string[] }>;
        created_providers?: unknown[];
        created_legs?: unknown[];
      }>("/api/catalog/detect-local", { add: true, antigravity: true });
      const found = res.detected ?? [];
      if (found.length === 0) {
        pushToast({ variant: "info", title: "Không phát hiện Local LLM", description: "Đã quét Ollama (:11434), LM Studio (:1234), vLLM (:8000), llama.cpp (:8080)." });
      } else {
        pushToast({
          variant: "success",
          title: `Tìm thấy ${found.length} Local LLM`,
          description: `Tạo mới ${(res.created_providers ?? []).length} provider, ${(res.created_legs ?? []).length} leg (đã bật BYOM).`,
        });
        await this._load(false);
      }
    } catch (err) {
      pushToast({ variant: "error", title: "Quét Local LLM thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private async _startCodexOAuth(legId: string): Promise<void> {
    this.busy = true;
    try {
      const st = await apiPost<{ authorize_url?: string }>("/api/oauth/chatgpt/start", { leg_id: legId });
      if (st.authorize_url) window.open(st.authorize_url, "_blank", "noopener,noreferrer");
      pushToast({ variant: "info", title: "Đang chờ đăng nhập ChatGPT", description: "Hoàn tất đăng nhập trên tab trình duyệt vừa mở." });
      for (let i = 0; i < 60; i += 1) {
        await new Promise((r) => setTimeout(r, 2000));
        const cur = await apiGet<{ active?: boolean; status?: string; email?: string; error?: string }>("/api/oauth/chatgpt/status");
        if (!cur.active) {
          if (cur.status === "completed") {
            pushToast({ variant: "success", title: "Đã kết nối ChatGPT Codex", description: cur.email || "" });
            await this._load(false);
          } else if (cur.status === "error") {
            pushToast({ variant: "error", title: "Đăng nhập ChatGPT thất bại", description: cur.error || "" });
          }
          break;
        }
      }
    } catch (err) {
      pushToast({ variant: "error", title: "Không thể bắt đầu OAuth", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private async _importCodexAuth(legId: string): Promise<void> {
    this.busy = true;
    try {
      const res = await apiPost<{ email?: string; plan_type?: string }>("/api/oauth/chatgpt/import-codex", { leg_id: legId });
      pushToast({ variant: "success", title: "Đã nhập ~/.codex/auth.json", description: `${res.email || ""} (${res.plan_type || "codex"})` });
      await this._load(false);
    } catch (err) {
      pushToast({ variant: "error", title: "Nhập Codex CLI thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally { this.busy = false; }
  }

  private async _checkCodexUsage(credId: string): Promise<void> {
    try {
      const res = await apiGet<{ usage?: { plan_type?: string; primary_window?: { used_percent?: number }; secondary_window?: { used_percent?: number } } }>(
        `/api/oauth/chatgpt/usage?cred_id=${encodeURIComponent(credId)}`,
      );
      const u = res.usage;
      const p5 = u?.primary_window?.used_percent ?? 0;
      const p7 = u?.secondary_window?.used_percent ?? 0;
      pushToast({ variant: "info", title: `Quota Codex (${u?.plan_type || "account"})`, description: `5h đã dùng: ${p5}% · 7d đã dùng: ${p7}%` });
    } catch (err) {
      pushToast({ variant: "error", title: "Lỗi tải Quota Codex", description: err instanceof Error ? err.message : String(err) });
    }
  }
}
