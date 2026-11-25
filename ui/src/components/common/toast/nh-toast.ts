import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { ToastTimerPool } from "./nh-toast.timer";
import type { NhToastInput, NhToastItem, NhToastVariant } from "./nh-toast.types";

@customElement("nh-toast")
export class NhToast extends LitElement {
  @property({ type: Number }) maxVisible = 0;
  @property({ type: Number }) defaultDurationMs = 8000;

  @state() private _toasts: NhToastItem[] = [];
  @state() private _liveMessage = "";

  private _seq = 0;
  private _pendingQueue: Array<{ input: NhToastInput; id: string }> = [];
  private _timers = new ToastTimerPool();
  private _modalObserver: MutationObserver | null = null;
  private _returnFocusEl: HTMLElement | null = null;

  get toasts(): NhToastItem[] {
    return this._toasts;
  }

  protected override createRenderRoot() {
    return this;
  }

  override connectedCallback(): void {
    super.connectedCallback();
    document.addEventListener("close", this._onDocumentDialogClose, true);
    if (typeof MutationObserver !== "undefined" && document.body) {
      this._modalObserver = new MutationObserver(() => {
        if (!this._isModalOpen() && this._pendingQueue.length > 0) this._flushPendingQueue();
      });
      this._modalObserver.observe(document.body, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeFilter: ["open"],
      });
    }
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    document.removeEventListener("close", this._onDocumentDialogClose, true);
    this._modalObserver?.disconnect();
    this._modalObserver = null;
    this._timers.clearAll();
  }

  push(input: NhToastInput): string {
    const id = input.id ?? `toast-${++this._seq}`;
    if (this._isModalOpen()) {
      this._pendingQueue.push({ input, id });
      return id;
    }
    this._enqueueVisible(input, id);
    return id;
  }

  dismiss(id: string, reason: "manual" | "timeout" | "overflow" = "manual"): void {
    this._pendingQueue = this._pendingQueue.filter((q) => q.id !== id);
    const idx = this._toasts.findIndex((t) => t.id === id);
    if (idx === -1) return;

    const removed = this._toasts[idx];
    const cardEl = this._findCardEl(id);
    const hadFocus = Boolean(
      reason === "manual" && cardEl && document.activeElement && cardEl.contains(document.activeElement),
    );

    this._timers.clear(id);
    const nextToasts = this._toasts.filter((t) => t.id !== id);
    this._toasts = nextToasts;
    this.dispatchEvent(new CustomEvent("nh-toast-dismiss", { detail: { id, reason }, bubbles: true }));

    if (hadFocus) {
      void this.updateComplete.then(() => {
        if (nextToasts.length > 0) {
          const target = nextToasts[Math.min(idx, nextToasts.length - 1)];
          const nextBtn = this._findCardEl(target.id)?.querySelector(".nh-toast__close") as HTMLElement | null;
          nextBtn?.focus();
        } else {
          const returnTarget = removed.triggerEl?.isConnected
            ? removed.triggerEl
            : this._returnFocusEl?.isConnected ? this._returnFocusEl : null;
          returnTarget?.focus();
          this._returnFocusEl = null;
        }
      });
    }
  }

  dismissAll(): void {
    const count = this._toasts.length;
    this._timers.clearAll();
    this._pendingQueue = [];
    if (count === 0) return;

    const hadFocus = Boolean(document.activeElement && this.contains(document.activeElement));
    this._toasts = [];
    this.dispatchEvent(new CustomEvent("nh-toast-clear", { detail: { count }, bubbles: true }));

    if (hadFocus && this._returnFocusEl?.isConnected) {
      void this.updateComplete.then(() => {
        this._returnFocusEl?.focus();
        this._returnFocusEl = null;
      });
    }
  }

  protected override updated(): void {
    const stack = this.querySelector(".nh-toast__stack") as HTMLElement | null;
    if (!stack) return;
    if (this._toasts.length > 0) {
      stack.setAttribute("data-open", "");
      try {
        if (typeof stack.showPopover === "function" && !stack.matches(":popover-open")) stack.showPopover();
      } catch { /* Fallback [data-open] */ }
    } else {
      stack.removeAttribute("data-open");
      try {
        if (typeof stack.hidePopover === "function" && stack.matches(":popover-open")) stack.hidePopover();
      } catch { /* Ignored */ }
    }
  }

  private _findCardEl(id: string): HTMLElement | null {
    return (
      Array.from(this.querySelectorAll<HTMLElement>(".nh-toast")).find(
        (el) => el.getAttribute("data-toast-id") === id,
      ) ?? null
    );
  }

  private _isModalOpen(): boolean {
    return Boolean(document.querySelector("dialog:modal, dialog[open]"));
  }

  private _onDocumentDialogClose = (): void => {
    if (!this._isModalOpen() && this._pendingQueue.length > 0) this._flushPendingQueue();
  };

  private _flushPendingQueue(): void {
    for (const { input, id } of this._pendingQueue.splice(0)) this._enqueueVisible(input, id);
  }

  private _enqueueVisible(input: NhToastInput, id: string): void {
    if (this._toasts.length === 0 && !this._returnFocusEl) {
      const active = document.activeElement as HTMLElement | null;
      if (active && !this.contains(active) && active !== document.body) this._returnFocusEl = active;
    }
    if (this.maxVisible > 0 && this._toasts.length >= this.maxVisible) {
      const nonErr = this._toasts.findIndex((t) => t.variant !== "error");
      this.dismiss(this._toasts[nonErr >= 0 ? nonErr : 0].id, "overflow");
    }

    const variant: NhToastVariant = input.variant ?? "info";
    const durationMs = variant === "error" ? 0 : (input.durationMs ?? this.defaultDurationMs);
    const item: NhToastItem = {
      id,
      variant,
      title: input.title,
      description: input.description ?? "",
      actionLabel: input.actionLabel,
      durationMs,
      triggerEl: input.triggerEl ?? null,
    };

    this._toasts = [...this._toasts, item];
    this._announce(item);
    if (durationMs > 0) this._timers.start(id, durationMs, (tid) => this.dismiss(tid, "timeout"));
  }

  private _announce(item: NhToastItem): void {
    const base = item.description ? `${item.title}. ${item.description}` : item.title;
    const msg = item.actionLabel ? `${base}. Có hành động` : base;
    this._liveMessage = msg;
    const doc = document as unknown as { ariaNotify?: (m: string) => void };
    if (typeof doc.ariaNotify === "function") doc.ariaNotify(msg);
  }

  private _onFocusOut(e: FocusEvent, id: string): void {
    const card = e.currentTarget as HTMLElement;
    if (e.relatedTarget instanceof Node && card.contains(e.relatedTarget)) return;
    this._timers.resume(id, "focus", (tid) => this.dismiss(tid, "timeout"));
  }

  protected override render() {
    return html`
      <div class="nh-toast__live" aria-live="polite" aria-atomic="true">${this._liveMessage}</div>
      <div class="nh-toast__stack" popover="manual" role="region" aria-label="Thông báo">
        ${this._toasts.length >= 2
          ? html`<button type="button" class="nh-toast__clear-all" @click=${() => this.dismissAll()}>Tắt hết</button>`
          : nothing}
        ${this._toasts.map(
          (t) => html`
            <div
              class=${`nh-toast nh-toast--${t.variant}`}
              data-toast-id=${t.id}
              @focusin=${() => this._timers.pause(t.id, "focus")}
              @focusout=${(e: FocusEvent) => this._onFocusOut(e, t.id)}
              @pointerenter=${() => this._timers.pause(t.id, "hover")}
              @pointerleave=${() => this._timers.resume(t.id, "hover", (tid) => this.dismiss(tid, "timeout"))}
            >
              <div class="nh-toast__body">
                <p class="nh-toast__title">${t.title}</p>
                ${t.description ? html`<p class="nh-toast__desc">${t.description}</p>` : nothing}
                ${t.actionLabel
                  ? html`<button type="button" class="nh-toast__action" @click=${() =>
                      this.dispatchEvent(new CustomEvent("nh-toast-action", { detail: { id: t.id }, bubbles: true }))}>${t.actionLabel}</button>`
                  : nothing}
              </div>
              <button
                type="button"
                class="nh-toast__close"
                aria-label="Đóng thông báo"
                @click=${() => this.dismiss(t.id, "manual")}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M18 6 6 18" /><path d="m6 6 12 12" />
                </svg>
              </button>
            </div>
          `,
        )}
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-toast": NhToast;
  }
}
