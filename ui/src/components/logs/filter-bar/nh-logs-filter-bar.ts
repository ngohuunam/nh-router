import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { icons } from "../../../lib/icons";
import "../../common/collapsible";
import "../../common/segmented";
import { renderAdvancedFiltersPanel, renderPresetDropdown } from "./nh-logs-filter-bar.advanced";
import {
  DOMAIN_TOGGLES,
  OUTCOME_CHIPS,
  TIME_PRESETS,
  buildActiveFilterPills,
  countAdvancedFilters,
  createEmptyLogsFilter,
  loadSavedPresets,
  persistSavedPresets,
  removeActiveFilterPill,
  type ActiveFilterPill,
  type LogFacetsData,
  type LogsCatalogOptions,
  type LogsFilterPreset,
  type LogsFilterState,
  type LogsFilterViewMode,
} from "./nh-logs-filter-bar.types";

@customElement("nh-logs-filter-bar")
export class NhLogsFilterBar extends LitElement {
  @property({ attribute: false }) filter: LogsFilterState = createEmptyLogsFilter();
  @property({ attribute: false }) facets: LogFacetsData | null = null;
  @property({ attribute: false }) catalog: LogsCatalogOptions = {
    clients: [], providers: [], legs: [], models: [], tags: [],
  };
  @property({ type: String, attribute: "view-mode" }) viewMode: LogsFilterViewMode = "requests";
  @property({ type: Number, attribute: "shown-count" }) shownCount = 0;
  @property({ type: Number, attribute: "total-count" }) totalCount = 0;
  @property({ type: Boolean, attribute: "advanced-open" }) advancedOpen = false;
  @property({ type: Number, attribute: "debounce-ms" }) debounceMs = 250;

  @state() private _draftQuery = "";
  @state() private _savedPresets: LogsFilterPreset[] = [];
  @state() private _newPresetName = "";

  private _debounceTimer: ReturnType<typeof setTimeout> | null = null;
  private _lastPropQ = "";

  protected createRenderRoot() { return this; }

  private _onUserChanged = (): void => {
    this._savedPresets = loadSavedPresets();
  };

  connectedCallback(): void {
    super.connectedCallback();
    this._draftQuery = this.filter.q;
    this._lastPropQ = this.filter.q;
    this._savedPresets = loadSavedPresets();
    if (typeof window !== "undefined") {
      window.addEventListener("nh-user-changed", this._onUserChanged);
    }
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    if (typeof window !== "undefined") {
      window.removeEventListener("nh-user-changed", this._onUserChanged);
    }
    if (this._debounceTimer) { clearTimeout(this._debounceTimer); this._debounceTimer = null; }
  }

  protected willUpdate(): void {
    if (this.filter.q !== this._lastPropQ) {
      this._lastPropQ = this.filter.q;
      this._draftQuery = this.filter.q;
    }
  }

  focusSearch(): void {
    const input = this.querySelector<HTMLInputElement>(".nh-logs-filter__search-input");
    input?.focus();
    input?.select();
  }

  private _emit(next: LogsFilterState, immediate = true): void {
    this.filter = next;
    this._lastPropQ = next.q;
    this.dispatchEvent(new CustomEvent("nh-logs-filter-change", { bubbles: true, detail: { filter: next, immediate } }));
  }

  private _patch(patch: Partial<LogsFilterState>, immediate = true): void {
    this._emit({ ...this.filter, ...patch }, immediate);
  }

  private _onSearchInput(val: string): void {
    this._draftQuery = val;
    if (this._debounceTimer) clearTimeout(this._debounceTimer);
    if (this.debounceMs <= 0) { this._patch({ q: val }, true); return; }
    this._debounceTimer = setTimeout(() => {
      this._debounceTimer = null;
      this._patch({ q: val }, true);
    }, this.debounceMs);
  }

  private _onSearchKeydown(e: KeyboardEvent): void {
    if (e.isComposing) return;
    if (e.key === "Enter") {
      e.preventDefault();
      if (this._debounceTimer) { clearTimeout(this._debounceTimer); this._debounceTimer = null; }
      this._patch({ q: this._draftQuery }, true);
    } else if (e.key === "Escape") {
      if (this._draftQuery) {
        e.preventDefault();
        if (this._debounceTimer) { clearTimeout(this._debounceTimer); this._debounceTimer = null; }
        this._draftQuery = "";
        this._patch({ q: "" }, true);
      } else {
        (e.target as HTMLInputElement).blur();
      }
    }
  }

  private _toggleOutcome(value: string): void {
    if (value === "all") { this._patch({ outcomes: [] }); return; }
    const cur = this.filter.outcomes;
    this._patch({ outcomes: cur.includes(value) ? cur.filter((x) => x !== value) : [...cur, value] });
  }

  private _outcomeCount(value: string): number | undefined {
    if (this.viewMode !== "requests") {
      return value === "all" && this.filter.outcomes.length === 0 && this.totalCount > 0 ? this.totalCount : undefined;
    }
    if (!this.facets) return undefined;
    if (value === "all") return typeof this.facets.total === "number" ? this.facets.total : undefined;
    const buckets = this.facets.outcomes ?? [];
    if (value === "200") return buckets.filter((b) => b.value === "success" || b.value === "200").reduce((a, b) => a + b.count, 0);
    if (value === "gate_blocked_only") return buckets.filter((b) => b.value === "gate_blocked_all" || b.value === "gate_blocked_only").reduce((a, b) => a + b.count, 0);
    return buckets.find((b) => b.value === value)?.count ?? 0;
  }

  private _applyPreset(preset: LogsFilterPreset): void {
    this._draftQuery = preset.patch.q ?? "";
    this._emit({ ...createEmptyLogsFilter(), ...preset.patch, outcomes: [...(preset.patch.outcomes ?? [])] }, true);
  }

  private _saveCurrentPreset(): void {
    const name = this._newPresetName.trim();
    if (!name) return;
    const next = [...this._savedPresets, { id: `custom-${Date.now()}`, name, patch: { ...this.filter, outcomes: [...this.filter.outcomes] } }];
    this._savedPresets = next;
    persistSavedPresets(next);
    this._newPresetName = "";
  }

  private _resetAll(): void {
    if (this._debounceTimer) { clearTimeout(this._debounceTimer); this._debounceTimer = null; }
    const empty = createEmptyLogsFilter();
    this._draftQuery = "";
    this.filter = empty;
    this._lastPropQ = "";
    this.dispatchEvent(new CustomEvent("nh-logs-filter-reset", { bubbles: true, detail: { filter: empty } }));
  }

  private _removePill(pill: ActiveFilterPill): void {
    const next = removeActiveFilterPill(this.filter, pill);
    if (pill.key === "q") this._draftQuery = "";
    this._emit(next, true);
  }

  render() {
    const f = this.filter;
    const pills = buildActiveFilterPills(f, this.catalog);
    const advCount = countAdvancedFilters(f);
    const timeVal = TIME_PRESETS.some((p) => p.value === f.since) ? f.since : "";
    const unit = this.viewMode === "turns" ? "lượt" : this.viewMode === "sessions" ? "session" : "dòng";

    return html`<div class="nh-logs-filter">
      <div class="nh-logs-filter__top">
        <nh-segmented
          size="sm"
          label="Khoảng thời gian"
          .options=${TIME_PRESETS}
          .value=${timeVal}
          @nh-change=${(e: CustomEvent<{ value: string }>) => this._patch({ since: e.detail.value, until: "" })}
        ></nh-segmented>
        <div class="nh-logs-filter__top-right">
          ${renderPresetDropdown({
            savedPresets: this._savedPresets,
            newPresetName: this._newPresetName,
            onApply: (p) => this._applyPreset(p),
            onDelete: (id) => { this._savedPresets = this._savedPresets.filter((p) => p.id !== id); persistSavedPresets(this._savedPresets); },
            onNameInput: (n) => { this._newPresetName = n; },
            onSave: () => this._saveCurrentPreset(),
          })}
        </div>
      </div>

      <search class="nh-logs-filter__primary" aria-label="Tìm kiếm và lọc nhật ký">
        <div class="nh-logs-filter__search">
          <span class="nh-logs-filter__search-icon" aria-hidden="true">${icons.search(15)}</span>
          <input
            type="search"
            class="nh-logs-filter__search-input"
            placeholder="Tìm request_id, trace, session, model, provider, leg, lỗi... (nhấn /)"
            aria-label="Tìm kiếm nhật ký"
            .value=${this._draftQuery}
            autocorrect="off"
            autocapitalize="none"
            spellcheck="false"
            @input=${(e: Event) => this._onSearchInput((e.target as HTMLInputElement).value)}
            @keydown=${(e: KeyboardEvent) => this._onSearchKeydown(e)}
          />
          <kbd class="nh-logs-filter__kbd" aria-hidden="true">/</kbd>
        </div>

        <div class="nh-logs-filter__chips" role="group" aria-label="Lọc kết quả (chọn nhiều)">
          ${OUTCOME_CHIPS.map((c) => {
            const pressed = c.value === "all" ? f.outcomes.length === 0 : f.outcomes.includes(c.value);
            const cnt = this._outcomeCount(c.value);
            return html`<button type="button" class="nh-quick-filter__chip nh-logs-filter__chip" aria-pressed=${pressed ? "true" : "false"} @click=${() => this._toggleOutcome(c.value)}>
              ${pressed ? html`<span aria-hidden="true">✓</span>` : nothing}
              <span>${c.label}${cnt !== undefined ? ` (${cnt})` : ""}</span>
            </button>`;
          })}
        </div>
      </search>

      <div class="nh-logs-filter__triage" role="group" aria-label="Cờ phân loại nhanh">
        ${DOMAIN_TOGGLES.map((t) => {
          const active = f[t.key];
          const cnt = this.facets?.counters?.[t.counterKey];
          return html`<button type="button" class="nh-logs-filter__toggle" aria-pressed=${active ? "true" : "false"} @click=${() => this._patch({ [t.key]: !active } as Partial<LogsFilterState>)}>
            ${active ? html`<span aria-hidden="true">✓</span>` : nothing}
            <span>${t.label}${typeof cnt === "number" && cnt > 0 ? ` (${cnt})` : ""}</span>
          </button>`;
        })}
      </div>

      ${pills.length > 0
        ? html`<div class="nh-logs-filter__pills" aria-label="Bộ lọc đang áp dụng">
            <div class="nh-logs-filter__pills-list">
              ${pills.map((p) => html`<span class=${`nh-logs-filter__pill nh-logs-filter__pill--${p.tone || "default"}`}>
                <span>${p.label}</span>
                <button type="button" class="nh-logs-filter__pill-x" aria-label=${`Gỡ lọc ${p.label}`} @click=${() => this._removePill(p)}>${icons.x(11)}</button>
              </span>`)}
            </div>
            <div class="nh-logs-filter__meta">
              <span>Đang hiện ${this.shownCount}/${this.totalCount} ${unit}</span>
              <button type="button" class="nh-quick-filter__reset nh-logs-filter__reset" @click=${() => this._resetAll()}>
                <span aria-hidden="true">✕</span><span>Đặt lại tất cả</span>
              </button>
            </div>
          </div>`
        : nothing}

      <nh-collapsible
        variant="details"
        heading="Bộ lọc nâng cao"
        ?open=${this.advancedOpen}
        badge-text=${advCount > 0 ? `${advCount} đang lọc` : ""}
        badge-variant=${advCount > 0 ? "info" : "neutral"}
        @nh-toggle=${(e: CustomEvent<{ open: boolean }>) => { this.advancedOpen = Boolean(e.detail?.open); }}
        .body=${renderAdvancedFiltersPanel({ filter: f, facets: this.facets, catalog: this.catalog, viewMode: this.viewMode, onPatch: (p) => this._patch(p, true) })}
      ></nh-collapsible>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-logs-filter-bar": NhLogsFilterBar;
  }
}
