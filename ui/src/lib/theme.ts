export type ThemeMode = "light" | "dark" | "auto";

const STORAGE_KEY = "color-scheme";

function readStorage(): ThemeMode {
  try {
    const val = localStorage.getItem(STORAGE_KEY);
    if (val === "light" || val === "dark") return val;
  } catch {
    // Storage blocked
  }
  return "auto";
}

export function applyThemeMode(mode: ThemeMode, persist = true): void {
  const metaContent = mode === "auto" ? "light dark" : mode;
  if (typeof document !== "undefined") {
    let meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]');
    if (!meta && document.head) {
      meta = document.createElement("meta");
      meta.name = "color-scheme";
      document.head.appendChild(meta);
    }
    if (meta) meta.content = metaContent;

    if (mode === "auto") {
      document.documentElement.removeAttribute("data-theme");
    } else {
      document.documentElement.setAttribute("data-theme", mode);
    }
  }

  if (persist) {
    try {
      if (mode === "auto") {
        localStorage.removeItem(STORAGE_KEY);
      } else {
        localStorage.setItem(STORAGE_KEY, mode);
      }
    } catch {
      // Ignore storage error
    }
  }
}

export function getThemeMode(): ThemeMode {
  return readStorage();
}

export function subscribeThemeStorage(onChange: (mode: ThemeMode) => void): () => void {
  const handler = (e: StorageEvent) => {
    if (e.key !== null && e.key !== STORAGE_KEY) return;
    const mode = readStorage();
    applyThemeMode(mode, false);
    onChange(mode);
  };
  window.addEventListener("storage", handler);
  return () => window.removeEventListener("storage", handler);
}
