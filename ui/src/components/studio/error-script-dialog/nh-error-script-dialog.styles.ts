export const nhErrorScriptDialogStyles = /* css */ `
.nh-esd dialog.nh-dialog--wide {
  max-inline-size: min(56.25rem, calc(100vw - 2rem));
}

.nh-esd__subtitle {
  margin: 0 0 0.75rem;
  font-size: 0.75rem;
  color: var(--muted);
}

.nh-esd__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
  margin-block-end: 0.75rem;
}

.nh-esd__confirm-preset {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  padding: 0.5rem 0.75rem;
  margin-block-end: 0.75rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--warning-border);
  background: var(--warning-bg);
  color: var(--warning-strong);
  font-size: 0.75rem;
}

.nh-esd__rows {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.nh-esd__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem 0.75rem;
  min-block-size: 4.125rem;
  padding: 0.625rem 0.75rem;
  border-radius: var(--radius-inner, 10px);
  border: 1px solid var(--border);
  background: var(--surface-muted);
}

.nh-esd__row-meta {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  min-inline-size: 11.5rem;
  flex: 0 1 13rem;
}

.nh-esd__row-desc {
  font-size: 0.6875rem;
  color: var(--muted);
}

.nh-esd__row-note {
  font-size: 0.625rem;
  color: var(--warning-strong);
}

.nh-esd__row-lock {
  font-size: 0.625rem;
  font-weight: 600;
  color: var(--error-strong);
}

.nh-esd__turn-actions {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  margin-inline-start: auto;
}

.nh-esd__turn-btn {
  min-block-size: 1.75rem;
  padding: 0 0.5rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control, 8px);
  background: var(--surface);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 0.6875rem;
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color var(--dur-fast) var(--ease-standard),
    border-color var(--dur-fast) var(--ease-standard),
    color var(--dur-fast) var(--ease-standard);
}

.nh-esd__turn-btn:hover:not(:disabled) {
  background: var(--accent-soft);
  color: var(--accent-text);
}

.nh-esd__turn-btn--active {
  background: var(--accent-fill);
  border-color: var(--accent-fill);
  color: #ffffff;
}

.nh-esd__turn-btn--active:hover:not(:disabled) {
  background: var(--accent-strong);
  border-color: var(--accent-strong);
  color: #ffffff;
}

.nh-esd__turn-btn:disabled {
  opacity: 0.48;
  cursor: not-allowed;
}

.nh-esd__chain {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem;
  list-style: none;
  margin: 0;
  padding: 0;
  flex: 1 1 20rem;
}

.nh-esd__step-item {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-esd__arrow {
  color: var(--faint);
  font-size: 0.75rem;
  user-select: none;
}

.nh-esd__chip {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-block-size: 1.75rem;
  padding: 0.125rem 0.5rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  font-size: 0.75rem;
  font-weight: 600;
}

.nh-esd__chip--stop {
  background: var(--text);
  border-color: var(--text);
  color: var(--surface);
}

.nh-esd__chip--next-leg {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent-text);
}

.nh-esd__param-input {
  inline-size: 3rem;
  min-block-size: 1.375rem;
  padding: 0 0.25rem;
  border: 1px solid var(--border-strong);
  border-radius: 4px;
  background: var(--surface);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.75rem;
  font-weight: 700;
  text-align: center;
}

.nh-esd__chip-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-inline-size: 1.25rem;
  min-block-size: 1.25rem;
  padding: 0;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: inherit;
  font-size: 0.6875rem;
  cursor: pointer;
  opacity: 0.8;
}

.nh-esd__chip-btn:hover:not(:disabled) {
  opacity: 1;
  background: color-mix(in srgb, currentColor 14%, transparent);
}

.nh-esd__chip-btn:disabled {
  opacity: 0.3;
  cursor: default;
}

.nh-esd__validation {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-block-start: 0.75rem;
  padding: 0.5rem 0.75rem;
  border-radius: var(--radius-control, 8px);
  font-size: 0.75rem;
  font-weight: 600;
}

.nh-esd__validation--ok {
  background: var(--cache-bg);
  border: 1px solid var(--cache-border);
  color: var(--cache);
}

.nh-esd__validation--err {
  background: var(--error-bg);
  border: 1px solid var(--error-border);
  color: var(--error-strong);
}

.nh-esd__footer-note {
  margin-inline-end: auto;
  font-size: 0.6875rem;
  color: var(--muted);
}

@media (pointer: coarse) {
  .nh-esd__chip,
  .nh-esd__chip-btn,
  .nh-esd__turn-btn {
    min-block-size: 2.75rem;
  }
  .nh-esd__chip-btn {
    min-inline-size: 2rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-esd__turn-btn {
    transition: none;
  }
}

@media (max-width: 640px) {
  .nh-esd__param-input {
    font-size: max(1rem, 1em);
  }
}

@media (forced-colors: active) {
  .nh-esd__row,
  .nh-esd__chip {
    border: 1px solid CanvasText;
  }
}
`;
