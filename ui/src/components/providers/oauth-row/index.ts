import { oauthRowStyles } from "./nh-oauth-row.styles";
export { NhOAuthRow, type NhOAuthAction, type NhOAuthStatus } from "./nh-oauth-row";
export { oauthRowStyles } from "./nh-oauth-row.styles";

const STYLE_ID = "nh-oauth-row-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = oauthRowStyles;
  document.head.appendChild(style);
}
