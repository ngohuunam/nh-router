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
  gap: 0.75rem;
  padding: 0.75rem;
  flex-wrap: wrap;
}

.nh-turn-row__main {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
  min-width: 0;
  flex: 1;
}

.nh-turn-row__id-group {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  max-width: 100%;
}

.nh-turn-row__toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  min-height: 2rem;
  padding: 0 0.5rem;
  border: 1px solid var(--border);
  border-radius: var(--radius-control);
  background: var(--surface-muted);
  color: var(--text);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}

.nh-turn-row__toggle:hover {
  background: var(--surface-muted);
}

.nh-turn-row__copy-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2rem;
  min-width: 2rem;
  padding: 0 0.375rem;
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
  gap: 0.75rem;
  font-size: 0.75rem;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
  flex-wrap: wrap;
}

.nh-turn-row__children {
  border-top: 1px solid var(--border);
  background: var(--surface-muted);
  padding: 0.5rem 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.nh-turn-row__child-btn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  width: 100%;
  padding: 0.4375rem 0.625rem;
  border: 1px solid var(--border);
  border-radius: var(--radius-control);
  background: var(--surface);
  color: var(--text);
  font-size: 0.75rem;
  text-align: left;
  cursor: pointer;
  flex-wrap: wrap;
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
}

@media (prefers-reduced-motion: reduce) {
  .nh-turn-row__copy-btn {
    transition: none;
  }
}
`;
