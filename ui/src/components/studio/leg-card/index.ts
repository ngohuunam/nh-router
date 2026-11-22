import { nhLegCardStyles } from "./nh-leg-card.styles";

let registered = false;
function registerLegCardStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhLegCardStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerLegCardStyles();

export { NhLegCard } from "./nh-leg-card";
export type { NhLegCapChip, NhLegCardStatus } from "./nh-leg-card";
