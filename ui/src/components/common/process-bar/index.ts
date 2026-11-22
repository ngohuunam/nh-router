import { nhProcessBarStyles } from "./nh-process-bar.styles";

let registered = false;
function registerProcessBarStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhProcessBarStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerProcessBarStyles();

export { NhProcessBar } from "./nh-process-bar";
export type { NhProcessBarVariant } from "./nh-process-bar";
