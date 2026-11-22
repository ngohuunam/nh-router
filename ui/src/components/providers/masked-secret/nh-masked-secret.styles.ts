export const maskedSecretStyles = `
nh-masked-secret {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
}

.nh-masked-secret {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.375rem;
  max-width: 100%;
}

.nh-masked-secret__code {
  display: inline-flex;
  align-items: center;
  min-height: 1.875rem;
  padding: 0 0.5rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface-muted);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.75rem;
  word-break: break-all;
}

.nh-masked-secret__code--revealed {
  border-color: var(--info-border);
  background: var(--accent-soft);
}

.nh-masked-secret__input-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  min-width: 12rem;
}

.nh-masked-secret__input {
  width: 100%;
  min-height: 2.125rem;
  padding: 0.25rem 2.25rem 0.25rem 0.625rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.75rem;
}

.nh-masked-secret__input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-masked-secret__eye-in {
  position: absolute;
  inset-inline-end: 0.25rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  border: 0;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}

.nh-masked-secret__eye-in:hover {
  color: var(--text);
  background: var(--surface-muted);
}

.nh-masked-secret__btn {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  min-height: 1.875rem;
  padding: 0 0.5rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  font-size: 0.75rem;
  font-weight: 500;
  cursor: pointer;
}

.nh-masked-secret__btn:hover:not(:disabled) {
  background: var(--surface-muted);
  color: var(--text);
}

.nh-masked-secret__btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.nh-masked-secret__btn:focus-visible,
.nh-masked-secret__eye-in:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-masked-secret__copy-wrap {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}

.nh-masked-secret__copy-status {
  font-size: 0.6875rem;
  font-weight: 500;
  color: var(--success);
  opacity: 0;
  pointer-events: none;
  white-space: nowrap;
  transition: opacity var(--dur-base) var(--ease-out);
}

.nh-masked-secret__copy-status--visible {
  opacity: 1;
}

.nh-masked-secret__warn {
  margin: 0;
  color: var(--text-secondary);
  font-size: 0.8125rem;
  line-height: 1.5;
}

@media (hover: none) and (pointer: coarse) {
  .nh-masked-secret__btn {
    min-height: 2.75rem;
    padding: 0 0.75rem;
  }
}
`;
