import { nhErrorScriptDialogStyles } from "./nh-error-script-dialog.styles";
import "./nh-error-script-dialog";

let _registeredSheet: CSSStyleSheet | null = null;

export function registerErrorScriptDialogStyles(): void {
  if (typeof document === "undefined" || !("adoptedStyleSheets" in document)) return;
  if (!_registeredSheet) {
    _registeredSheet = new CSSStyleSheet();
    _registeredSheet.replaceSync(nhErrorScriptDialogStyles);
  }
  if (!document.adoptedStyleSheets.includes(_registeredSheet)) {
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, _registeredSheet];
  }
}

registerErrorScriptDialogStyles();

export { NhErrorScriptDialog } from "./nh-error-script-dialog";
export {
  formatStatusCodesText,
  formatStepSummaryChip,
  parseStatusCodesText,
  simulateErrorRuleMatch,
  type RuleMatchPreview,
} from "./nh-error-script-dialog.matcher";
export {
  CUSTOM_RULE_TEMPLATES,
  ERROR_CLASSES,
  MAX_BODY_PATTERN_LEN,
  MAX_CUSTOM_RULES,
  PRESET_SCRIPTS,
  STEP_OPTIONS,
  TURN_LIMIT_STEP_OPTIONS,
  cloneErrorScript,
  validateErrorScriptMap,
  type CustomErrorRule,
  type CustomRuleTemplate,
  type ErrorClassKey,
  type ErrorPresetKey,
  type ErrorScriptStep,
  type NhErrorScriptDonor,
  type NhErrorScriptMap,
  type StepActionKey,
  type StepBackoffMode,
} from "./nh-error-script-dialog.types";
