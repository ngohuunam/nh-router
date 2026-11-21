export const nhSegmentedStyles = `
.nh-segmented {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  min-inline-size: 0;
  max-inline-size: 100%;
  min-block-size: 1.875rem;
}

.nh-segmented__group {
  display: inline-flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 0.125rem;
  padding: 0.125rem;
  border-radius: var(--radius-control);
  background-color: var(--surface);
  border: 1px solid var(--border-strong);
  min-block-size: 1.875rem;
  min-inline-size: 0;
  max-inline-size: 100%;
  overflow-x: auto;
  scrollbar-width: thin;
  scrollbar-color: var(--scrollbar-thumb) transparent;
}

.nh-segmented--allow-block .nh-segmented__group {
  background-color: var(--surface-muted);
  border-color: var(--border);
  min-block-size: 1.75rem;
}

.nh-segmented--sm .nh-segmented__group {
  min-block-size: 1.625rem;
}

.nh-segmented__item {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.25rem;
  min-block-size: 1.5rem;
  min-inline-size: 1.5rem;
  padding-inline: 0.625rem;
  padding-block: 0.125rem;
  border-radius: 6px;
  border: 1px solid transparent;
  background-color: transparent;
  color: var(--muted);
  font-family: inherit;
  font-size: 0.75rem;
  font-weight: 500;
  line-height: 1.2;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
  transition:
    background-color var(--dur-fast, 120ms) var(--ease-standard, ease),
    color var(--dur-fast, 120ms) var(--ease-standard, ease),
    border-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-segmented--sm .nh-segmented__item {
  min-block-size: 1.375rem;
  padding-inline: 0.5rem;
  font-size: 0.6875rem;
}

.nh-segmented--allow-block .nh-segmented__item {
  min-inline-size: 3.9375rem;
  min-block-size: 1.375rem;
  font-size: 0.6875rem;
  font-weight: 600;
  background-color: var(--surface);
  border-color: var(--border-strong);
  color: var(--muted);
}

.nh-segmented__item:hover:not(:disabled):not([aria-checked="true"]) {
  color: var(--text);
  background-color: var(--surface);
}

.nh-segmented__item--selected {
  background-color: var(--accent-fill);
  color: #ffffff;
  font-weight: 600;
}

.nh-segmented--allow-block .nh-segmented__item--allow {
  background-color: var(--success-fill);
  border-color: transparent;
  color: #ffffff;
  font-weight: 700;
}

.nh-segmented--allow-block .nh-segmented__item--block {
  background-color: var(--error-fill);
  border-color: transparent;
  color: #ffffff;
  font-weight: 700;
}

.nh-segmented__item:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 2px;
  position: relative;
  z-index: 1;
}

.nh-segmented__item:disabled {
  opacity: 0.55;
  cursor: default;
}

.nh-segmented__cue {
  font-weight: 700;
  line-height: 1;
}

.nh-segmented__hint {
  font-size: 0.75rem;
  color: var(--muted);
  line-height: 1.3;
  min-inline-size: 0;
}

@media (pointer: coarse) {
  .nh-segmented__item {
    min-block-size: 2.75rem;
    min-inline-size: 2.75rem;
  }
  .nh-segmented--allow-block .nh-segmented__item {
    min-inline-size: 3.9375rem;
  }
}

@media (forced-colors: active) {
  .nh-segmented__item:focus-visible {
    outline: 2px solid Highlight;
    outline-offset: 2px;
  }
  .nh-segmented__item[aria-checked="true"] {
    outline: 2px solid Highlight;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-segmented__item {
    transition: none;
  }
}
`;
