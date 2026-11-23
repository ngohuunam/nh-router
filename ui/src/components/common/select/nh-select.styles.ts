export const nhSelectStyles = /* css */ `
.nh-select {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.nh-select__label-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-block-size: 1.25rem;
  margin-block-end: 0.125rem;
}

.nh-select__label {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--text);
  line-height: 1.3;
}

.nh-select__wrap {
  position: relative;
  display: flex;
  align-items: center;
}

select.nh-select__control,
.nh-select__control {
  appearance: none !important;
  -webkit-appearance: none !important;
  -moz-appearance: none !important;
  background-image: none;
  inline-size: 100%;
  min-block-size: 2.25rem;
  padding-inline: 0.625rem 2rem;
  padding-block: 0.3125rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control, 8px);
  background-color: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.8125rem;
  font-weight: 500;
  line-height: 1.35;
  cursor: pointer;
  transition: border-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

select.nh-select__control::picker-icon {
  display: none !important;
}

select.nh-select__control::-ms-expand {
  display: none;
}

.nh-select--sm .nh-select__control {
  min-block-size: 1.875rem;
  padding-inline: 0.5rem 1.75rem;
  padding-block: 0.1875rem;
  font-size: 0.75rem;
  background-color: var(--surface-muted);
}

.nh-select__control--empty {
  color: var(--faint);
}

.nh-select__control:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 0;
  border-color: var(--accent);
}

.nh-select__control:is(:user-invalid, .nh-select__control--invalid) {
  border-color: var(--error);
}

.nh-select__control:disabled {
  background-color: var(--surface-muted);
  color: var(--muted);
  opacity: 0.7;
  cursor: not-allowed;
}

.nh-select__chevron {
  position: absolute;
  inset-inline-end: 0.5rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
  pointer-events: none;
}

.nh-select__hint {
  font-size: 0.6875rem;
  color: var(--faint);
  line-height: 1.35;
}

.nh-select__error {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  font-size: 0.6875rem;
  font-weight: 500;
  color: var(--error-strong);
  line-height: 1.35;
}

.nh-select__error[hidden] {
  display: none;
}

@media (pointer: coarse) {
  .nh-select__control,
  .nh-select--sm .nh-select__control {
    min-block-size: 2.75rem;
  }
}

@media (max-width: 640px) {
  .nh-select__control {
    font-size: max(1rem, 1em);
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-select__control {
    transition: none;
  }
}

@media (forced-colors: active) {
  .nh-select__control:focus-visible {
    outline: 2px solid Highlight;
  }
}
`;
