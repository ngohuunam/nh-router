import { afterEach, expect, it, vi } from "vitest";
import { applyBackup, exportUiBackup, preflightBackup, readBrowserBackup, type BackupPreflight } from "../api/backup";
import { ACTIVE_USER_STORAGE_KEY } from "../lib/ui-state";

afterEach(() => { vi.unstubAllGlobals(); localStorage.clear(); });

it("embeds browser storage in the exported ZIP and posts raw ZIP bytes for preflight", async () => {
  localStorage.setItem(ACTIVE_USER_STORAGE_KEY, "alice");
  const encoder = new TextEncoder();
  const name = encoder.encode("manifest.json"), body = encoder.encode(JSON.stringify({ entries: [], coverage: { server: "complete", browser: "absent" } }));
  const local = new Uint8Array(30 + name.length + body.length); const lv = new DataView(local.buffer);
  lv.setUint32(0, 0x04034b50, true); lv.setUint16(4, 20, true); lv.setUint16(26, name.length, true); lv.setUint32(18, body.length, true); lv.setUint32(22, body.length, true);
  local.set(name, 30); local.set(body, 30 + name.length);
  const central = new Uint8Array(46 + name.length); const cv = new DataView(central.buffer);
  cv.setUint32(0, 0x02014b50, true); cv.setUint16(4, 20, true); cv.setUint16(6, 20, true); cv.setUint16(28, name.length, true); cv.setUint32(20, body.length, true); cv.setUint32(24, body.length, true); central.set(name, 46);
  const end = new Uint8Array(22); const ev = new DataView(end.buffer); ev.setUint32(0, 0x06054b50, true); ev.setUint16(8, 1, true); ev.setUint16(10, 1, true); ev.setUint32(12, central.length, true); ev.setUint32(16, local.length, true);
  const zip = new Uint8Array(local.length + central.length + end.length); zip.set(local); zip.set(central, local.length); zip.set(end, local.length + central.length);
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(new Response(zip.buffer as ArrayBuffer)).mockResolvedValueOnce(new Response(JSON.stringify({ preflight_token: "t" }), { status: 200 })));
  const exported = await exportUiBackup();
  const bytes = await new Promise<ArrayBuffer>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result as ArrayBuffer); reader.onerror = () => reject(reader.error); reader.readAsArrayBuffer(exported.archive); });
  expect((await readBrowserBackup(new Uint8Array(bytes)))?.entries.find(x => x.key === ACTIVE_USER_STORAGE_KEY)?.value).toBe("alice");
  await preflightBackup(exported.archive);
  const call = vi.mocked(fetch).mock.calls[1]!;
  expect(call[0]).toBe("/api/backup/preflight");
  expect(call[1]?.body).toBe(exported.archive);
  expect(vi.mocked(fetch).mock.calls[0]?.[1]).toMatchObject({
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
  });
});

it("applies server first and reports browser failure without undoing server persistence", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
    operation_id: "op", archive_sha256: "d", persisted: true, runtime_synced: true, recovery_required: false,
    log_preserved: true, browser_pending: false, browser_failed: false,
  }), { status: 200 })));
  const preflight = { preflight_token: "t", archive_sha256: "d", target_revision: "r", coverage: { browser: "complete" } } as unknown as BackupPreflight;
  const encoder = new TextEncoder();
  const name = encoder.encode("manifest.json"), body = encoder.encode(JSON.stringify({ entries: [], coverage: { browser: "complete" } }));
  const local = new Uint8Array(30 + name.length + body.length), lv = new DataView(local.buffer);
  lv.setUint32(0, 0x04034b50, true); lv.setUint16(4, 20, true); lv.setUint16(26, name.length, true); lv.setUint32(18, body.length, true); lv.setUint32(22, body.length, true); local.set(name, 30); local.set(body, 30 + name.length);
  const central = new Uint8Array(46 + name.length), cv = new DataView(central.buffer);
  cv.setUint32(0, 0x02014b50, true); cv.setUint16(4, 20, true); cv.setUint16(6, 20, true); cv.setUint16(28, name.length, true); cv.setUint32(20, body.length, true); cv.setUint32(24, body.length, true); central.set(name, 46);
  const end = new Uint8Array(22), ev = new DataView(end.buffer); ev.setUint32(0, 0x06054b50, true); ev.setUint16(8, 1, true); ev.setUint16(10, 1, true); ev.setUint32(12, central.length, true); ev.setUint32(16, local.length, true);
  const zip = new Uint8Array(local.length + central.length + end.length); zip.set(local); zip.set(central, local.length); zip.set(end, local.length + central.length);
  const result = await applyBackup(preflight, new Blob([zip.buffer as ArrayBuffer]));
  expect(result.server.persisted).toBe(true);
  expect(result.server.browser_failed).toBe(false);
  expect(result.coverage).toBe("absent");
  expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1);
});
