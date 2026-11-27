import type { NhToastInput } from "../components/common/toast";

export function pushToast(input: NhToastInput): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<NhToastInput>("nh-toast-push", { detail: input }));
}

export type LogViewMode = "requests" | "turns" | "sessions" | "diagnostics" | "system";

export interface NhNavigatePayload {
  tab: "dashboard" | "studio" | "providers" | "clients" | "logs";
  legId?: string;
  clientId?: string;
  providerId?: string;
  keyFingerprint?: string;
  logView?: LogViewMode;
  logFilter?: Record<string, string>;
  openRequestId?: string;
  openTurnKey?: string;
  openSessionId?: string;
}

export function navigateTo(payload: NhNavigatePayload): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<NhNavigatePayload>("nh-navigate", { detail: payload }));
}
