export const nhPopoverStyles = /* css */ `
.nh-popover {
  display: inline-flex;
  position: relative;
}

.nh-popover__trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.375rem;
  min-inline-size: 1.5rem;
  min-block-size: 2rem;
  padding-inline: 0.75rem;
  padding-block: 0.25rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.2;
  cursor: pointer;
  transition:
    background-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-popover__trigger--sm {
  min-block-size: 1.75rem;
  padding-inline: 0.5rem;
  font-size: 0.75rem;
}

.nh-popover__trigger--ghost {
  background: transparent;
  border-color: transparent;
  color: var(--muted);
}

.nh-popover__trigger--ghost:hover:not(:disabled) {
  background: var(--surface-muted);
  color: var(--text);
}

.nh-popover__trigger--primary {
  background: var(--accent-fill);
  border-color: var(--accent-fill);
  color: #ffffff;
}

.nh-popover__trigger--icon-only {
  min-inline-size: 1.75rem;
  padding-inline: 0;
}

.nh-popover__trigger:hover:not(:disabled):not(.nh-popover__trigger--ghost):not(.nh-popover__trigger--primary) {
  background: var(--surface-muted);
}

.nh-popover__trigger[aria-expanded="true"] {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-text);
}

.nh-popover__trigger:disabled {
  opacity: 0.55;
  cursor: default;
}

.nh-popover__trigger:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 1px;
  border-color: var(--accent);
}

.nh-popover__trigger-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1rem;
  block-size: 1rem;
}

.nh-popover__panel {
  margin: 0;
  padding: 0.375rem;
  border-radius: var(--radius-inner, 10px);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  box-shadow: var(--shadow);
  min-inline-size: 12.5rem;
  max-inline-size: min(17.5rem, calc(100vw - 1rem));
  max-block-size: min(20rem, calc(100dvh - 2rem));
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: var(--scrollbar-thumb) transparent;
  opacity: 0;
  transition-property: opacity, transform, display, overlay;
  transition-duration: var(--dur-fast, 120ms);
  transition-timing-function: var(--ease-in, ease);
  transition-behavior: allow-discrete;
}

.nh-popover__panel--dropdown {
  min-inline-size: 14rem;
  max-inline-size: min(20rem, calc(100vw - 1rem));
}

.nh-popover__panel--tooltip {
  min-inline-size: 0;
  max-inline-size: 15rem;
  padding: 0.375rem 0.625rem;
  border-radius: var(--radius-control, 8px);
  background: #0f172a;
  border-color: #334155;
  color: #e2e8f0;
  font-size: 0.6875rem;
  line-height: 1.4;
}

@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) .nh-popover__panel--tooltip {
    background: var(--surface-muted);
    color: var(--text);
  }
}
:root[data-theme="dark"] .nh-popover__panel--tooltip {
  background: var(--surface-muted);
  color: var(--text);
}

@media (prefers-reduced-motion: no-preference) {
  .nh-popover__panel:not(:popover-open):not([data-open]) {
    transform: translateY(-0.25rem);
  }
}

.nh-popover__panel:is(:popover-open, .\\:popover-open, [data-open]) {
  display: block;
  opacity: 1;
  transform: translateY(0);
  transition-duration: var(--dur-fast, 120ms);
  transition-timing-function: var(--ease-out, ease-out);
}

@starting-style {
  .nh-popover__panel:is(:popover-open, .\\:popover-open, [data-open]) {
    opacity: 0;
    transform: translateY(-0.25rem);
  }
}

@supports (position-area: block-end) {
  .nh-popover__panel {
    inset: auto;
    margin: 0;
    margin-block-start: 0.375rem;
    position-area: block-end span-inline-end;
    position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;
  }
  .nh-popover__panel--end {
    position-area: block-end span-inline-start;
  }
}

@supports not (position-area: block-end) {
  .nh-popover__panel {
    position: fixed;
    inset: auto;
    margin: 0;
    z-index: 70;
  }
}

.nh-popover__search {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.25rem 0.5rem;
  margin-block-end: 0.375rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control, 8px);
  background: var(--surface);
}

.nh-popover__search-input {
  inline-size: 100%;
  min-inline-size: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 0.75rem;
  line-height: 1.4;
  outline: none;
}

.nh-popover__menu {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
}

.nh-popover__separator {
  border: 0;
  border-top: 1px solid var(--border);
  margin: 0.25rem 0;
}

.nh-popover__item {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  inline-size: 100%;
  min-block-size: 2rem;
  padding: 0.375rem 0.5rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 0.8125rem;
  font-weight: 500;
  line-height: 1.3;
  text-align: start;
  cursor: pointer;
}

.nh-popover__item--two-line {
  min-block-size: 2.375rem;
  align-items: flex-start;
}

.nh-popover__item:hover:not([aria-disabled="true"]),
.nh-popover__item:focus-visible:not([aria-disabled="true"]) {
  background: var(--surface-muted);
  outline: none;
}

.nh-popover__item:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}

.nh-popover__item--danger {
  color: var(--error-strong);
}

.nh-popover__item[aria-disabled="true"] {
  color: var(--faint);
  cursor: not-allowed;
}

.nh-popover__item-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1rem;
  block-size: 1rem;
  flex-shrink: 0;
}

.nh-popover__item-text {
  display: flex;
  flex-direction: column;
  min-inline-size: 0;
  flex: 1;
}

.nh-popover__item-label {
  font-size: 0.75rem;
  font-weight: 600;
}

.nh-popover__item-desc {
  font-size: 0.625rem;
  color: var(--muted);
  font-weight: 400;
}

.nh-popover__check {
  margin-inline-start: auto;
  color: var(--accent);
  font-weight: 700;
}

.nh-popover__empty {
  margin: 0;
  padding: 0.5rem;
  font-size: 0.75rem;
  color: var(--muted);
  text-align: center;
}

@media (pointer: coarse) {
  .nh-popover__trigger,
  .nh-popover__trigger--sm,
  .nh-popover__item {
    min-block-size: 2.75rem;
  }
  .nh-popover__trigger--icon-only {
    min-inline-size: 2.75rem;
  }
}

@media (max-width: 640px) {
  .nh-popover__search-input {
    font-size: max(1rem, 1em);
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-popover__trigger,
  .nh-popover__panel {
    transition-duration: var(--dur-fast, 120ms);
    transform: none;
  }
}

@media (forced-colors: active) {
  .nh-popover__panel {
    border: 1px solid CanvasText;
  }
  .nh-popover__trigger:focus-visible,
  .nh-popover__item:focus-visible {
    outline: 2px solid Highlight;
  }
}
`;
