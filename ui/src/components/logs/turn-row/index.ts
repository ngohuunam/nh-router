import { turnRowStyles } from "./nh-turn-row.styles";
export { NhTurnRow, type NhTurnChildRequest } from "./nh-turn-row";
export { turnRowStyles } from "./nh-turn-row.styles";

const STYLE_ID = "nh-turn-row-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = turnRowStyles;
  document.head.appendChild(style);
}
