import { tagChipStyles } from "./nh-tag-chip.styles";
export { NhTagChip, hashTagColorIndex } from "./nh-tag-chip";
export { tagChipStyles } from "./nh-tag-chip.styles";

const STYLE_ID = "nh-tag-chip-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = tagChipStyles;
  document.head.appendChild(style);
}
