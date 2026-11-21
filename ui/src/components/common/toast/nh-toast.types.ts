export type NhToastVariant = "success" | "info" | "warning" | "error";

export interface NhToastInput {
  id?: string;
  variant?: NhToastVariant;
  title: string;
  description?: string;
  actionLabel?: string;
  durationMs?: number;
  triggerEl?: HTMLElement | null;
}

export interface NhToastItem {
  id: string;
  variant: NhToastVariant;
  title: string;
  description: string;
  actionLabel?: string;
  durationMs: number;
  triggerEl: HTMLElement | null;
}

export interface ToastTimerState {
  remainingMs: number;
  startedAt: number;
  timerId: ReturnType<typeof setTimeout> | null;
  pausedReasons: Set<"focus" | "hover">;
}
