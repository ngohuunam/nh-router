import { LitElement, html, nothing, type TemplateResult } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";
import { filterPopoverItems, focusPopoverItemByOffset, handlePopoverArrowNav, renderPopoverMenuItems, renderPopoverSearch } from "./nh-popover.helpers";
import {
  positionPopoverFallback,
  supportsFocusGroup,
  supportsInterestFor,
  supportsInvokerCommands,
  supportsPopoverHint,
} from "./nh-popover.positioning";
import type { NhPopoverItem, NhPopoverMode, NhPopoverPlacement } from "./nh-popover.types";

let popoverSeq = 0;

@customElement("nh-popover")
export class NhPopover extends LitElement {
  @property({ type: String }) mode: NhPopoverMode = "menu";
  @property({ type: String, attribute: "trigger-label" }) triggerLabel = "";
  @property({ type: String, attribute: "trigger-variant" }) triggerVariant: "primary" | "secondary" | "ghost" = "secondary";
  @property({ type: String, attribute: "trigger-size" }) triggerSize: "md" | "sm" = "sm";
  @property({ attribute: false }) triggerIcon: TemplateResult | null = null;
  @property({ type: Boolean, attribute: "icon-only" }) iconOnly = false;
  @property({ type: String, attribute: "aria-label" }) ariaLabel = "";
  @property({ type: Boolean }) disabled = false;
  @property({ attribute: false }) items: NhPopoverItem[] = [];
  @property({ type: String, attribute: "tooltip-text" }) tooltipText = "";
  @property({ type: Boolean }) searchable = false;
  @property({ type: String, attribute: "search-placeholder" }) searchPlaceholder = "Tìm nhanh...";
  @property({ type: String, attribute: "popover-id" }) popoverId = "";
  @property({ type: String }) placement: NhPopoverPlacement = "bottom-end";
  @property({ attribute: false }) body: TemplateResult | null = null;

  @state() private _open = false;
  @state() private _query = "";

  private readonly _uid = ++popoverSeq;
  private _enterViaKeyboard = false;
  private _hoverTimer: ReturnType<typeof setTimeout> | null = null;
  private _openedViaPointer = false;

  protected createRenderRoot() { return this; }
  private get _triggerId(): string { return `nh-pop-trg-${this._uid}`; }
  private get _panelId(): string { return this.popoverId || `nh-pop-pnl-${this._uid}`; }
  private get _panelEl(): HTMLElement | null { return this.querySelector<HTMLElement>(".nh-popover__panel"); }
  private get _triggerEl(): HTMLButtonElement | null { return this.querySelector<HTMLButtonElement>(".nh-popover__trigger"); }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    if (this._hoverTimer) clearTimeout(this._hoverTimer);
    document.removeEventListener("keydown", this._onDocEsc);
    document.removeEventListener("click", this._onDocOutsideClick);
  }

  open(): void {
    const panel = this._panelEl;
    if (!panel || this.disabled || this._open) return;
    const p = panel as HTMLElement & { showPopover?: (o?: { source?: Element }) => void };
    if (typeof p.showPopover === "function") {
      try { p.showPopover({ source: this._triggerEl ?? undefined }); } catch { this._setOpenFallback(true); }
    } else {
      this._setOpenFallback(true);
    }
  }

  close(restoreFocus = false): void {
    const panel = this._panelEl;
    if (!panel || !this._open) return;
    if (restoreFocus) this._triggerEl?.focus({ focusVisible: !this._openedViaPointer } as FocusOptions);
    const p = panel as HTMLElement & { hidePopover?: () => void };
    if (typeof p.hidePopover === "function") {
      try { p.hidePopover(); } catch { this._setOpenFallback(false); }
    } else {
      this._setOpenFallback(false);
    }
  }

  toggle(): void { if (this._open) this.close(); else this.open(); }

  private _setOpenFallback(next: boolean): void {
    const panel = this._panelEl;
    if (!panel) return;
    this._open = next;
    if (next) {
      panel.setAttribute("data-open", "");
      if (this._triggerEl) positionPopoverFallback(this._triggerEl, panel, this.placement);
      document.addEventListener("keydown", this._onDocEsc);
      document.addEventListener("click", this._onDocOutsideClick);
      this._afterOpen();
    } else {
      panel.removeAttribute("data-open");
      this._query = "";
      document.removeEventListener("keydown", this._onDocEsc);
      document.removeEventListener("click", this._onDocOutsideClick);
    }
    this.dispatchEvent(new CustomEvent("nh-popover-toggle", { bubbles: true, detail: { open: next } }));
  }

  private _afterOpen(): void {
    if (this.mode === "dropdown" && (this.searchable || this.items.length > 8)) {
      queueMicrotask(() => this.querySelector<HTMLInputElement>(".nh-popover__search-input")?.focus());
    } else if (this._enterViaKeyboard && this.mode !== "tooltip") {
      this._enterViaKeyboard = false;
      queueMicrotask(() => focusPopoverItemByOffset(this, 0));
    }
  }

  private _onDocEsc = (e: KeyboardEvent): void => {
    if (e.key === "Escape" && this._open) { e.stopPropagation(); this.close(true); }
  };

  private _onDocOutsideClick = (e: MouseEvent): void => {
    if (this._open && !this.contains(e.target as Node)) this.close();
  };

  private _onToggle = (e: Event): void => {
    const isOpen = (e as Event & { newState?: string }).newState === "open";
    this._open = isOpen;
    if (isOpen) {
      if (this._triggerEl && this._panelEl) positionPopoverFallback(this._triggerEl, this._panelEl, this.placement);
      this._afterOpen();
    } else {
      this._query = "";
    }
    this.dispatchEvent(new CustomEvent("nh-popover-toggle", { bubbles: true, detail: { open: isOpen } }));
  };

  private _onBeforeToggle = (e: Event): void => {
    const panel = this._panelEl as (HTMLElement & { popover?: string }) | null;
    if (this.mode === "tooltip" && (e as Event & { newState?: string }).newState === "open" && panel && !supportsPopoverHint()) {
      panel.popover = "auto";
    }
  };

  private _onTriggerClick = (e: MouseEvent): void => {
    if (this.disabled) return;
    if (this.mode === "tooltip") { if (!supportsInterestFor()) this.toggle(); return; }
    this._openedViaPointer = e.detail !== 0;
    if (e.detail === 0) this._enterViaKeyboard = true;
    if (!supportsInvokerCommands() || typeof (this._panelEl as HTMLElement & { showPopover?: unknown })?.showPopover !== "function") {
      e.preventDefault();
      this.toggle();
    }
  };

  private _onTriggerKeydown = (e: KeyboardEvent): void => {
    if (this.disabled || this.mode === "tooltip" || e.key !== "ArrowDown") return;
    e.preventDefault();
    this._openedViaPointer = false;
    this._enterViaKeyboard = true;
    if (!this._open) this.open(); else focusPopoverItemByOffset(this, 0);
  };

  private _onTriggerMouseEnter = (): void => {
    if (this.mode !== "tooltip" || supportsInterestFor()) return;
    if (this._hoverTimer) clearTimeout(this._hoverTimer);
    this._hoverTimer = setTimeout(() => { this._hoverTimer = null; this.open(); }, 300);
  };

  private _onTriggerMouseLeave = (): void => {
    if (this.mode !== "tooltip" || supportsInterestFor()) return;
    if (this._hoverTimer) { clearTimeout(this._hoverTimer); this._hoverTimer = null; }
    this.close();
  };

  private _onMenuKeydown = (e: KeyboardEvent): void => {
    if (e.key === "Escape") { e.stopPropagation(); this.close(true); return; }
    if (e.key === "Tab") { this.close(); return; }
    if (this.mode === "menu" && supportsFocusGroup()) return;
    if (handlePopoverArrowNav(this, e.key)) e.preventDefault();
  };

  private _selectItem = (item: NhPopoverItem): void => {
    if (item.disabled) return;
    this.dispatchEvent(new CustomEvent("nh-popover-select", { bubbles: true, detail: { id: item.id, item } }));
    if (!item.keepOpen) this.close(true);
  };

  render() {
    const isMenu = this.mode === "menu";
    const isTooltip = this.mode === "tooltip";
    const showSearch = this.mode === "dropdown" && (this.searchable || this.items.length > 8);
    const filtered = filterPopoverItems(this.items, this._query);
    const fallbackMenuRole = isMenu && !supportsFocusGroup();
    const triggerCls = [
      "nh-popover__trigger",
      `nh-popover__trigger--${this.triggerVariant}`,
      this.triggerSize === "sm" ? "nh-popover__trigger--sm" : "",
      this.iconOnly ? "nh-popover__trigger--icon-only" : "",
    ].filter(Boolean).join(" ");

    return html`<div class="nh-popover">
      <button
        id=${this._triggerId}
        type="button"
        class=${triggerCls}
        ?disabled=${this.disabled}
        aria-label=${ifDefined(this.ariaLabel || undefined)}
        aria-haspopup=${ifDefined(isMenu ? "menu" : isTooltip ? undefined : "true")}
        aria-expanded=${ifDefined(isTooltip ? undefined : String(this._open))}
        aria-describedby=${ifDefined(isTooltip ? this._panelId : undefined)}
        commandfor=${ifDefined(isTooltip ? undefined : this._panelId)}
        command=${ifDefined(isTooltip ? undefined : "toggle-popover")}
        interestfor=${ifDefined(isTooltip ? this._panelId : undefined)}
        @pointerdown=${() => { this._openedViaPointer = true; this._enterViaKeyboard = false; }}
        @click=${this._onTriggerClick}
        @keydown=${this._onTriggerKeydown}
        @mouseenter=${this._onTriggerMouseEnter}
        @mouseleave=${this._onTriggerMouseLeave}
        @focusin=${() => { if (isTooltip && !supportsInterestFor()) this.open(); }}
        @focusout=${() => { if (isTooltip && !supportsInterestFor()) this.close(); }}
      >
        ${this.triggerIcon ? html`<span class="nh-popover__trigger-icon" aria-hidden="true">${this.triggerIcon}</span>` : nothing}
        ${!this.iconOnly && this.triggerLabel ? html`<span>${this.triggerLabel}</span>` : nothing}
      </button>
      <div
        id=${this._panelId}
        class=${`nh-popover__panel nh-popover__panel--${this.mode} ${this.placement === "bottom-end" ? "nh-popover__panel--end" : ""}`}
        popover=${isTooltip ? "hint" : "auto"}
        role=${ifDefined(isTooltip ? "tooltip" : undefined)}
        @toggle=${this._onToggle}
        @beforetoggle=${this._onBeforeToggle}
        @keydown=${this._onMenuKeydown}
      >
        ${isTooltip
          ? html`<span>${this.tooltipText}</span>`
          : html`${showSearch
                ? renderPopoverSearch(this.searchPlaceholder, this._query, (val) => {
                    this._query = val;
                    this.dispatchEvent(new CustomEvent("nh-popover-search", { bubbles: true, detail: { query: this._query } }));
                  })
                : nothing}
              ${this.body ?? html`<div class="nh-popover__menu" focusgroup=${ifDefined(isMenu ? "menu nomemory" : undefined)} role=${ifDefined(fallbackMenuRole ? "menu" : undefined)} aria-labelledby=${this._triggerId}>
                ${renderPopoverMenuItems(filtered, fallbackMenuRole, this._selectItem)}
              </div>`}`}
      </div>
    </div>`;
  }
}

declare global { interface HTMLElementTagNameMap { "nh-popover": NhPopover; } }
