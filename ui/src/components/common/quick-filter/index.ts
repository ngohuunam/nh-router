import { nhQuickFilterStyles } from "./nh-quick-filter.styles";

let registered = false;
function registerQuickFilterStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhQuickFilterStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerQuickFilterStyles();

export { NhQuickFilter } from "./nh-quick-filter";
export type { NhFilterChip } from "./nh-quick-filter";
