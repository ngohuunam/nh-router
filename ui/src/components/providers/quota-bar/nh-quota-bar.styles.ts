export const quotaBarStyles = `
nh-quota-bar {
  display: block;
}

.nh-quota-bar {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.nh-quota-bar--unknown {
  flex-direction: row;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.125rem 0.375rem;
  font-size: 0.75rem;
  line-height: 1.35;
}

.nh-quota-bar__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.25rem 0.5rem;
  font-size: 0.75rem;
}

.nh-quota-bar__title {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.125rem 0.375rem;
  min-width: 0;
}

.nh-quota-bar__sep {
  color: var(--muted);
}

.nh-quota-bar__label {
  font-weight: 500;
  color: var(--text-secondary);
}

.nh-quota-bar__stat {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  color: var(--text);
}

.nh-quota-bar__stat--warn {
  color: var(--warning-strong);
}

.nh-quota-bar__stat--full {
  color: var(--error-strong);
}

.nh-quota-bar__progress {
  display: block;
  width: 100%;
  height: 0.5rem;
  border: 0;
  border-radius: 9999px;
  overflow: hidden;
  appearance: none;
  background-color: var(--surface-muted);
}

.nh-quota-bar__progress::-webkit-progress-bar {
  background-color: var(--surface-muted);
  border-radius: 9999px;
}

.nh-quota-bar__progress::-webkit-progress-value {
  border-radius: 9999px;
  background-color: var(--accent);
  transition: width var(--dur-base) var(--ease-out);
}

.nh-quota-bar__progress::-moz-progress-bar {
  border-radius: 9999px;
  background-color: var(--accent);
}

.nh-quota-bar__progress--warn::-webkit-progress-value {
  background-color: var(--warning);
}

.nh-quota-bar__progress--warn::-moz-progress-bar {
  background-color: var(--warning);
}

.nh-quota-bar__progress--full::-webkit-progress-value {
  background-color: var(--error);
}

.nh-quota-bar__progress--full::-moz-progress-bar {
  background-color: var(--error);
}

.nh-quota-bar__meta,
.nh-quota-bar__unknown {
  font-size: 0.6875rem;
  color: var(--muted);
  line-height: 1.35;
}

@media (forced-colors: active) {
  .nh-quota-bar__progress {
    border: 1px solid CanvasText;
  }
}
`;
