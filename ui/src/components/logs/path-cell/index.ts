import { pathCellStyles } from "./nh-path-cell.styles";
export { NhPathCell, type NhPathHop } from "./nh-path-cell";
export { pathCellStyles } from "./nh-path-cell.styles";

const STYLE_ID = "nh-path-cell-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = pathCellStyles;
  document.head.appendChild(style);
}
