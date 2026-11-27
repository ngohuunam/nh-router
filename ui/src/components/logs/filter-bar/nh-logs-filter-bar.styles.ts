export const nhLogsFilterBarStyles = /* css */ `
nh-logs-filter-bar {
  display: block;
}

.nh-logs-filter {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.nh-logs-filter__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.nh-logs-filter__top-right {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
}

.nh-logs-filter__primary {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem 0.75rem;
}

.nh-logs-filter__search {
  position: relative;
  display: flex;
  align-items: center;
  flex: 1 1 18rem;
  min-inline-size: 13rem;
}

.nh-logs-filter__search-icon {
  position: absolute;
  inset-inline-start: 0.625rem;
  display: inline-flex;
  align-items: center;
  color: var(--faint);
  pointer-events: none;
}

.nh-logs-filter__search-input {
  inline-size: 100%;
  min-block-size: 2.25rem;
  padding-inline: 2rem 2rem;
  padding-block: 0.375rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control, 8px);
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.8125rem;
  line-height: 1.4;
}

.nh-logs-filter__search-input::placeholder {
  color: var(--faint);
}

.nh-logs-filter__kbd {
  position: absolute;
  inset-inline-end: 0.5rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-inline-size: 1.25rem;
  block-size: 1.25rem;
  padding: 0 0.25rem;
  border: 1px solid var(--border);
  border-radius: 4px;
  background: var(--surface-muted);
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 0.6875rem;
  pointer-events: none;
}

.nh-logs-filter__chips,
.nh-logs-filter__triage {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
}

.nh-logs-filter__chip,
.nh-logs-filter__toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-block-size: 1.75rem;
  padding-inline: 0.625rem;
  padding-block: 0.125rem;
  border-radius: 9999px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 0.75rem;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
  transition:
    background-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-logs-filter__toggle {
  min-block-size: 1.625rem;
  font-size: 0.6875rem;
  border-style: dashed;
}

.nh-logs-filter__chip:hover,
.nh-logs-filter__toggle:hover {
  background: var(--surface-muted);
}

.nh-logs-filter__chip[aria-pressed="true"] {
  border-color: var(--accent-fill);
  background: var(--accent-fill);
  color: #ffffff;
  font-weight: 600;
}

.nh-logs-filter__toggle[aria-pressed="true"] {
  border-style: solid;
  border-color: var(--info-border);
  background: var(--info-bg);
  color: var(--accent-strong);
  font-weight: 600;
}

.nh-logs-filter__pills {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  padding: 0.4375rem 0.625rem;
  border: 1px solid var(--info-border);
  border-radius: var(--radius-control, 8px);
  background: var(--info-bg);
}

.nh-logs-filter__pills-list {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
}

.nh-logs-filter__pill {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.125rem 0.375rem 0.125rem 0.5rem;
  border-radius: 9999px;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  font-size: 0.6875rem;
  font-weight: 500;
}

.nh-logs-filter__pill--exclude {
  border-color: var(--error-border);
  background: var(--error-bg);
  color: var(--error-strong);
}

.nh-logs-filter__pill--triage {
  border-color: var(--warning-border);
  background: var(--warning-bg);
  color: var(--warning-strong);
}

.nh-logs-filter__pill-x {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1.125rem;
  block-size: 1.125rem;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: inherit;
  cursor: pointer;
}

.nh-logs-filter__pill-x:hover {
  background: var(--surface-muted);
}

.nh-logs-filter__meta {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  margin-inline-start: auto;
  font-size: 0.75rem;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
}

.nh-logs-filter__reset {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-block-size: 1.75rem;
  padding: 0 0.5rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control, 8px);
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}

.nh-logs-filter__reset:hover {
  background: var(--surface-muted);
}

.nh-logs-filter__search-input:focus-visible,
.nh-logs-filter__chip:focus-visible,
.nh-logs-filter__toggle:focus-visible,
.nh-logs-filter__pill-x:focus-visible,
.nh-logs-filter__reset:focus-visible,
.nh-logs-presets__item:focus-visible,
.nh-logs-presets__del:focus-visible,
.nh-logs-presets__input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-logs-adv {
  display: flex;
  flex-direction: column;
  gap: 0.875rem;
}

.nh-logs-adv__section {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.nh-logs-adv__title {
  font-size: 0.6875rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  color: var(--muted);
}

.nh-logs-adv__scope {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  justify-content: flex-end;
}

.nh-logs-presets {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  min-inline-size: 15.5rem;
}

.nh-logs-presets__group {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
}

.nh-logs-presets__label {
  padding: 0 0.375rem;
  font-size: 0.625rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
}

.nh-logs-presets__saved-row {
  display: flex;
  align-items: center;
  gap: 0.25rem;
}

.nh-logs-presets__item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.0625rem;
  flex: 1;
  width: 100%;
  padding: 0.375rem 0.5rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  text-align: start;
  cursor: pointer;
}

.nh-logs-presets__item:hover {
  background: var(--surface-muted);
}

.nh-logs-presets__name {
  font-size: 0.75rem;
  font-weight: 600;
}

.nh-logs-presets__desc {
  font-size: 0.6875rem;
  color: var(--muted);
}

.nh-logs-presets__del {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1.5rem;
  block-size: 1.5rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}

.nh-logs-presets__del:hover {
  background: var(--error-bg);
  color: var(--error-strong);
}

.nh-logs-presets__save {
  display: flex;
  gap: 0.25rem;
  padding-top: 0.375rem;
  border-top: 1px solid var(--border);
}

.nh-logs-presets__input {
  flex: 1;
  min-inline-size: 0;
  block-size: 1.875rem;
  padding: 0 0.5rem;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.75rem;
}

@media (pointer: coarse) {
  .nh-logs-filter__search-input,
  .nh-logs-filter__chip,
  .nh-logs-filter__toggle,
  .nh-logs-filter__reset {
    min-block-size: 2.75rem;
  }
}

@media (max-width: 639px) {
  .nh-logs-filter__search-input {
    font-size: max(1rem, 1em);
  }

  .nh-logs-filter__kbd {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-logs-filter__chip,
  .nh-logs-filter__toggle {
    transition: none;
  }
}

@media (forced-colors: active) {
  .nh-logs-filter__chip[aria-pressed="true"],
  .nh-logs-filter__toggle[aria-pressed="true"] {
    outline: 2px solid Highlight;
  }
}
`;
