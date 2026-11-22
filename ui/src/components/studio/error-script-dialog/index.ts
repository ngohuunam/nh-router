import { nhErrorScriptDialogStyles } from "./nh-error-script-dialog.styles";

let registered = false;
function registerErrorScriptDialogStyles() {
  if (registered || typeof document === "undefined") return;
  registered = true;
  if ("adoptedStyleSheets" in document && typeof CSSStyleSheet !== "undefined") {
    try {
      const sheet = new CSSStyleSheet();
      if (typeof sheet.replaceSync === "function") {
        sheet.replaceSync(nhErrorScriptDialogStyles);
        document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      }
    } catch {
      // jsdom fallback
    }
  }
}
registerErrorScriptDialogStyles();

export { NhErrorScriptDialog } from "./nh-error-script-dialog";
export {
  ERROR_CLASSES,
  PRESET_SCRIPTS,
  STEP_OPTIONS,
  cloneErrorScript,
  validateErrorScriptMap,
} from "./nh-error-script-dialog.types";
export type {
  ErrorClassKey,
  ErrorPresetKey,
  ErrorScriptStep,
  NhErrorScriptDonor,
  NhErrorScriptMap,
  StepActionKey,
} from "./nh-error-script-dialog.types";
