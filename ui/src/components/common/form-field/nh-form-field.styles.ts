export const nhFormFieldStyles = `
.nh-form-field-sr-only:where(:not(:focus-within, :active)) {
  position: absolute !important;
  clip-path: inset(50%) !important;
  overflow: hidden !important;
  inline-size: 1px !important;
  block-size: 1px !important;
  margin: -1px !important;
  padding: 0 !important;
  border: 0 !important;
  white-space: nowrap !important;
}

.nh-form-field {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.nh-form-field__label-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-block-size: 1.25rem;
  margin-block-end: 0.125rem;
}

.nh-form-field__label-row nh-badge {
  display: inline-flex;
}

.nh-form-field__label {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--text);
  line-height: 1.3;
}

.nh-form-field__control {
  inline-size: 100%;
  box-sizing: border-box;
  min-block-size: 2.25rem;
  padding-inline: 0.75rem;
  padding-block: 0.4375rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  background-color: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.8125rem;
  line-height: 1.4;
  transition:
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    outline-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-form-field__control::placeholder {
  color: var(--faint);
}

.nh-form-field__control--mono {
  font-family: var(--font-mono);
}

textarea.nh-form-field__control {
  min-block-size: 4.5rem;
  resize: vertical;
}

.nh-form-field__control:focus-visible,
.nh-form-field__check:focus-visible,
.nh-form-field__switch:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 0;
  border-color: var(--accent);
}

.nh-form-field__control:is(:user-invalid, .nh-form-field__control--invalid) {
  border-color: var(--error);
}

.nh-form-field__control:disabled {
  background-color: var(--surface-muted);
  color: var(--muted);
  cursor: default;
}

.nh-form-field__hint {
  font-size: 0.6875rem;
  color: var(--faint);
  line-height: 1.35;
}

.nh-form-field__error {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  font-size: 0.6875rem;
  font-weight: 500;
  color: var(--error-strong);
  line-height: 1.35;
}

.nh-form-field__error[hidden] {
  display: none;
}

.nh-form-field__error-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 0.75rem;
  block-size: 0.75rem;
  flex-shrink: 0;
}

.nh-form-field__error-icon svg {
  inline-size: 0.75rem;
  block-size: 0.75rem;
}

.nh-form-field__toggle-label {
  display: inline-flex;
  align-items: center;
  gap: 0.625rem;
  min-block-size: var(--target-size);
  cursor: pointer;
  font-size: 0.8125rem;
  font-weight: 500;
  color: var(--text);
  user-select: none;
}

.nh-form-field__toggle-label--disabled {
  color: var(--muted);
  cursor: default;
}

.nh-form-field__check {
  accent-color: var(--accent);
  inline-size: 1rem;
  block-size: 1rem;
  margin: 0;
  cursor: pointer;
  flex-shrink: 0;
}

.nh-form-field__switch {
  accent-color: var(--accent);
  margin: 0;
  cursor: pointer;
  flex-shrink: 0;
}

.nh-form-field__switch--fallback {
  appearance: none;
  -webkit-appearance: none;
  inline-size: 2.5rem;
  block-size: 1.375rem;
  border-radius: 9999px;
  background-color: var(--border-strong);
  position: relative;
  transition: background-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-form-field__switch--fallback::before {
  content: "";
  position: absolute;
  inset-block-start: 0.1875rem;
  inset-inline-start: 0.1875rem;
  inline-size: 1rem;
  block-size: 1rem;
  border-radius: 50%;
  background-color: #ffffff;
  transition: transform var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-form-field__switch--fallback:checked {
  background-color: var(--accent-fill);
}

.nh-form-field__switch--fallback:checked::before {
  transform: translateX(1.125rem);
}

@media (pointer: coarse) {
  .nh-form-field__control {
    min-block-size: 2.75rem;
  }
}

@media (max-width: 640px) {
  .nh-form-field__control {
    font-size: max(1rem, 1em);
  }
}

@media (forced-colors: active) {
  .nh-form-field__control:focus-visible,
  .nh-form-field__check:focus-visible,
  .nh-form-field__switch:focus-visible {
    outline: 2px solid Highlight;
    outline-offset: 2px;
  }

  .nh-form-field__switch--fallback {
    border: 1px solid ButtonText;
  }

  .nh-form-field__switch--fallback::before {
    background-color: ButtonText;
    forced-color-adjust: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-form-field__control,
  .nh-form-field__switch--fallback,
  .nh-form-field__switch--fallback::before {
    transition: none;
  }
}
`;
