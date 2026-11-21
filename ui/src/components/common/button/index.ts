import { nhButtonStyles } from "./nh-button.styles";

let stylesRegistered = false;

function registerButtonStyles() {
  if (stylesRegistered || typeof document === "undefined") return;
  stylesRegistered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhButtonStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // Test environment (e.g. jsdom) fallback
    }
  }
}

registerButtonStyles();

export {
  NhButton,
  type NhButtonSize,
  type NhButtonType,
  type NhButtonVariant,
} from "./nh-button";
