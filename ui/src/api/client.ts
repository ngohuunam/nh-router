export async function apiGet<T = unknown>(url: string): Promise<T> {
  const res = await fetch(url, { credentials: "same-origin" });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<T>;
}

export async function apiPost<T = unknown>(url: string, body: unknown = {}): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<T>;
}

export async function apiPatch<T = unknown>(url: string, body: unknown = {}): Promise<T> {
  const res = await fetch(url, {
    method: "PATCH",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<T>;
}

export async function apiDelete<T = unknown>(url: string): Promise<T> {
  const res = await fetch(url, {
    method: "DELETE",
    credentials: "same-origin",
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<T>;
}

export async function connectSseWithTicket(onEvent: (ev: string, data: unknown) => void): Promise<EventSource | null> {
  try {
    const { ticket } = await apiPost<{ ticket: string }>("/api/sse/ticket", {});
    const es = new EventSource(`/api/events?ticket=${encodeURIComponent(ticket)}`);
    for (const name of ["connected", "snapshot_reloaded", "routing_committed"]) {
      es.addEventListener(name, (e) => {
        try {
          onEvent(name, JSON.parse((e as MessageEvent).data));
        } catch {
          onEvent(name, {});
        }
      });
    }
    return es;
  } catch {
    return null;
  }
}
