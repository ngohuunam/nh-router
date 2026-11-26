export const nhCollapsibleStyles = /* css */ `
.nh-collapsible {
  display: block;
  border: 1px solid var(--border);
  border-radius: var(--radius-inner, 10px);
  background: var(--surface);
  overflow: clip;
}

.nh-collapsible__details {
  display: block;
}

.nh-collapsible__summary {
  list-style: none;
  display: grid;
  grid-template-columns: auto minmax(0, max-content) auto minmax(0, 1fr);
  align-items: start;
  column-gap: 0.5rem;
  row-gap: 0.1875rem;
  min-block-size: 2.5rem;
  padding: 0.5rem 0.75rem;
  cursor: pointer;
  font-size: 0.8125rem;
  font-weight: 600;
  color: var(--text);
  user-select: none;
}

.nh-collapsible__summary::-webkit-details-marker {
  display: none;
}

.nh-collapsible__summary::before {
  content: "";
  grid-column: 1;
  grid-row: 1;
  margin-top: 0.1875rem;
  inline-size: 0.875rem;
  block-size: 0.875rem;
  flex-shrink: 0;
  background-color: var(--muted);
  clip-path: polygon(25% 18%, 78% 50%, 25% 82%);
  transform: rotate(0deg);
}

.nh-collapsible__summary:not(.nh-collapsible__summary--has-badge) > .nh-collapsible__title {
  grid-column: 2 / -1;
}

.nh-collapsible__details[open] > .nh-collapsible__summary::before {
  transform: rotate(90deg);
}

.nh-collapsible__summary:hover {
  background: var(--surface-muted);
}

.nh-collapsible__summary:focus-visible,
.nh-collapsible__trigger:focus-visible,
.nh-collapsible__handle:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent);
  outline-offset: -2px;
}

.nh-collapsible__meta {
  grid-column: 2 / -1;
  grid-row: 2;
  margin-inline-start: 0;
  display: flex;
  align-items: center;
  gap: 0.375rem;
  font-size: 0.75rem;
  font-weight: 400;
  line-height: 1.35;
  color: var(--muted);
  flex-wrap: wrap;
  overflow-wrap: anywhere;
}

.nh-collapsible__details::details-content {
  interpolate-size: allow-keywords;
  overflow: clip;
  contain: layout;
}

.nh-collapsible__details:not([open])::details-content {
  block-size: 0;
}

.nh-collapsible__details-body {
  padding: 0.75rem;
  border-top: 1px solid var(--border);
}

.nh-collapsible__details-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem;
  margin-bottom: 0.5rem;
}

.nh-collapsible__lane-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  min-block-size: 2.5rem;
  padding: 0.375rem 0.625rem;
  background: var(--surface);
  border-bottom: 1px solid transparent;
}

.nh-collapsible--open > .nh-collapsible__lane-header {
  border-bottom-color: var(--border);
}

.nh-collapsible--chain-text > .nh-collapsible__lane-header {
  background: color-mix(in srgb, var(--chain-text-bg) 45%, var(--surface));
}
.nh-collapsible--chain-vision > .nh-collapsible__lane-header {
  background: color-mix(in srgb, var(--chain-vision-bg) 45%, var(--surface));
}
.nh-collapsible--chain-image > .nh-collapsible__lane-header {
  background: color-mix(in srgb, var(--chain-image-bg) 45%, var(--surface));
}
.nh-collapsible--chain-video > .nh-collapsible__lane-header {
  background: color-mix(in srgb, var(--chain-video-bg) 45%, var(--surface));
}

.nh-collapsible__handle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1.5rem;
  min-block-size: 1.75rem;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--faint);
  cursor: grab;
  touch-action: none;
  -webkit-user-select: none;
  user-select: none;
  flex-shrink: 0;
}

.nh-collapsible__handle:hover {
  background: var(--surface-muted);
  color: var(--text);
}

.nh-collapsible__trigger {
  display: grid;
  grid-template-columns: auto minmax(0, max-content) auto minmax(0, 1fr);
  align-items: start;
  column-gap: 0.5rem;
  row-gap: 0.1875rem;
  flex: 1 1 18rem;
  min-inline-size: 0;
  min-block-size: 2rem;
  padding: 0.1875rem 0.25rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 0.8125rem;
  font-weight: 700;
  text-align: start;
  cursor: pointer;
}

.nh-collapsible__chevron {
  grid-column: 1;
  grid-row: 1;
  margin-top: 0.125rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
  flex-shrink: 0;
  transform: rotate(0deg);
}

.nh-collapsible--open .nh-collapsible__chevron {
  transform: rotate(90deg);
}

.nh-collapsible__title {
  grid-column: 2;
  grid-row: 1;
  min-inline-size: 0;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.nh-collapsible__trigger:not(.nh-collapsible__trigger--has-badge) > .nh-collapsible__title {
  grid-column: 2 / -1;
}

.nh-collapsible__badge {
  grid-column: 3;
  grid-row: 1;
  align-self: start;
  justify-self: start;
  flex-shrink: 0;
}

.nh-collapsible__actions {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem;
  flex-shrink: 0;
}

.nh-collapsible__lane-inner {
  padding: 0.75rem;
  background: var(--surface-muted);
}

@media (prefers-reduced-motion: no-preference) {
  .nh-collapsible__summary::before,
  .nh-collapsible__chevron {
    transition: transform var(--dur-base, 200ms) var(--ease-standard, ease);
  }
  .nh-collapsible__details::details-content {
    transition: block-size, content-visibility, display;
    transition-duration: var(--dur-base, 200ms);
    transition-timing-function: var(--ease-standard, ease);
    transition-behavior: allow-discrete;
  }
}

@media (pointer: coarse) {
  .nh-collapsible__summary,
  .nh-collapsible__trigger,
  .nh-collapsible__handle {
    min-block-size: 2.75rem;
  }
  .nh-collapsible__handle {
    min-inline-size: 2.75rem;
  }
}

@media (max-width: 639px) {
  .nh-collapsible__summary,
  .nh-collapsible__trigger {
    grid-template-columns: auto minmax(0, 1fr) auto;
  }
  .nh-collapsible__summary {
    padding: 0.5rem 0.625rem;
  }
  .nh-collapsible__lane-header {
    padding: 0.5rem 0.625rem;
    gap: 0.5rem;
  }
  .nh-collapsible__trigger {
    flex: 1 1 12rem;
    padding: 0.125rem 0;
  }
  .nh-collapsible__badge {
    justify-self: end;
  }
  .nh-collapsible__meta {
    font-size: 0.71875rem;
    line-height: 1.4;
  }
  .nh-collapsible__actions {
    flex: 1 1 100%;
    inline-size: 100%;
    padding-top: 0.375rem;
    border-top: 1px solid var(--border);
    gap: 0.375rem;
  }
  .nh-collapsible__lane-inner {
    padding: 0.625rem;
  }
}

@media (forced-colors: active) {
  .nh-collapsible {
    border: 1px solid CanvasText;
  }
  .nh-collapsible__summary::before {
    background-color: CanvasText;
    forced-color-adjust: none;
  }
  .nh-collapsible__summary:focus-visible,
  .nh-collapsible__trigger:focus-visible,
  .nh-collapsible__handle:focus-visible {
    outline: 2px solid Highlight;
  }
}
`;
