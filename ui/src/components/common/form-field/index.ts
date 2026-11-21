import { nhFormFieldStyles } from "./nh-form-field.styles";

let stylesRegistered = false;

function registerFormFieldStyles() {
  if (stylesRegistered || typeof document === "undefined") return;
  stylesRegistered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhFormFieldStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // Test environment (e.g. jsdom) fallback
    }
  }
}

registerFormFieldStyles();

export {
  NhFormField,
  type NhFormFieldInputType,
  type NhFormFieldKind,
} from "./nh-form-field";
