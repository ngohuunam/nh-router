export const turnRowStyles = `
nh-turn-row {
  display: block;
}

.nh-turn-row {
  border: 1px solid var(--border);
  border-radius: var(--radius-inner);
  background: var(--surface);
  overflow: hidden;
}

.nh-turn-row__summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  min-block-size: 2.125rem;
  padding: 0.3125rem 0.625rem;
  flex-wrap: nowrap;
  white-space: nowrap;
}

.nh-turn-row__main {
  display: flex;
  align-items: center;
  gap: 0.3rem;
  flex-wrap: nowrap;
  min-width: 0;
  flex: 1;
  overflow: hidden;
}

.nh-turn-row__id-group {
  display: inline-flex;
  align-items: center;
  gap: 0.2rem;
  flex-shrink: 0;
}

.nh-turn-row__toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-height: 1.5rem;
  padding: 0 0.375rem;
  border: 1px solid var(--border);
  border-radius: var(--radius-control);
  background: var(--surface-muted);
  color: var(--text);
  font-size: 0.71875rem;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
}

.nh-turn-row__label {
  max-width: 11rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nh-turn-row__toggle:hover {
  border-color: var(--border-strong);
}

.nh-turn-row__copy-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 1.5rem;
  min-width: 1.5rem;
  padding: 0 0.25rem;
  border: 1px solid var(--border);
  border-radius: var(--radius-control);
  background: var(--surface);
  color: var(--text-secondary);
  cursor: pointer;
  flex-shrink: 0;
  transition:
    color var(--dur-fast) var(--ease-standard),
    border-color var(--dur-fast) var(--ease-standard),
    background-color var(--dur-fast) var(--ease-standard);
}

.nh-turn-row__copy-btn:hover {
  background: var(--surface-muted);
  color: var(--text);
}

.nh-turn-row__copy-btn--copied {
  border-color: var(--success);
  color: var(--success);
}

.nh-turn-row__toggle:focus-visible,
.nh-turn-row__copy-btn:focus-visible,
.nh-turn-row__child-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-turn-row__metrics {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.71875rem;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
  flex-wrap: nowrap;
  flex-shrink: 0;
  white-space: nowrap;
}

.nh-turn-row__cost {
  color: var(--text);
  font-weight: 600;
}

.nh-turn-row__model {
  font-size: 0.71875rem;
  color: var(--text-secondary);
  max-width: 9.5rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nh-turn-row__children {
  border-top: 1px solid var(--border);
  background: var(--surface-muted);
  padding: 0.3125rem 0.5rem 0.375rem 1rem;
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.nh-turn-row__child-btn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  width: 100%;
  min-block-size: 1.875rem;
  padding: 0.25rem 0.5rem;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  color: var(--text);
  font-size: 0.71875rem;
  text-align: left;
  cursor: pointer;
  flex-wrap: nowrap;
  white-space: nowrap;
}

.nh-turn-row__child-skeleton {
  box-sizing: border-box;
  width: 100%;
  block-size: 1.875rem;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
}

.nh-turn-row__child-skeleton--turn {
  block-size: 2.25rem;
  border-radius: var(--radius-inner);
}

.nh-turn-row__more-skeleton {
  inline-size: 11rem;
  block-size: 1.75rem;
  border: 1px solid var(--border);
  border-radius: var(--radius-control);
  background: var(--surface);
}

.nh-turn-row__child-btn .nh-path-cell {
  flex-direction: row;
  align-items: center;
  padding: 0;
}

.nh-turn-row__child-btn .nh-path-cell__chain {
  flex-wrap: nowrap;
}

.nh-turn-row__child-btn .nh-path-cell__snippet {
  display: none;
}

.nh-turn-row__child-btn:hover {
  border-color: var(--info-border);
  background: var(--surface-muted);
}

.nh-turn-row__more {
  display: flex;
  justify-content: center;
  padding-top: 0.25rem;
}

@media (hover: none) and (pointer: coarse) {
  .nh-turn-row__toggle {
    min-height: 2.75rem;
  }

  .nh-turn-row__copy-btn {
    min-height: 2.75rem;
    min-width: 2.75rem;
  }

  .nh-turn-row__child-skeleton--turn {
    block-size: 3.5rem;
  }

  .nh-turn-row__more-skeleton {
    block-size: 2.75rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-turn-row__copy-btn {
    transition: none;
  }
}

@media (forced-colors: active) {
  .nh-turn-row__child-skeleton,
  .nh-turn-row__more-skeleton {
    border-color: CanvasText;
  }
}
`;
