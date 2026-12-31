const css = `
  nh-toast-warning-manager .nh-wmg {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    min-inline-size: 0;
    color: var(--text);
  }

  nh-toast-warning-manager .nh-wmg__intro,
  nh-toast-warning-manager .nh-wmg__summary,
  nh-toast-warning-manager .nh-wmg__status {
    margin: 0;
    font-size: 0.8125rem;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }

  nh-toast-warning-manager .nh-wmg__intro,
  nh-toast-warning-manager .nh-wmg__summary {
    color: var(--text-secondary);
  }

  nh-toast-warning-manager .nh-wmg__status {
    min-block-size: 1.25rem;
    color: var(--accent-text);
  }

  nh-toast-warning-manager .nh-wmg__empty {
    padding: 1rem;
    border: 1px dashed var(--border);
    border-radius: var(--radius-inner);
    color: var(--text-secondary);
    font-size: 0.8125rem;
    line-height: 1.5;
    text-align: center;
  }

  nh-toast-warning-manager .nh-wmg__list {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    min-inline-size: 0;
  }

  nh-toast-warning-manager .nh-wmg__group {
    margin: 0;
    padding: 0.75rem;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner);
    background: var(--surface);
    min-inline-size: 0;
  }

  nh-toast-warning-manager .nh-wmg__group-head {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    justify-content: space-between;
    gap: 0.5rem 0.75rem;
    min-inline-size: 0;
  }

  nh-toast-warning-manager .nh-wmg__toggle,
  nh-toast-warning-manager .nh-wmg__item {
    display: flex;
    align-items: flex-start;
    gap: 0.625rem;
    min-inline-size: 0;
    cursor: pointer;
  }

  nh-toast-warning-manager .nh-wmg__toggle {
    flex: 1 1 15rem;
    min-block-size: var(--target-size);
  }

  nh-toast-warning-manager .nh-wmg__label {
    font-size: 0.8125rem;
    font-weight: 600;
    line-height: 1.45;
    overflow-wrap: anywhere;
  }

  nh-toast-warning-manager .nh-wmg__toggle input,
  nh-toast-warning-manager .nh-wmg__item input {
    flex: none;
    inline-size: 1rem;
    block-size: 1rem;
    margin: 0.125rem 0 0;
    accent-color: var(--accent);
    cursor: pointer;
  }

  nh-toast-warning-manager .nh-wmg__toggle input:disabled,
  nh-toast-warning-manager .nh-wmg__item input:disabled {
    cursor: not-allowed;
  }

  nh-toast-warning-manager .nh-wmg__toggle input:focus-visible,
  nh-toast-warning-manager .nh-wmg__item input:focus-visible,
  nh-toast-warning-manager .nh-wmg__expand:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }

  nh-toast-warning-manager .nh-wmg__expand {
    display: inline-flex;
    align-items: center;
    gap: 0.375rem;
    min-block-size: var(--target-size);
    padding: 0 0.5rem;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    background: var(--surface-muted);
    color: var(--text-secondary);
    font: inherit;
    font-size: 0.75rem;
    line-height: 1.2;
    white-space: nowrap;
    cursor: pointer;
  }

  nh-toast-warning-manager .nh-wmg__expand:hover {
    border-color: var(--border-strong);
    color: var(--text);
  }

  nh-toast-warning-manager .nh-wmg__chevron {
    display: inline-flex;
    transition: transform var(--dur-fast) var(--ease-standard);
  }

  nh-toast-warning-manager .nh-wmg__expand[aria-expanded="true"] .nh-wmg__chevron {
    transform: rotate(180deg);
  }

  nh-toast-warning-manager .nh-wmg__items {
    display: flex;
    flex-direction: column;
    gap: 0.375rem;
    margin: 0.625rem 0 0;
    padding: 0.625rem 0 0;
    border-top: 1px solid var(--border);
    list-style: none;
    min-inline-size: 0;
  }

  nh-toast-warning-manager .nh-wmg__items[hidden] {
    display: none;
  }

  nh-toast-warning-manager .nh-wmg__item {
    min-block-size: var(--target-size);
    font-size: 0.8125rem;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }

  nh-toast-warning-manager .nh-wmg__item span {
    min-inline-size: 0;
  }

  nh-toast-warning-manager .nh-wmg__partial {
    margin: 0.5rem 0 0;
    color: var(--text-secondary);
    font-size: 0.75rem;
    line-height: 1.4;
  }

  @media (pointer: coarse) {
    nh-toast-warning-manager .nh-wmg__toggle input,
    nh-toast-warning-manager .nh-wmg__item input {
      inline-size: 1.25rem;
      block-size: 1.25rem;
      margin-block-start: 0.625rem;
    }
  }

  @media (max-width: 480px) {
    nh-toast-warning-manager .nh-wmg__group {
      padding: 0.625rem;
    }

    nh-toast-warning-manager .nh-wmg__toggle {
      flex-basis: 100%;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    nh-toast-warning-manager .nh-wmg__chevron {
      transition: none;
    }
  }
`;

if (typeof document !== "undefined" && "replaceSync" in CSSStyleSheet.prototype && "adoptedStyleSheets" in document) {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(css);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
}

export {};
