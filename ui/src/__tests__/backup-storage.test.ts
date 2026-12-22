import { afterEach, expect, it } from "vitest";
import { ACTIVE_USER_STORAGE_KEY, UI_STATE_PREFIX } from "../lib/ui-state";
import { exportBrowserStorage, restoreBrowserStorage, BrowserStorageError } from "../lib/backup-storage";
import { PRESET_SCRIPTS } from "../components/studio/error-script-dialog";

afterEach(() => { localStorage.clear(); sessionStorage.clear(); });

it("round trips only validated user UI keys and excludes session, tokens, and unknown keys", async () => {
  localStorage.setItem(ACTIVE_USER_STORAGE_KEY, "alice");
  localStorage.setItem(`${UI_STATE_PREFIX}alice`, JSON.stringify({ tab: "logs", logs: { mode: "requests" } }));
  localStorage.setItem("nh_u_alice::color-scheme", "dark");
  localStorage.setItem("nh_u_alice::nh_col_logs", "0");
  localStorage.setItem("nh_u_alice::nh_logs_saved_presets_v1", JSON.stringify([{ id: "mine", name: "Mine", patch: { outcome: "error" } }]));
  localStorage.setItem("nh_u_alice::nh_error_script_library_v1", JSON.stringify({
    entries: [{ name: "Saved", preset: "standard", script: PRESET_SCRIPTS.standard }],
    defaultScript: { preset: "fail_fast", script: PRESET_SCRIPTS.fail_fast },
  }));
  localStorage.setItem("auth_token", "secret");
  sessionStorage.setItem("nh_active_draft_session_v1", "draft");
  const payload = await exportBrowserStorage();
  expect(payload.coverage.status).toBe("complete");
  expect(payload.entries.some(x => x.key === "auth_token")).toBe(false);
  expect(payload.entries.some(x => x.key === "nh_active_draft_session_v1")).toBe(false);
  localStorage.setItem("nh_u_alice::color-scheme", "light");
  localStorage.removeItem("nh_u_alice::nh_error_script_library_v1");
  await restoreBrowserStorage(payload);
  expect(localStorage.getItem("nh_u_alice::color-scheme")).toBe("dark");
  expect(JSON.parse(localStorage.getItem("nh_u_alice::nh_error_script_library_v1") || "{}").defaultScript.preset).toBe("fail_fast");
  expect(localStorage.getItem("auth_token")).toBe("secret");
  expect(sessionStorage.getItem("nh_active_draft_session_v1")).toBe("draft");
});

it("reports corrupt known data as partial and refuses corrupt payload before touching storage", async () => {
  localStorage.setItem(ACTIVE_USER_STORAGE_KEY, "alice");
  localStorage.setItem(`${UI_STATE_PREFIX}alice`, "{bad");
  const payload = await exportBrowserStorage();
  expect(payload.coverage.status).toBe("partial");
  const snapshot = localStorage.getItem(`${UI_STATE_PREFIX}alice`);
  await expect(restoreBrowserStorage({ ...payload, checksum: "0".repeat(64) })).rejects.toBeInstanceOf(BrowserStorageError);
  expect(localStorage.getItem(`${UI_STATE_PREFIX}alice`)).toBe(snapshot);
});

it("rolls back touched keys when a quota error happens midway", async () => {
  const source = new Map<string, string>([[ACTIVE_USER_STORAGE_KEY, "alice"]]);
  const payload = await exportBrowserStorage({
    get length() { return source.size; }, key: i => [...source.keys()][i] ?? null,
    getItem: key => source.get(key) ?? null, setItem: (key, value) => { source.set(key, value); },
    removeItem: key => { source.delete(key); }, clear: () => source.clear(),
  } as Storage);
  const target = new Map<string, string>();
  let writes = 0;
  const storage = {
    get length() { return target.size; }, key: (i: number) => [...target.keys()][i] ?? null,
    getItem: (k: string) => target.get(k) ?? null,
    setItem(k: string, v: string) { writes++; if (writes === 1) throw new DOMException("full", "QuotaExceededError"); target.set(k, v); },
    removeItem: (k: string) => { target.delete(k); }, clear: () => target.clear(),
  } as Storage;
  await expect(restoreBrowserStorage(payload, storage)).rejects.toMatchObject({ code: "browser_quota" });
  expect(target.size).toBe(0);
});

it("rejects prototype and out of allowlist keys", async () => {
  const payload = await exportBrowserStorage();
  const entries = [...payload.entries, { key: "__proto__", status: "captured" as const, value: "{}" }];
  await expect(restoreBrowserStorage({ ...payload, entries })).rejects.toBeInstanceOf(BrowserStorageError);
});

it("rejects inconsistent coverage before changing allowlisted storage", async () => {
  localStorage.setItem(ACTIVE_USER_STORAGE_KEY, "alice");
  localStorage.setItem("nh_u_alice::color-scheme", "light");
  const payload = await exportBrowserStorage();
  payload.coverage.captured += 1;
  await expect(restoreBrowserStorage(payload)).rejects.toBeInstanceOf(BrowserStorageError);
  expect(localStorage.getItem("nh_u_alice::color-scheme")).toBe("light");
});

it("rejects inconsistent coverage before changing allowlisted storage", async () => {
  localStorage.setItem(ACTIVE_USER_STORAGE_KEY, "alice");
  localStorage.setItem("nh_u_alice::color-scheme", "light");
  const payload = await exportBrowserStorage();
  payload.coverage.captured += 1;
  await expect(restoreBrowserStorage(payload)).rejects.toBeInstanceOf(BrowserStorageError);
  expect(localStorage.getItem("nh_u_alice::color-scheme")).toBe("light");
});
