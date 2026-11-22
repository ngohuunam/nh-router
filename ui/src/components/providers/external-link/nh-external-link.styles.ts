export const externalLinkStyles = `
nh-external-link {
  display: inline-flex;
  vertical-align: middle;
}

.nh-external-link {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-height: 2rem;
  padding: 0 0.625rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--accent);
  font-size: 0.75rem;
  font-weight: 500;
  line-height: 1;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color var(--dur-base) var(--ease-out),
    border-color var(--dur-base) var(--ease-out),
    color var(--dur-base) var(--ease-out);
}

.nh-external-link--md {
  min-height: 2.25rem;
  padding: 0 0.75rem;
  font-size: 0.8125rem;
}

.nh-external-link:hover {
  background: var(--accent-soft);
  border-color: var(--info-border);
  color: var(--accent-strong);
}

.nh-external-link:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-external-link__icon {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
}

@media (hover: none) and (pointer: coarse) {
  .nh-external-link {
    min-height: 2.75rem;
  }
}
`;
