const appCaches = new WeakMap<Element, Map<string, unknown>>();

function resolveScope(host: Element): Element | null {
  return host.closest("nh-app");
}

export function readScreenCache<T>(host: Element, key: string): T | undefined {
  const scope = resolveScope(host);
  if (!scope) return undefined;
  return appCaches.get(scope)?.get(key) as T | undefined;
}

export function writeScreenCache<T>(host: Element, key: string, value: T): void {
  const scope = resolveScope(host);
  if (!scope) return;
  let store = appCaches.get(scope);
  if (!store) {
    store = new Map<string, unknown>();
    appCaches.set(scope, store);
  }
  store.set(key, value);
}

export interface ReadyLatch {
  promise: Promise<void>;
  resolve: () => void;
}

export function createReadyLatch(): ReadyLatch {
  let done = false;
  let res!: () => void;
  const promise = new Promise<void>((r) => {
    res = r;
  });
  return {
    promise,
    resolve() {
      if (!done) {
        done = true;
        res();
      }
    },
  };
}
