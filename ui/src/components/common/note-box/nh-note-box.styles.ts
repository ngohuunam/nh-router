export const nhNoteBoxStyles = /* css */ `
.nh-note-box {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  min-block-size: 1.875rem;
  padding: 0.5rem 0.75rem;
  border-radius: var(--radius-control, 8px);
  border: 1px solid var(--info-border);
  background: var(--info-bg);
  color: var(--info-text);
  font-size: 0.75rem;
  line-height: 1.45;
}

.nh-note-box--warning {
  border-color: var(--warning-border);
  background: var(--warning-bg);
  color: var(--warning-strong);
}

.nh-note-box--error {
  border-color: var(--error-border);
  background: var(--error-bg);
  color: var(--error-strong);
}

.nh-note-box--cache {
  border-color: var(--cache-border);
  background: var(--cache-bg);
  color: var(--cache);
}

.nh-note-box__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-block-start: 0.0625rem;
}

.nh-note-box__body {
  min-inline-size: 0;
  flex: 1;
}

.nh-note-box__heading {
  margin: 0 0 0.125rem;
  font-weight: 700;
  font-size: 0.75rem;
}

.nh-note-box__msg {
  margin: 0;
  color: var(--text-secondary);
  overflow-wrap: break-word;
}

@media (forced-colors: active) {
  .nh-note-box {
    border: 1px solid CanvasText;
  }
}
`;
