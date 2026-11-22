export const nhProcessBarStyles = /* css */ `
.nh-process-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.625rem 1rem;
  min-block-size: 2.875rem;
  padding: 0.5rem 0.875rem;
  border-radius: var(--radius-inner, 10px);
  border: 1px solid var(--info-border);
  background: var(--info-bg);
  color: var(--info-text);
}

.nh-process-bar--simulation {
  border-color: var(--cache-border);
  background: var(--cache-bg);
  color: var(--cache);
}

.nh-process-bar--warning {
  border-color: var(--warning-border);
  background: var(--warning-bg);
  color: var(--warning-strong);
}

.nh-process-bar--error {
  border-color: var(--error-border);
  background: var(--error-bg);
  color: var(--error-strong);
}

.nh-process-bar__main {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
  min-inline-size: 0;
  flex: 1 1 16rem;
}

.nh-process-bar__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.nh-process-bar__label {
  font-size: 0.8125rem;
  font-weight: 700;
  line-height: 1.3;
}

.nh-process-bar__summary {
  font-size: 0.75rem;
  font-weight: 400;
  color: var(--text-secondary);
  line-height: 1.35;
}

.nh-process-bar__time {
  font-size: 0.6875rem;
  color: var(--muted);
}

.nh-process-bar__actions {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-inline-start: auto;
}

@media (forced-colors: active) {
  .nh-process-bar {
    border: 1px solid CanvasText;
  }
}
`;
