import { dangerZoneStyles } from "./nh-danger-zone.styles";
export { NhDangerZone } from "./nh-danger-zone";
export { dangerZoneStyles } from "./nh-danger-zone.styles";

const STYLE_ID = "nh-danger-zone-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = dangerZoneStyles;
  document.head.appendChild(style);
}
