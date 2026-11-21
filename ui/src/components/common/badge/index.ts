import { nhBadgeStyles } from "./nh-badge.styles";

let stylesRegistered = false;

function registerBadgeStyles() {
  if (stylesRegistered || typeof document === "undefined") return;
  stylesRegistered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhBadgeStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // Test environment (e.g. jsdom) fallback
    }
  }
}

registerBadgeStyles();

export {
  NhBadge,
  type NhBadgeSize,
  type NhBadgeVariant,
} from "./nh-badge";
