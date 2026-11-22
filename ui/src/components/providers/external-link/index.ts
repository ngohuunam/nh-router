import { externalLinkStyles } from "./nh-external-link.styles";
export { NhExternalLink, normalizeSafeExternalUrl } from "./nh-external-link";
export { externalLinkStyles } from "./nh-external-link.styles";

const STYLE_ID = "nh-external-link-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = externalLinkStyles;
  document.head.appendChild(style);
}
