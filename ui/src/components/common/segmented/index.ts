import { nhSegmentedStyles } from "./nh-segmented.styles";

let stylesRegistered = false;

function registerSegmentedStyles() {
  if (stylesRegistered || typeof document === "undefined") return;
  stylesRegistered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhSegmentedStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // Test environment (e.g. jsdom) fallback
    }
  }
}

registerSegmentedStyles();

export {
  NhSegmented,
  type NhSegmentedOption,
  type NhSegmentedSize,
  type NhSegmentedTone,
  type NhSegmentedVariant,
} from "./nh-segmented";
