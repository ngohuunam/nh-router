import { paginationStyles } from "./nh-pagination.styles";
export { NhPagination, computePaginationWindow } from "./nh-pagination";
export { paginationStyles } from "./nh-pagination.styles";

const STYLE_ID = "nh-pagination-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = paginationStyles;
  document.head.appendChild(style);
}
