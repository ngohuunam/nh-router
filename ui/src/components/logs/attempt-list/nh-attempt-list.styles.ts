export const attemptListStyles = `
nh-attempt-list {
  display: block;
}

.nh-attempt-list {
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
}

.nh-attempt-list__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.nh-attempt-list__title {
  margin: 0;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.nh-attempt-list__copy-wrap {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}

.nh-attempt-list__copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-height: 1.75rem;
  padding: 0 0.5rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  font-size: 0.6875rem;
  font-weight: 500;
  cursor: pointer;
}

.nh-attempt-list__copy-btn:hover {
  background: var(--surface-muted);
  color: var(--text);
}

.nh-attempt-list__copy-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-attempt-list__copy-status {
  font-size: 0.6875rem;
  font-weight: 500;
  color: var(--success);
  opacity: 0;
  pointer-events: none;
  transition: opacity var(--dur-base) var(--ease-out);
}

.nh-attempt-list__copy-status--visible {
  opacity: 1;
}

.nh-attempt-list__items {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.nh-attempt-list__item {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  padding: 0.625rem 0.75rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
}

.nh-attempt-list__item--error {
  border-color: var(--error-border);
  background: var(--error-bg);
}

.nh-attempt-list__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.nh-attempt-list__left {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.nh-attempt-list__num {
  font-weight: 600;
  color: var(--accent-strong);
  font-size: 0.8125rem;
}

.nh-attempt-list__leg {
  font-family: var(--font-mono);
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--text);
}

.nh-attempt-list__meta {
  font-size: 0.6875rem;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  flex-wrap: wrap;
}

.nh-attempt-list__latency {
  font-variant-numeric: tabular-nums;
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.nh-attempt-list__detail {
  font-size: 0.75rem;
  color: var(--text-secondary);
  line-height: 1.45;
}

.nh-attempt-list__error {
  color: var(--error-strong);
  font-family: var(--font-mono);
  font-size: 0.6875rem;
  word-break: break-word;
}

.nh-attempt-list__item-actions {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  flex-wrap: wrap;
}
`;
