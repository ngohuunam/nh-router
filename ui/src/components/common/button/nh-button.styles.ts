export const nhButtonStyles = `
.nh-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.375rem;
  min-inline-size: 1.5rem;
  min-block-size: 2rem;
  padding-inline: 0.875rem;
  padding-block: 0.25rem;
  border-radius: 8px;
  border: 1px solid transparent;
  font-family: inherit;
  font-size: 0.8125rem;
  font-weight: 600;
  line-height: 1.2;
  white-space: nowrap;
  text-decoration: none;
  cursor: pointer;
  user-select: none;
  transition:
    background-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-button--sm {
  min-block-size: 1.75rem;
  padding-inline: 0.625rem;
  font-size: 0.75rem;
}

.nh-button--icon-only {
  min-inline-size: 2rem;
  padding-inline: 0;
}

.nh-button--sm.nh-button--icon-only {
  min-inline-size: 1.75rem;
}

@media (pointer: coarse) {
  .nh-button,
  .nh-button--sm {
    min-block-size: 2.75rem;
  }
  .nh-button--icon-only,
  .nh-button--sm.nh-button--icon-only {
    min-inline-size: 2.75rem;
  }
}

.nh-button--primary {
  background-color: var(--accent-fill);
  color: #ffffff;
}
.nh-button--primary:hover:not(:disabled):not([aria-disabled="true"]) {
  background-color: color-mix(in oklab, var(--accent-fill) 85%, black);
}
.nh-button--primary:active:not(:disabled):not([aria-disabled="true"]) {
  background-color: color-mix(in oklab, var(--accent-fill) 72%, black);
}

.nh-button--secondary {
  background-color: var(--surface);
  color: var(--text);
  border-color: var(--border-strong);
}
.nh-button--secondary:hover:not(:disabled):not([aria-disabled="true"]) {
  background-color: var(--surface-muted);
}
.nh-button--secondary:active:not(:disabled):not([aria-disabled="true"]) {
  background-color: color-mix(in oklab, var(--surface-muted) 92%, black);
}

.nh-button--ghost {
  background-color: transparent;
  color: var(--accent);
}
.nh-button--ghost:hover:not(:disabled):not([aria-disabled="true"]) {
  background-color: var(--accent-soft);
}
.nh-button--ghost:active:not(:disabled):not([aria-disabled="true"]) {
  background-color: color-mix(in oklab, var(--accent-soft) 90%, black);
}

.nh-button--danger {
  background-color: var(--error-fill);
  color: #ffffff;
}
.nh-button--danger:hover:not(:disabled):not([aria-disabled="true"]) {
  background-color: color-mix(in oklab, var(--error-fill) 85%, black);
}
.nh-button--danger:active:not(:disabled):not([aria-disabled="true"]) {
  background-color: color-mix(in oklab, var(--error-fill) 72%, black);
}

.nh-button--secondary-danger {
  background-color: var(--surface);
  color: var(--error-strong);
  border-color: var(--border-strong);
}
.nh-button--secondary-danger:hover:not(:disabled):not([aria-disabled="true"]) {
  background-color: var(--error-bg);
}
.nh-button--secondary-danger:active:not(:disabled):not([aria-disabled="true"]) {
  background-color: color-mix(in oklab, var(--error-bg) 90%, black);
}

.nh-button:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 0;
  border-color: var(--accent);
}

@media (forced-colors: active) {
  .nh-button:focus-visible {
    outline: 2px solid Highlight;
    outline-offset: 2px;
  }
}

.nh-button:disabled {
  background-color: var(--border);
  color: var(--muted);
  border-color: transparent;
  cursor: default;
}

.nh-button--loading {
  cursor: wait;
}

.nh-button__icon,
.nh-button__spinner {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1rem;
  block-size: 1rem;
  flex-shrink: 0;
}

.nh-button__icon svg,
.nh-button__spinner svg {
  inline-size: 1rem;
  block-size: 1rem;
}

.nh-button__spinner svg {
  animation: nh-button-spin 0.8s linear infinite;
}

@keyframes nh-button-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-button {
    transition: none;
  }

  .nh-button__spinner svg {
    animation-duration: 6s;
  }
}
`;
