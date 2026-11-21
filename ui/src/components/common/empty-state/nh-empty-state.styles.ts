export const nhEmptyStateStyles = /* css */ `
.nh-empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 1.5rem;
  gap: 0.25rem;
  color: var(--text);
}

.nh-empty-state__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 2rem;
  block-size: 2rem;
  color: var(--faint);
  margin-block-end: 0.75rem;
}

.nh-empty-state__icon svg {
  inline-size: 2rem;
  block-size: 2rem;
}

.nh-empty-state__heading {
  margin: 0;
  font-size: 0.8125rem;
  font-weight: 600;
  color: var(--text);
  overflow-wrap: anywhere;
}

.nh-empty-state__description {
  margin: 0;
  font-size: 0.6875rem;
  color: var(--muted);
  max-inline-size: 30rem;
  overflow-wrap: anywhere;
}

.nh-empty-state nh-button {
  margin-block-start: 1rem;
}
`;
