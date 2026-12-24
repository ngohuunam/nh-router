const css = `
  nh-backup-panel { display: block; min-inline-size: 0; }
  nh-backup-panel .nh-backup { grid-template-columns: minmax(0, 1fr); overflow-wrap: anywhere; }
  nh-backup-panel .nh-backup__grid > * { min-inline-size: 0; }
  nh-backup-panel .nh-backup__file { display: grid; gap: .25rem; }
  nh-backup-panel .nh-backup__file input {
    inline-size: 100%; min-inline-size: 0; min-block-size: var(--target-size); font: inherit;
  }
  nh-backup-panel .nh-backup__file input::file-selector-button {
    min-block-size: var(--target-size); padding-inline: .75rem;
    border: 1px solid var(--border-strong); border-radius: var(--radius-control);
    background: var(--surface-muted); color: var(--text); font: inherit;
  }
  nh-backup-panel .nh-backup > progress { display: block; inline-size: 100%; min-block-size: .5rem; }
  nh-backup-panel .nh-backup__preview dl > div { grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); }
  nh-backup-panel .nh-backup__actions { display: flex; flex-wrap: wrap; gap: .5rem; }
  nh-backup-panel .nh-backup__actions button, nh-backup-panel dialog form button { margin: 0; }
  nh-backup-panel .nh-backup button:disabled { opacity: .65; cursor: default; }
  nh-backup-panel .nh-backup dialog {
    box-sizing: border-box; inline-size: min(35rem, calc(100% - 2rem)); padding: 1.25rem;
  }
  nh-backup-panel .nh-backup dialog h1 { margin: 0; font-size: 1rem; }
  nh-backup-panel .nh-backup dialog form { margin-block-start: 1rem; }
  nh-backup-panel [tabindex="-1"] { scroll-margin-block: 5rem; }
`;

if (typeof document !== "undefined" && "replaceSync" in CSSStyleSheet.prototype && "adoptedStyleSheets" in document) {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(css);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
}
