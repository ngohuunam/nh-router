export const oauthRowStyles = `
nh-oauth-row {
  display: block;
}

.nh-oauth-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.625rem 0.75rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
  flex-wrap: wrap;
}

.nh-oauth-row__info {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
  flex: 1;
  flex-wrap: wrap;
}

.nh-oauth-row__icon {
  display: inline-flex;
  align-items: center;
  color: var(--muted);
  flex-shrink: 0;
}

.nh-oauth-row__identity {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
  min-width: 0;
}

.nh-oauth-row__email {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--text);
  word-break: break-all;
}

.nh-oauth-row__meta {
  font-size: 0.6875rem;
  color: var(--muted);
}

.nh-oauth-row__actions {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  flex-wrap: wrap;
}
`;
