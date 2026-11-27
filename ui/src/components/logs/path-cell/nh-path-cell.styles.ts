export const pathCellStyles = `
nh-path-cell {
  display: block;
  min-width: 0;
}

.nh-path-cell {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  min-width: 0;
  padding: 0.125rem 0.25rem;
  border-radius: 6px;
}

.nh-path-cell--final-error {
  background: var(--error-bg);
  border: 1px solid var(--error-border);
}

.nh-path-cell__chain {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.25rem;
  font-size: 0.75rem;
  line-height: 1.35;
}

.nh-path-cell__hop {
  display: inline-flex;
  align-items: center;
  padding: 0 0.1875rem;
  margin: 0 -0.1875rem;
  border: 0;
  border-radius: 4px;
  background: transparent;
  font-family: var(--font-mono);
  font-size: inherit;
  font-weight: 500;
  line-height: inherit;
  color: var(--text);
  cursor: pointer;
  transition: background-color var(--dur-fast, 120ms) var(--ease-standard, ease);
}

.nh-path-cell__hop:hover {
  background: var(--accent-soft);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.nh-path-cell__hop:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

@media (prefers-reduced-motion: reduce) {
  .nh-path-cell__hop {
    transition: none;
  }
}

.nh-path-cell__hop--error {
  color: var(--error-strong);
  font-weight: 600;
}

.nh-path-cell__hop--cooldown {
  color: var(--warning-strong);
}

.nh-path-cell__hop--gate {
  color: var(--muted);
}

.nh-path-cell__arrow,
.nh-path-cell__ellipsis {
  color: var(--muted);
  font-size: 0.6875rem;
}

.nh-path-cell__gate {
  color: var(--muted);
  font-style: italic;
  font-size: 0.75rem;
}

.nh-path-cell__snippet {
  color: var(--error-strong);
  font-size: 0.6875rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 24rem;
}
`;
