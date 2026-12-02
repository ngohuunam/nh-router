const STYLE_ID = "nh-agy-sync-styles";

export const ANTIGRAVITY_SYNC_CARD_CSS = `
.nh-agy-sync {
  margin-bottom: var(--sp-4, 1rem);
  padding: var(--sp-4, 1rem);
  border: 1px solid var(--border-subtle, #2e3440);
  border-radius: var(--radius-md, 0.5rem);
  background: var(--bg-surface, var(--surface-card, rgba(255, 255, 255, 0.02)));
}
.nh-agy-sync__head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 1rem;
  margin-bottom: 0.75rem;
}
.nh-agy-sync__title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.nh-agy-sync__title {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 600;
}
.nh-agy-sync__surfaces {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}
.nh-agy-sync__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 0.75rem 1rem;
}
.nh-agy-sync__field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  font-size: 0.8rem;
}
.nh-agy-sync__input,
.nh-agy-sync__select {
  min-width: 11rem;
  padding: 0.35rem 0.5rem;
  border-radius: var(--radius-sm, 0.375rem);
  border: 1px solid var(--border-subtle, #3b4252);
  background: var(--bg-input, transparent);
  color: inherit;
  font: inherit;
}
.nh-agy-sync__check {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.82rem;
  padding-bottom: 0.35rem;
  cursor: pointer;
}
.nh-agy-sync__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-left: auto;
}
`;

export function ensureAntigravitySyncStyles(): void {
  if (typeof document === "undefined" || document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = ANTIGRAVITY_SYNC_CARD_CSS;
  document.head.appendChild(style);
}
