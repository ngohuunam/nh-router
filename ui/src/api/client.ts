export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function parseErrorResponse(res: Response): Promise<never> {
  const raw = await res.text();
  let message = raw || `HTTP ${res.status}`;
  let detail: unknown = raw;
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    detail = parsed.detail ?? parsed;
    if (typeof parsed.detail === "string") {
      message = parsed.detail;
    } else if (Array.isArray(parsed.detail)) {
      message = parsed.detail.map((x) => (typeof x === "string" ? x : JSON.stringify(x))).join("; ");
    } else if (parsed.detail && typeof parsed.detail === "object") {
      const obj = parsed.detail as { errors?: string[]; message?: string };
      if (Array.isArray(obj.errors) && obj.errors.length > 0) {
        message = obj.errors.join("; ");
      } else if (obj.message) {
        message = obj.message;
      }
    }
  } catch {
    // raw text fallback
  }
  throw new ApiError(res.status, message, detail);
}

export async function apiGet<T = unknown>(url: string, options?: { signal?: AbortSignal }): Promise<T> {
  const init: RequestInit = { credentials: "same-origin" };
  if (options?.signal) init.signal = options.signal;
  const res = await fetch(url, init);
  if (!res.ok) await parseErrorResponse(res);
  return res.json() as Promise<T>;
}

export async function apiPost<T = unknown>(url: string, body: unknown = {}): Promise<T> {
  return sendJson<T>("POST", url, body);
}

export async function apiPut<T = unknown>(url: string, body: unknown): Promise<T> {
  return sendJson<T>("PUT", url, body);
}

export async function apiPatch<T = unknown>(url: string, body: unknown = {}): Promise<T> {
  return sendJson<T>("PATCH", url, body);
}

async function sendJson<T>(method: string, url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) await parseErrorResponse(res);
  return res.json() as Promise<T>;
}

export async function apiDelete<T = unknown>(url: string): Promise<T> {
  const res = await fetch(url, {
    method: "DELETE",
    credentials: "same-origin",
  });
  if (!res.ok) await parseErrorResponse(res);
  return res.json() as Promise<T>;
}

export function apiDownloadUrl(path: string, params: Record<string, string | string[] | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (Array.isArray(v)) {
      for (const item of v) {
        if (item) qs.append(k, item);
      }
    } else if (v !== undefined && v !== "") {
      qs.set(k, v);
    }
  }
  const s = qs.toString();
  return s ? `${path}?${s}` : path;
}

export type SseConnectionState = "connected" | "reconnecting" | "lost";

export interface SseSubscription {
  close: () => void;
}

export function startSseSubscription(
  onEvent: (ev: string, data: unknown) => void,
  onStatus?: (state: SseConnectionState, info: { attempts: number; lastEventAt: number }) => void,
): SseSubscription {
  let closed = false;
  let es: EventSource | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let lostTimer: ReturnType<typeof setTimeout> | null = null;
  let attempts = 0;
  let lastEventAt = Date.now();
  let disconnectedSince: number | null = null;

  const scheduleReconnect = () => {
    if (closed) return;
    if (disconnectedSince === null) disconnectedSince = Date.now();
    attempts += 1;
    const elapsed = Date.now() - disconnectedSince;
    onStatus?.(elapsed >= 15000 ? "lost" : "reconnecting", { attempts, lastEventAt });
    if (elapsed < 15000 && !lostTimer) {
      lostTimer = setTimeout(() => {
        lostTimer = null;
        if (!closed && disconnectedSince !== null) {
          onStatus?.("lost", { attempts, lastEventAt });
        }
      }, 15000 - elapsed);
    }
    const delay = Math.min(10000, 1000 * Math.pow(2, Math.min(attempts - 1, 3)));
    retryTimer = setTimeout(() => {
      retryTimer = null;
      void connect();
    }, delay);
  };

  const connect = async () => {
    if (closed) return;
    try {
      const { ticket } = await apiPost<{ ticket: string }>("/api/sse/ticket", {});
      if (closed) return;
      es = new EventSource(`/api/events?ticket=${encodeURIComponent(ticket)}`);
      const handleEv = (name: string) => (e: Event) => {
        lastEventAt = Date.now();
        disconnectedSince = null;
        attempts = 0;
        if (lostTimer) {
          clearTimeout(lostTimer);
          lostTimer = null;
        }
        onStatus?.("connected", { attempts, lastEventAt });
        try {
          onEvent(name, JSON.parse((e as MessageEvent).data));
        } catch {
          onEvent(name, {});
        }
      };
      for (const name of ["connected", "snapshot_reloaded", "routing_committed", "request_logged"]) {
        es.addEventListener(name, handleEv(name));
      }
      es.onerror = () => {
        es?.close();
        es = null;
        scheduleReconnect();
      };
    } catch {
      scheduleReconnect();
    }
  };

  void connect();

  return {
    close() {
      closed = true;
      if (retryTimer) clearTimeout(retryTimer);
      if (lostTimer) clearTimeout(lostTimer);
      es?.close();
      es = null;
    },
  };
}
