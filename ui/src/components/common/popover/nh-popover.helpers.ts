import { html, nothing } from "lit";
import { ifDefined } from "lit/directives/if-defined.js";
import { icons } from "../../../lib/icons";
import type { NhPopoverItem } from "./nh-popover.types";

export function filterPopoverItems(items: NhPopoverItem[], query: string): NhPopoverItem[] {
  const q = query.trim().toLowerCase();
  if (!q) return items;
  return items.filter(
    (item) =>
      !item.separator &&
      (item.label.toLowerCase().includes(q) || (item.description || "").toLowerCase().includes(q)),
  );
}

export function focusPopoverItemByOffset(host: HTMLElement, index: number): void {
  const buttons = Array.from(host.querySelectorAll<HTMLButtonElement>(".nh-popover__item")).filter(
    (b) => !b.disabled && b.getAttribute("aria-disabled") !== "true",
  );
  if (buttons.length === 0) return;
  const idx = ((index % buttons.length) + buttons.length) % buttons.length;
  buttons[idx]?.focus();
}

export function handlePopoverArrowNav(host: HTMLElement, key: string): boolean {
  if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(key)) return false;
  const buttons = Array.from(host.querySelectorAll<HTMLButtonElement>(".nh-popover__item")).filter(
    (b) => !b.disabled && b.getAttribute("aria-disabled") !== "true",
  );
  if (!buttons.length) return false;
  const cur = buttons.indexOf(document.activeElement as HTMLButtonElement);
  if (key === "Home") focusPopoverItemByOffset(host, 0);
  else if (key === "End") focusPopoverItemByOffset(host, buttons.length - 1);
  else if (key === "ArrowDown") focusPopoverItemByOffset(host, cur < 0 ? 0 : cur + 1);
  else if (key === "ArrowUp") focusPopoverItemByOffset(host, cur < 0 ? buttons.length - 1 : cur - 1);
  return true;
}

export function renderPopoverSearch(placeholder: string, query: string, onInput: (value: string) => void) {
  return html`<search class="nh-popover__search">
    <span class="nh-popover__trigger-icon" aria-hidden="true">${icons.search(14)}</span>
    <input
      type="search"
      class="nh-popover__search-input"
      placeholder=${placeholder}
      aria-label=${placeholder}
      .value=${query}
      autocorrect="off"
      autocapitalize="none"
      spellcheck="false"
      @input=${(e: Event) => onInput((e.target as HTMLInputElement).value)}
    />
  </search>`;
}

export function renderPopoverMenuItems(
  items: NhPopoverItem[],
  fallbackMenuRole: boolean,
  onSelect: (item: NhPopoverItem) => void,
) {
  if (items.length === 0) {
    return html`<p class="nh-popover__empty">Không có mục phù hợp</p>`;
  }
  return items.map((item) =>
    item.separator
      ? html`<hr class="nh-popover__separator" />`
      : html`<button
          type="button"
          class=${`nh-popover__item ${item.description ? "nh-popover__item--two-line" : ""} ${item.danger ? "nh-popover__item--danger" : ""}`}
          role=${ifDefined(item.checked !== undefined ? "menuitemcheckbox" : fallbackMenuRole ? "menuitem" : undefined)}
          aria-checked=${ifDefined(item.checked !== undefined ? String(item.checked) : undefined)}
          aria-disabled=${ifDefined(item.disabled ? "true" : undefined)}
          @click=${() => onSelect(item)}
        >
          ${item.icon ? html`<span class="nh-popover__item-icon" aria-hidden="true">${item.icon}</span>` : nothing}
          <span class="nh-popover__item-text">
            <span class="nh-popover__item-label">${item.label}</span>
            ${item.description || item.disabledReason
              ? html`<span class="nh-popover__item-desc">${item.disabled && item.disabledReason ? item.disabledReason : item.description}</span>`
              : nothing}
          </span>
          ${item.checked ? html`<span class="nh-popover__check" aria-hidden="true">${icons.check(14)}</span>` : nothing}
        </button>`,
  );
}
