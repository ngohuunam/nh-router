import { nhLogsFilterBarStyles } from "./nh-logs-filter-bar.styles";
export { NhLogsFilterBar } from "./nh-logs-filter-bar";
export { nhLogsFilterBarStyles } from "./nh-logs-filter-bar.styles";
export * from "./nh-logs-filter-bar.types";

const STYLE_ID = "nh-logs-filter-bar-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = nhLogsFilterBarStyles;
  document.head.appendChild(style);
}
