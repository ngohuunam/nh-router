import { nhEmptyStateStyles } from "./nh-empty-state.styles";

let stylesRegistered = false;

function registerEmptyStateStyles() {
  if (stylesRegistered || typeof document === "undefined") return;
  stylesRegistered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhEmptyStateStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // Test environment (e.g. jsdom) fallback
    }
  }
}

registerEmptyStateStyles();

export { NhEmptyState } from "./nh-empty-state";
