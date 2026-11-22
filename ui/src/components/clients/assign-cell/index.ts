import { assignCellStyles } from "./nh-assign-cell.styles";
export { NhAssignCell } from "./nh-assign-cell";
export { assignCellStyles } from "./nh-assign-cell.styles";

const STYLE_ID = "nh-assign-cell-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = assignCellStyles;
  document.head.appendChild(style);
}
