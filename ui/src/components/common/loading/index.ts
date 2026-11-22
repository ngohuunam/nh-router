import { nhLoadingStyles } from "./nh-loading.styles";

let registered = false;
function registerLoadingStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhLoadingStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerLoadingStyles();

export { NhLoading } from "./nh-loading";
export type { NhLoadingPreset, NhLoadingVariant } from "./nh-loading";
