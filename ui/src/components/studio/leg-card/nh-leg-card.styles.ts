export const nhLegCardStyles = /* css */ `
.nh-leg-card {
  display: flex;
  align-items: stretch;
  gap: 0.375rem;
  min-inline-size: 9.875rem;
  min-block-size: 4rem;
  padding: 0.5rem 0.625rem;
  border-radius: var(--radius-inner, 10px);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  transition:
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    background-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-leg-card:hover {
  border-color: var(--border-strong);
}

.nh-leg-card--selected {
  border: 2px solid var(--accent);
}

.nh-leg-card--draft-new {
  border: 2px dashed var(--accent);
}

.nh-leg-card--highlighted {
  background: var(--accent-soft);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 30%, transparent);
}

.nh-leg-card--cooldown {
  background: var(--warning-bg);
  border-color: var(--warning-border);
}

.nh-leg-card--error {
  background: var(--error-bg);
  border-color: var(--error-border);
}

.nh-leg-card--paused {
  opacity: 0.75;
}

.nh-leg-card--chain-disabled {
  opacity: 0.72;
  border-style: dashed;
  background: var(--surface-muted);
}

.nh-leg-card--chain-disabled.nh-leg-card--selected {
  border: 2px solid var(--accent);
}

.nh-leg-card--gate-blocked {
  border-style: dashed;
  border-color: var(--border-strong);
  background: var(--surface-muted);
}

.nh-leg-card__handle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1.125rem;
  margin-inline-start: -0.25rem;
  padding: 0;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: var(--faint);
  cursor: grab;
  touch-action: none;
  -webkit-user-select: none;
  user-select: none;
  flex-shrink: 0;
}

.nh-leg-card__handle:hover {
  background: var(--surface-muted);
  color: var(--text);
}

.nh-leg-card__content {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-inline-size: 0;
  flex: 1;
}

.nh-leg-card__row1 {
  display: flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-leg-card__select-btn {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  flex: 1;
  min-inline-size: 0;
  min-block-size: 1.5rem;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font-family: inherit;
  text-align: start;
  cursor: pointer;
}

.nh-leg-card__select-btn:focus-visible,
.nh-leg-card__handle:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-radius: 4px;
}

.nh-leg-card__switch {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
}

.nh-leg-card__switch--disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.nh-leg-card__switch-input {
  appearance: none;
  -webkit-appearance: none;
  inline-size: 1.875rem;
  block-size: 1.0625rem;
  margin: 0;
  border-radius: 9999px;
  border: 1px solid var(--border-strong);
  background-color: var(--border-strong);
  position: relative;
  cursor: inherit;
  transition:
    background-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-leg-card__switch-input::before {
  content: "";
  position: absolute;
  inset-block-start: 0.125rem;
  inset-inline-start: 0.125rem;
  inline-size: 0.6875rem;
  block-size: 0.6875rem;
  border-radius: 50%;
  background-color: #ffffff;
  transition: transform var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-leg-card__switch-input:checked {
  background-color: var(--accent-fill);
  border-color: var(--accent-fill);
}

.nh-leg-card__switch-input:checked::before {
  transform: translateX(0.8125rem);
}

.nh-leg-card__switch-input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-leg-card__dot {
  inline-size: 0.5rem;
  block-size: 0.5rem;
  border-radius: 50%;
  flex-shrink: 0;
  background: var(--success);
}

.nh-leg-card--cooldown .nh-leg-card__dot { background: var(--warning); }
.nh-leg-card--error .nh-leg-card__dot { background: var(--error); }
.nh-leg-card--paused .nh-leg-card__dot,
.nh-leg-card--gate-blocked .nh-leg-card__dot { background: var(--faint); }

.nh-leg-card__name {
  font-size: 0.75rem;
  font-weight: 700;
  line-height: 1.25;
  white-space: nowrap;
}

.nh-leg-card__sub {
  font-size: 0.625rem;
  color: var(--faint);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.nh-leg-card__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  align-items: center;
}

.nh-leg-card__cap {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-inline-size: 2.125rem;
  min-block-size: 1rem;
  padding-inline: 0.25rem;
  border-radius: 4px;
  background: var(--surface-muted);
  color: var(--text-secondary);
  font-size: 0.5625rem;
  font-weight: 600;
  text-transform: uppercase;
  line-height: 1;
}

.nh-leg-card__cap--blocked {
  background: var(--error-bg);
  color: var(--error-strong);
}

.nh-leg-card__meta {
  font-size: 0.625rem;
  color: var(--muted);
  line-height: 1.3;
}

.nh-leg-card__meta--warn { color: var(--warning-strong); font-weight: 600; }
.nh-leg-card__meta--error { color: var(--error-strong); font-weight: 600; }

.nh-leg-card__catalog {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  min-block-size: 3.5rem;
  padding: 0.5rem 0.75rem;
  border: 1px solid var(--border);
  border-radius: var(--radius-inner, 10px);
  background: var(--surface);
}

.nh-leg-card__catalog--dim {
  opacity: 0.65;
  background: var(--surface-muted);
}

@media (pointer: coarse) {
  .nh-leg-card__handle {
    min-inline-size: 2.75rem;
    min-block-size: 2.75rem;
  }

  .nh-leg-card__switch {
    min-inline-size: 2.75rem;
    min-block-size: 2.75rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-leg-card,
  .nh-leg-card__switch-input,
  .nh-leg-card__switch-input::before {
    transition: none;
  }
}

@media (forced-colors: active) {
  .nh-leg-card {
    border: 1px solid CanvasText;
  }
  .nh-leg-card--selected {
    outline: 2px solid Highlight;
  }
  .nh-leg-card__switch-input {
    border: 1px solid ButtonText;
  }
  .nh-leg-card__switch-input::before {
    background-color: ButtonText;
    forced-color-adjust: none;
  }
}
`;
