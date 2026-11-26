export const nhErrorScriptDialogStyles = /* css */ `
.nh-esd dialog.nh-dialog--wide {
  max-inline-size: min(58rem, calc(100vw - 1.5rem));
}

.nh-esd__top-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-block-end: 0.5rem;
}

.nh-esd__subtitle {
  margin: 0;
  font-size: 0.75rem;
  color: var(--muted);
}

.nh-esd__autolock-toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.1875rem 0.5rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--border);
  background: var(--surface-muted);
  font-size: 0.6875rem;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
}

.nh-esd__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-block-end: 0.5rem;
}

.nh-esd__toolbar-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
}

.nh-esd__tool-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-block-size: 1.75rem;
  padding: 0 0.5rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--border-strong);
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

.nh-esd__tool-btn:hover {
  background: var(--accent-soft);
  color: var(--accent-text);
}

.nh-esd__tool-btn--active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent-text);
}

.nh-esd__confirm-preset {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  padding: 0.375rem 0.625rem;
  margin-block-end: 0.5rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--warning-border);
  background: var(--warning-bg);
  color: var(--warning-strong);
  font-size: 0.75rem;
}

.nh-esd__section {
  margin-block-end: 0.5rem;
  padding: 0.5rem 0.625rem;
  border-radius: var(--radius-inner, 10px);
  border: 1px solid var(--border);
  background: var(--surface);
}

.nh-esd__section-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-block-end: 0.375rem;
}

.nh-esd__section-title {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 0.5rem;
  font-size: 0.75rem;
  font-weight: 700;
  color: var(--text);
}

.nh-esd__section-hint {
  font-size: 0.6875rem;
  font-weight: 400;
  color: var(--muted);
}

.nh-esd__section-actions {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-esd__section-divider {
  display: flex;
  align-items: center;
  margin: 0.375rem 0 0.25rem;
  font-size: 0.6875rem;
  font-weight: 700;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.nh-esd__empty-custom {
  padding: 0.375rem 0.5rem;
  border-radius: var(--radius-control, 8px);
  background: var(--surface-muted);
  color: var(--muted);
  font-size: 0.6875rem;
}

.nh-esd__custom-list {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.nh-esd__custom-card {
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--border);
  background: var(--surface-muted);
  padding: 0.25rem 0.5rem;
}

.nh-esd__custom-card--disabled {
  opacity: 0.6;
}

.nh-esd__custom-summary {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-block-size: 1.75rem;
}

.nh-esd__custom-toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  font-size: 0.6875rem;
  font-weight: 700;
  color: var(--muted);
  cursor: pointer;
}

.nh-esd__custom-head-btn {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
  flex: 1 1 auto;
  min-inline-size: 0;
  padding: 0.125rem 0.25rem;
  border: 0;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 0.75rem;
  text-align: start;
  cursor: pointer;
}

.nh-esd__custom-name {
  font-weight: 700;
}

.nh-esd__cond-pill {
  display: inline-flex;
  align-items: center;
  padding: 0.0625rem 0.375rem;
  border-radius: 4px;
  background: var(--info-bg);
  border: 1px solid var(--info-border);
  color: var(--info-text);
  font-family: var(--font-mono);
  font-size: 0.625rem;
  font-weight: 600;
}

.nh-esd__cond-pill--pat {
  background: var(--warning-bg);
  border-color: var(--warning-border);
  color: var(--warning-strong);
}

.nh-esd__cond-pill--muted {
  background: var(--surface);
  border-color: var(--border);
  color: var(--muted);
}

.nh-esd__custom-preview {
  margin-inline-start: auto;
  font-size: 0.6875rem;
  color: var(--text-secondary);
  font-weight: 600;
}

.nh-esd__custom-tools {
  display: inline-flex;
  align-items: center;
  gap: 0.125rem;
}

.nh-esd__custom-body {
  margin-block-start: 0.375rem;
  padding-block-start: 0.375rem;
  border-block-start: 1px dashed var(--border);
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.nh-esd__custom-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
  gap: 0.375rem;
}

.nh-esd__field {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  font-size: 0.6875rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.nh-esd__field--wide {
  grid-column: 1 / -1;
}

.nh-esd__field-err {
  font-size: 0.625rem;
  color: var(--error-strong);
}

.nh-esd__text-input {
  min-block-size: 1.625rem;
  padding: 0.125rem 0.5rem;
  border-radius: 6px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.75rem;
}

.nh-esd__text-input--mono {
  font-family: var(--font-mono);
}

.nh-esd__tester,
.nh-esd__apply-strip {
  margin-block-end: 0.5rem;
  padding: 0.5rem 0.625rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--info-border);
  background: var(--info-bg);
}

.nh-esd__tester-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.375rem;
}

.nh-esd__tester-result {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
  margin-block-start: 0.375rem;
  padding-block-start: 0.375rem;
  border-block-start: 1px solid var(--info-border);
  font-size: 0.75rem;
}

.nh-esd__tester-match {
  font-weight: 700;
  color: var(--info-text);
}

.nh-esd__tester-steps {
  font-weight: 600;
  color: var(--text);
}

.nh-esd__tester-lock {
  font-size: 0.6875rem;
  color: var(--muted);
}

.nh-esd__apply-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.375rem;
  font-size: 0.6875rem;
  font-weight: 700;
  color: var(--info-text);
  margin-block-end: 0.375rem;
}

.nh-esd__apply-quick {
  display: inline-flex;
  gap: 0.25rem;
}

.nh-esd__mini-btn {
  padding: 0.125rem 0.375rem;
  border-radius: 4px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 0.625rem;
  font-weight: 600;
  cursor: pointer;
}

.nh-esd__apply-list {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 0.625rem;
}

.nh-esd__apply-item {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  font-size: 0.6875rem;
  color: var(--text);
  cursor: pointer;
}

.nh-esd__apply-item--disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.nh-esd__rows {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.nh-esd__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem 0.625rem;
  min-block-size: 2.5rem;
  padding: 0.3125rem 0.625rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--border);
  background: var(--surface-muted);
}

.nh-esd__row--matched {
  border-color: var(--accent);
  background: var(--accent-soft);
}

.nh-esd__row-meta {
  display: flex;
  flex-direction: column;
  gap: 0.0625rem;
  min-inline-size: 13rem;
  flex: 0 1 15.5rem;
}

.nh-esd__row-head {
  display: flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-esd__row-desc {
  font-size: 0.6875rem;
  color: var(--text-secondary);
  font-weight: 500;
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
}

.nh-esd__turn-btn {
  min-block-size: 1.625rem;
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
  gap: 0.25rem;
  list-style: none;
  margin: 0;
  padding: 0;
  flex: 1 1 18rem;
}

.nh-esd__step-item {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}

.nh-esd__arrow {
  color: var(--faint);
  font-size: 0.6875rem;
  user-select: none;
}

.nh-esd__chip {
  display: inline-flex;
  align-items: center;
  gap: 0.1875rem;
  min-block-size: 1.5625rem;
  padding: 0.0625rem 0.375rem;
  border-radius: 6px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  font-size: 0.6875rem;
  font-weight: 600;
}

.nh-esd__chip--editing {
  border-color: var(--accent);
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

.nh-esd__chip-tag {
  padding: 0 0.25rem;
  border-radius: 4px;
  background: var(--accent-soft);
  color: var(--accent-text);
  font-family: var(--font-mono);
  font-size: 0.625rem;
  font-weight: 700;
}

.nh-esd__param-input {
  inline-size: 2.625rem;
  min-block-size: 1.25rem;
  padding: 0 0.1875rem;
  border: 1px solid var(--border-strong);
  border-radius: 4px;
  background: var(--surface);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.6875rem;
  font-weight: 700;
  text-align: center;
}

.nh-esd__chip-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-inline-size: 1.125rem;
  min-block-size: 1.125rem;
  padding: 0;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: inherit;
  font-size: 0.6875rem;
  cursor: pointer;
  opacity: 0.78;
}

.nh-esd__chip-btn:hover:not(:disabled),
.nh-esd__chip-btn--active {
  opacity: 1;
  color: var(--accent-text);
  background: color-mix(in srgb, currentColor 14%, transparent);
}

.nh-esd__chip-btn:disabled {
  opacity: 0.28;
  cursor: default;
}

.nh-esd__step-adv {
  flex: 1 0 100%;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem 0.75rem;
  padding: 0.25rem 0.5rem;
  border-radius: 6px;
  border: 1px dashed var(--accent);
  background: var(--surface);
  font-size: 0.6875rem;
}

.nh-esd__adv-field,
.nh-esd__adv-check {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  color: var(--text-secondary);
  font-weight: 600;
}

.nh-esd__adv-input,
.nh-esd__adv-select {
  min-block-size: 1.375rem;
  padding: 0 0.25rem;
  border: 1px solid var(--border-strong);
  border-radius: 4px;
  background: var(--surface);
  color: var(--text);
  font-size: 0.6875rem;
}

.nh-esd__adv-input {
  inline-size: 3.75rem;
  font-family: var(--font-mono);
}

.nh-esd__adv-close {
  margin-inline-start: auto;
  padding: 0.125rem 0.375rem;
  border: 1px solid var(--border);
  border-radius: 4px;
  background: var(--surface-muted);
  color: var(--text-secondary);
  font-size: 0.625rem;
  font-weight: 600;
  cursor: pointer;
}

.nh-esd__validation {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-block-start: 0.5rem;
  padding: 0.375rem 0.625rem;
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

@media (max-width: 640px) {
  .nh-esd__tester-grid {
    grid-template-columns: 1fr;
  }
  .nh-esd__text-input,
  .nh-esd__tester-input,
  .nh-esd__tester-textarea,
  .nh-esd__param-input {
    font-size: max(1rem, 1em);
  }
}

@media (forced-colors: active) {
  .nh-esd__chip,
  .nh-esd__turn-btn,
  .nh-esd__tool-btn,
  .nh-esd__custom-card,
  .nh-esd__validation {
    border: 1px solid ButtonText;
  }
  .nh-esd__tool-btn--active,
  .nh-esd__turn-btn--active {
    border-color: Highlight;
  }
}

@media (pointer: coarse) {
  .nh-esd__chip,
  .nh-esd__chip-btn,
  .nh-esd__turn-btn,
  .nh-esd__tool-btn {
    min-block-size: 2.75rem;
  }
  .nh-esd__chip-btn {
    min-inline-size: 2rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-esd__turn-btn,
  .nh-esd__tool-btn {
    transition: none;
  }
}
`;
