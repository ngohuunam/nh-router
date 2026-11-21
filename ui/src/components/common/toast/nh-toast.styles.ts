export const nhToastStyles = `
.nh-toast__live {
  position: absolute;
  inline-size: 1px;
  block-size: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

.nh-toast__stack {
  position: fixed;
  inset: auto 1rem 1rem auto;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  inline-size: min(20rem, calc(100vw - 2rem));
  max-inline-size: min(20rem, calc(100vw - 2rem));
  max-block-size: min(22rem, 45dvh);
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: var(--scrollbar-thumb) transparent;
  display: none;
  flex-direction: column;
  align-items: stretch;
  gap: 0.5rem;
  z-index: 60;
  opacity: 0;
  transition-property: opacity, transform, display, overlay;
  transition-duration: var(--dur-base, 200ms);
  transition-timing-function: var(--ease-out, cubic-bezier(0.2, 0, 0, 1));
  transition-behavior: allow-discrete;
}

@media (prefers-reduced-motion: no-preference) {
  .nh-toast__stack {
    transform: translateY(0.5rem);
  }
}

.nh-toast__stack:is(:popover-open, .\\:popover-open, [data-open]) {
  display: flex;
  opacity: 1;
}

@starting-style {
  .nh-toast__stack:is(:popover-open, .\\:popover-open, [data-open]) {
    opacity: 0;
  }
}

@media (prefers-reduced-motion: no-preference) {
  .nh-toast__stack:is(:popover-open, .\\:popover-open, [data-open]) {
    transform: translateY(0);
  }

  @starting-style {
    .nh-toast__stack:is(:popover-open, .\\:popover-open, [data-open]) {
      transform: translateY(0.5rem);
    }
  }
}

.nh-toast__clear-all {
  position: sticky;
  top: 0;
  z-index: 1;
  align-self: flex-end;
  flex-shrink: 0;
  min-block-size: 1.5rem;
  padding-inline: 0.625rem;
  padding-block: 0.125rem;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 0.6875rem;
  font-weight: 600;
  line-height: 1.2;
  cursor: pointer;
  box-shadow: var(--shadow);
}

.nh-toast__clear-all:hover {
  background: var(--surface-muted);
}

.nh-toast__clear-all:focus-visible,
.nh-toast__close:focus-visible,
.nh-toast__action:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.nh-toast {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  flex-shrink: 0;
  gap: 0.5rem;
  padding: 0.625rem 0.75rem;
  border-radius: var(--radius-inner, 10px);
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: var(--shadow);
  color: var(--text);
}

.nh-toast--success {
  border-color: var(--cache-border);
}

.nh-toast--error {
  border-color: var(--error-border);
}

.nh-toast--warning {
  border-color: var(--warning-border);
}

.nh-toast--info {
  border-color: var(--info-border);
}

.nh-toast__body {
  min-inline-size: 0;
}

.nh-toast__title {
  margin: 0;
  font-size: 0.6875rem;
  font-weight: 600;
  line-height: 1.35;
  color: var(--text);
  overflow-wrap: anywhere;
}

.nh-toast__desc {
  margin: 0.125rem 0 0;
  font-size: 0.625rem;
  font-weight: 400;
  line-height: 1.4;
  color: var(--muted);
  overflow-wrap: anywhere;
}

.nh-toast__action {
  margin-top: 0.375rem;
  min-block-size: 1.5rem;
  padding: 0.125rem 0.5rem;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--surface-muted);
  color: var(--accent-text);
  font-family: inherit;
  font-size: 0.625rem;
  font-weight: 600;
  cursor: pointer;
}

.nh-toast__action:hover {
  border-color: var(--border-strong);
}

.nh-toast__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  inline-size: 1.75rem;
  block-size: 1.75rem;
  margin: -0.25rem -0.25rem 0 0;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  flex-shrink: 0;
}

.nh-toast__close:hover {
  background: var(--surface-muted);
  color: var(--text);
}

@media (pointer: coarse) {
  .nh-toast__close {
    inline-size: 2.75rem;
    block-size: 2.75rem;
  }

  .nh-toast__clear-all,
  .nh-toast__action {
    min-block-size: 2.75rem;
    padding-inline: 0.75rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nh-toast__stack {
    transition-duration: var(--dur-fast, 120ms);
    transform: none;
  }
}

@media (forced-colors: active) {
  .nh-toast,
  .nh-toast__clear-all,
  .nh-toast__close,
  .nh-toast__action {
    border: 1px solid CanvasText;
  }

  .nh-toast__clear-all:focus-visible,
  .nh-toast__close:focus-visible,
  .nh-toast__action:focus-visible {
    outline: 2px solid Highlight;
    outline-offset: 2px;
  }
}
`;
