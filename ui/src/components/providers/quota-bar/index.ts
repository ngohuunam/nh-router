import { quotaBarStyles } from "./nh-quota-bar.styles";
export { NhQuotaBar } from "./nh-quota-bar";
export { quotaBarStyles } from "./nh-quota-bar.styles";

const STYLE_ID = "nh-quota-bar-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = quotaBarStyles;
  document.head.appendChild(style);
}
