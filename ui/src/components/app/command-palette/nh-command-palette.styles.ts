export const commandPaletteStyles = `
.nh-cp {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.nh-cp__search {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.375rem 0.625rem;
  border-radius: var(--radius-control);
  border: 1px solid var(--border);
  background: var(--surface);
}

.nh-cp__search:focus-within {
  border-color: var(--accent);
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.nh-cp__search-icon {
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
}

.nh-cp__input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: 0.8125rem;
  outline: none;
}

.nh-cp__section-label {
  font-size: 0.6875rem;
  font-weight: 600;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
  margin-bottom: 0.25rem;
}

.nh-cp__list {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.nh-cp__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  width: 100%;
  min-height: 2.375rem;
  padding: 0.375rem 0.625rem;
  border-radius: var(--radius-control);
  border: 1px solid transparent;
  background: var(--surface-muted);
  color: var(--text);
  font-size: 0.75rem;
  text-align: left;
  cursor: pointer;
}

.nh-cp__item:hover {
  background: var(--surface-muted);
  border-color: var(--border);
}

.nh-cp__item--ai {
  background: var(--accent-soft);
  border-color: var(--info-border);
  color: var(--accent-strong);
  font-weight: 600;
}

.nh-cp__item:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-cp__item-left {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
}

.nh-cp__item-hint {
  font-size: 0.6875rem;
  color: var(--muted);
  flex-shrink: 0;
}

.nh-cp__card {
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
  padding: 0.75rem;
  border-radius: var(--radius-inner);
  border: 1px solid var(--border);
  background: var(--surface-muted);
}

.nh-cp__card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.nh-cp__card-msg {
  margin: 0;
  font-size: 0.8125rem;
  color: var(--text);
  line-height: 1.5;
}

.nh-cp__steps {
  margin: 0;
  padding-left: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.nh-cp__chips,
.nh-cp__card-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}
`;

export function ensureCommandPaletteStyles(): void {
  const STYLE_ID = "nh-command-palette-styles";
  if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = commandPaletteStyles;
    document.head.appendChild(style);
  }
}
