import type { TemplateResult } from "lit";

export type NhPopoverMode = "menu" | "tooltip" | "dropdown";
export type NhPopoverPlacement = "bottom-start" | "bottom-end";

export interface NhPopoverItem {
  id: string;
  label: string;
  description?: string;
  icon?: TemplateResult | null;
  danger?: boolean;
  disabled?: boolean;
  disabledReason?: string;
  separator?: boolean;
  checked?: boolean;
  keepOpen?: boolean;
}
