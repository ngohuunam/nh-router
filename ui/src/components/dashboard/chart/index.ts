import { chartStyles } from "./nh-chart.styles";
export { NhChart, type NhChartMode } from "./nh-chart";
export type { NhChartPoint } from "./nh-chart.geometry";
export { chartStyles } from "./nh-chart.styles";

const STYLE_ID = "nh-chart-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = chartStyles;
  document.head.appendChild(style);
}
