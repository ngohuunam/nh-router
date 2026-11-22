export const nhQuickFilterStyles = /* css */ `
.nh-quick-filter {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.625rem 0.75rem;
}

.nh-quick-filter__search {
  position: relative;
  display: flex;
  align-items: center;
  flex: 1 1 14rem;
  min-inline-size: 12rem;
}

.nh-quick-filter__icon {
  position: absolute;
  inset-inline-start: 0.625rem;
  display: inline-flex;
  align-items: center;
  color: var(--faint);
  pointer-events: none;
}

.nh-quick-filter__input {
  inline-size: 100%;
  min-block-size: 2.25rem;
  padding-inline: 2rem 0.75rem;
  padding-block: 0.375rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control, 8px);
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.8125rem;
  line-height: 1.4;
}

.nh-quick-filter__input::placeholder {
  color: var(--faint);
}

.nh-quick-filter__input:focus-visible,
.nh-quick-filter__chip:focus-visible,
.nh-quick-filter__reset:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 0;
  border-color: var(--accent);
}

.nh-quick-filter__chips {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
}

.nh-quick-filter__chip {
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
  cursor: pointer;
  transition: background-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-quick-filter__chip:hover {
  background: var(--surface-muted);
}

.nh-quick-filter__chip[aria-pressed="true"] {
  border-color: var(--accent-fill);
  background: var(--accent-fill);
  color: #ffffff;
  font-weight: 600;
}

.nh-quick-filter__meta {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  margin-inline-start: auto;
  font-size: 0.75rem;
  color: var(--muted);
}

.nh-quick-filter__reset {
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

.nh-quick-filter__reset:hover {
  background: var(--surface-muted);
}

@media (pointer: coarse) {
  .nh-quick-filter__input,
  .nh-quick-filter__chip,
  .nh-quick-filter__reset {
    min-block-size: 2.75rem;
  }
}

@media (max-width: 640px) {
  .nh-quick-filter__input {
    font-size: max(1rem, 1em);
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-quick-filter__chip {
    transition: none;
  }
}

@media (forced-colors: active) {
  .nh-quick-filter__chip[aria-pressed="true"] {
    outline: 2px solid Highlight;
  }
}
`;
