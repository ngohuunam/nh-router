export const dangerZoneStyles = `
nh-danger-zone {
  display: block;
}

.nh-danger-zone {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  padding: 1rem;
  border-radius: var(--radius-inner);
  border: 1px solid var(--error-border);
  background: var(--error-bg);
}

.nh-danger-zone__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}

.nh-danger-zone__text {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-width: 0;
  flex: 1;
}

.nh-danger-zone__title {
  margin: 0;
  font-size: 0.8125rem;
  font-weight: 600;
  color: var(--error-strong);
}

.nh-danger-zone__desc {
  margin: 0;
  font-size: 0.75rem;
  color: var(--text-secondary);
  line-height: 1.5;
}

.nh-danger-zone__lock {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  margin: 0;
  font-size: 0.75rem;
  color: var(--error-strong);
  font-weight: 500;
}

.nh-danger-zone__dialog-body {
  margin: 0;
  font-size: 0.8125rem;
  color: var(--text-secondary);
  line-height: 1.55;
}
`;
