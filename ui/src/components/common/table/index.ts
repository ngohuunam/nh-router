import { nhTableStyles } from "./nh-table.styles";

let stylesRegistered = false;

export function registerTableStyles(): void {
  if (stylesRegistered || typeof document === "undefined" || !("adoptedStyleSheets" in document)) {
    return;
  }
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(nhTableStyles);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  stylesRegistered = true;
}

registerTableStyles();

export { NhTable } from "./nh-table";
export type { NhTableAlign, NhTableColumn, NhTableSortDirection } from "./nh-table";
