import { maskedSecretStyles } from "./nh-masked-secret.styles";
export { NhMaskedSecret } from "./nh-masked-secret";
export { maskSecretValue } from "./nh-masked-secret.helpers";
export { maskedSecretStyles } from "./nh-masked-secret.styles";

const STYLE_ID = "nh-masked-secret-styles";
if (typeof document !== "undefined" && !document.getElementById(STYLE_ID)) {
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = maskedSecretStyles;
  document.head.appendChild(style);
}
