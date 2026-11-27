export const nhTableStyles = `
nh-table,
.nh-table {
  display: block;
  min-inline-size: 0;
  max-inline-size: 100%;
  container-type: inline-size;
  container-name: nh-table;
}

.nh-table__scroll {
  position: relative;
  overflow-x: auto;
  max-inline-size: 100%;
  scrollbar-gutter: stable;
  scrollbar-width: thin;
  scrollbar-color: var(--scrollbar-thumb) transparent;
}

.nh-table__scroll:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 2px;
}

@supports not (scrollbar-color: auto) {
  .nh-table__scroll {
    scrollbar-width: auto;
  }

  .nh-table__scroll::-webkit-scrollbar {
    width: 10px;
    height: 10px;
  }

  .nh-table__scroll::-webkit-scrollbar-track {
    background: transparent;
  }

  .nh-table__scroll::-webkit-scrollbar-thumb {
    background-color: var(--scrollbar-thumb);
    border-radius: 5px;
  }

  .nh-table__scroll::-webkit-scrollbar-thumb:hover {
    background-color: var(--scrollbar-thumb-hover);
  }
}

.nh-table__el {
  inline-size: 100%;
  border-collapse: collapse;
  border-spacing: 0;
  font-family: inherit;
  color: var(--text);
}

.nh-table__caption {
  padding-block: 0.375rem;
  text-align: start;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--muted);
}

.nh-table__caption--sr {
  position: absolute;
  inline-size: 1px;
  block-size: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
  border: 0;
}

.nh-table__th {
  padding-block: 0.5rem;
  padding-inline: 0.75rem;
  border-block-end: 1px solid var(--border);
  text-align: start;
  font-size: 0.6875rem;
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  color: var(--faint);
  white-space: nowrap;
  vertical-align: middle;
}

.nh-table__th:first-child,
.nh-table__td:first-child {
  padding-inline-start: 0.25rem;
}

.nh-table__th:last-child,
.nh-table__td:last-child {
  padding-inline-end: 0.25rem;
}

.nh-table__sort-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  letter-spacing: inherit;
  text-transform: inherit;
  cursor: pointer;
  border-radius: 4px;
}

.nh-table__sort-btn:hover {
  color: var(--text);
}

.nh-table__sort-btn:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 2px;
}

.nh-table__sort-icon {
  font-size: 0.6875rem;
  line-height: 1;
}

.nh-table__row {
  border-block-end: 1px solid var(--border);
  transition: background-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-table__row:hover {
  background-color: var(--surface-muted);
}

.nh-table__row--error {
  background-color: var(--error-bg);
}

.nh-table__row--error:hover {
  background-color: color-mix(in srgb, var(--error-bg) 78%, var(--error-border));
}

.nh-table--sticky-first .nh-table__th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--surface);
}

@media (max-width: 639px) {
  .nh-table--sticky-first .nh-table__th:first-child,
  .nh-table--sticky-first .nh-table__td:first-child {
    position: sticky;
    inset-inline-start: 0;
    z-index: 1;
    background: var(--surface);
    box-shadow: 1px 0 0 var(--border);
  }

  .nh-table--sticky-first .nh-table__th:first-child {
    z-index: 3;
  }

  .nh-table--sticky-first .nh-table__row--error .nh-table__td:first-child {
    background: var(--error-bg);
  }
}

.nh-table--clickable .nh-table__row {
  cursor: pointer;
}

.nh-table__td {
  padding-block: 0.5rem;
  padding-inline: 0.75rem;
  text-align: start;
  font-size: 0.75rem;
  font-weight: 400;
  line-height: 1.4;
  color: var(--text);
  vertical-align: middle;
}

.nh-table__cell-inner {
  display: flex;
  align-items: center;
  min-block-size: 1.5rem;
}

.nh-table__cell--right .nh-table__cell-inner,
.nh-table__cell--numeric .nh-table__cell-inner {
  justify-content: flex-end;
}

.nh-table__cell--center .nh-table__cell-inner {
  justify-content: center;
}

.nh-table--compact .nh-table__td {
  padding-block: 0.3125rem;
}

.nh-table--compact .nh-table__cell-inner {
  min-block-size: 1.5rem;
}

.nh-table__cell--right {
  text-align: end;
}

.nh-table__cell--center {
  text-align: center;
}

.nh-table__cell--numeric {
  text-align: end;
  font-variant-numeric: tabular-nums;
}

.nh-table__cell--emphasis {
  font-weight: 600;
  color: var(--text);
}

.nh-table__row-btn {
  display: inline-flex;
  align-items: center;
  padding: 0;
  margin: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: start;
  cursor: pointer;
  border-radius: 4px;
}

.nh-table__row-btn:hover {
  color: var(--accent-text);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.nh-table__row-btn:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: 2px;
}

.nh-table__empty {
  padding-block: 1.25rem;
  padding-inline: 0.75rem;
  text-align: center;
  font-size: 0.75rem;
  color: var(--muted);
}

@media (pointer: coarse) {
  .nh-table__cell-inner {
    min-block-size: 2.375rem;
  }

  .nh-table__sort-btn,
  .nh-table__row-btn {
    min-block-size: 2.75rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-table__row {
    transition: none;
  }
}

@media (forced-colors: active) {
  .nh-table__scroll:focus-visible,
  .nh-table__sort-btn:focus-visible,
  .nh-table__row-btn:focus-visible {
    outline: 2px solid Highlight;
    outline-offset: 2px;
  }
}

@container nh-table (max-width: 480px) {
  .nh-table .nh-segmented--allow-block .nh-segmented__group {
    flex-direction: column;
    align-items: stretch;
    overflow-x: visible;
  }
}
`;
