import { nhCollapsibleStyles } from "./nh-collapsible.styles";

let registered = false;
function registerCollapsibleStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhCollapsibleStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerCollapsibleStyles();

export { NhCollapsible } from "./nh-collapsible";
export type { NhCollapsibleTone, NhCollapsibleVariant } from "./nh-collapsible";
