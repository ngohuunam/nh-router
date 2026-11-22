import { nhNoteBoxStyles } from "./nh-note-box.styles";

let registered = false;
function registerNoteBoxStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhNoteBoxStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerNoteBoxStyles();

export { NhNoteBox } from "./nh-note-box";
export type { NhNoteBoxVariant } from "./nh-note-box";
