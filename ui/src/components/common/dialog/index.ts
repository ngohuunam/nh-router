import { nhDialogStyles } from "./nh-dialog.styles";

let stylesRegistered = false;

function registerDialogStyles() {
  if (stylesRegistered || typeof document === "undefined") return;
  stylesRegistered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhDialogStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // Test environment (e.g. jsdom) fallback
    }
  }
}

registerDialogStyles();

export { NhDialog } from "./nh-dialog";
