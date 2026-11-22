import { attemptListStyles } from "./nh-attempt-list.styles";
export { NhAttemptList, type NhAttemptItem } from "./nh-attempt-list";
export { attemptListStyles } from "./nh-attempt-list.styles";

const STYLE_ID = "nh-attempt-list-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = attemptListStyles;
  document.head.appendChild(style);
}
