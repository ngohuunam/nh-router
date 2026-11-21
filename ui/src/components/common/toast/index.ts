import { nhToastStyles } from "./nh-toast.styles";

let stylesRegistered = false;

function registerToastStyles() {
  if (stylesRegistered || typeof document === "undefined") return;
  stylesRegistered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhToastStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // Test environment (e.g. jsdom) fallback
    }
  }
}

registerToastStyles();

export { NhToast } from "./nh-toast";
export type {
  NhToastInput,
  NhToastItem,
  NhToastVariant,
} from "./nh-toast.types";
