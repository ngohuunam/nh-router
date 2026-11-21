import type { ToastTimerState } from "./nh-toast.types";

export class ToastTimerPool {
  private _timers = new Map<string, ToastTimerState>();

  start(id: string, durationMs: number, onTimeout: (id: string) => void): void {
    this._timers.set(id, {
      remainingMs: durationMs,
      startedAt: Date.now(),
      timerId: setTimeout(() => onTimeout(id), durationMs),
      pausedReasons: new Set(),
    });
  }

  pause(id: string, reason: "focus" | "hover"): void {
    const t = this._timers.get(id);
    if (!t) return;
    if (t.pausedReasons.size === 0 && t.timerId !== null) {
      clearTimeout(t.timerId);
      t.timerId = null;
      t.remainingMs = Math.max(0, t.remainingMs - (Date.now() - t.startedAt));
    }
    t.pausedReasons.add(reason);
  }

  resume(id: string, reason: "focus" | "hover", onTimeout: (id: string) => void): void {
    const t = this._timers.get(id);
    if (!t) return;
    t.pausedReasons.delete(reason);
    if (t.pausedReasons.size === 0 && t.timerId === null) {
      t.startedAt = Date.now();
      t.timerId = setTimeout(() => onTimeout(id), t.remainingMs);
    }
  }

  clear(id: string): void {
    const t = this._timers.get(id);
    if (!t) return;
    if (t.timerId !== null) clearTimeout(t.timerId);
    this._timers.delete(id);
  }

  clearAll(): void {
    for (const id of [...this._timers.keys()]) this.clear(id);
  }
}
