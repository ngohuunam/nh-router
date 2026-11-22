import { nhSelectStyles } from "./nh-select.styles";

let registered = false;
function registerSelectStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhSelectStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerSelectStyles();

export { NhSelect } from "./nh-select";
export type { NhSelectOption } from "./nh-select";
