import { nhPopoverStyles } from "./nh-popover.styles";

let registered = false;
function registerPopoverStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhPopoverStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerPopoverStyles();

export { NhPopover } from "./nh-popover";
export type { NhPopoverItem, NhPopoverMode, NhPopoverPlacement } from "./nh-popover.types";
