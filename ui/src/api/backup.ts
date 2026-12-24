import { exportBrowserStorage, restoreBrowserStorage, validateBrowserStorage, type BrowserStoragePayload, type BrowserRestoreReceipt } from "../lib/backup-storage";
import { apiPost } from "./client";

export interface BackupPreflight {
  preflight_token: string;
  archive_sha256: string;
  target_revision: string;
  expires_at: number;
  coverage: Record<string, string>;
  diff: Record<string, Record<string, number>>;
  warnings: string[];
  log_preserved: boolean;
  browser: "absent";
  requires_same_key: boolean;
}
export interface BackupApplyReceipt {
  operation_id: string;
  archive_sha256: string;
  persisted: boolean;
  runtime_synced: boolean;
  recovery_required: boolean;
  log_preserved: boolean;
  browser_pending: boolean;
  browser_failed: boolean;
}
export interface UiBackupExport { archive: Blob; browser: BrowserStoragePayload; coverage: "complete" | "partial" }
export interface UiBackupRestoreReceipt { server: BackupApplyReceipt; browser: BrowserRestoreReceipt | null; coverage: "complete" | "partial" | "absent" }

const MAX_ARCHIVE_BYTES = 256 * 1024 * 1024;
const encoder = new TextEncoder();
const decoder = new TextDecoder();
function u16(view: DataView, offset: number): number { return view.getUint16(offset, true); }
function u32(view: DataView, offset: number): number { return view.getUint32(offset, true); }
function put16(view: DataView, offset: number, value: number): void { view.setUint16(offset, value, true); }
function put32(view: DataView, offset: number, value: number): void { view.setUint32(offset, value, true); }
function crc32(data: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of data) { crc ^= byte; for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0); }
  return (crc ^ 0xffffffff) >>> 0;
}
function findEocd(data: Uint8Array, view: DataView): number {
  for (let i = data.length - 22; i >= Math.max(0, data.length - 65557); i--) {
    if (data[i] === 0x50 && data[i + 1] === 0x4b && data[i + 2] === 0x05 && data[i + 3] === 0x06) return i;
  }
  throw new Error("Backup ZIP directory is invalid.");
}
async function inflateZipEntry(zip: Uint8Array, view: DataView, centralOffset: number): Promise<Uint8Array> {
  const method = u16(view, centralOffset + 10), compressedSize = u32(view, centralOffset + 20);
  const local = u32(view, centralOffset + 42), nameLength = u16(view, local + 26), extraLength = u16(view, local + 28);
  const start = local + 30 + nameLength + extraLength;
  const compressed = zip.slice(start, start + compressedSize);
  if (method === 0) return compressed;
  if (method !== 8 || typeof DecompressionStream === "undefined") throw new Error("Browser backup requires ZIP deflate support.");
  const stream = new Blob([compressed.buffer as ArrayBuffer]).stream().pipeThrough(new DecompressionStream("deflate-raw" as CompressionFormat));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}
function makeStoredEntry(path: string, body: Uint8Array): { local: Uint8Array; central: Uint8Array } {
  const name = encoder.encode(path), crc = crc32(body);
  const local = new Uint8Array(30 + name.length + body.length), lv = new DataView(local.buffer);
  put32(lv, 0, 0x04034b50); put16(lv, 4, 20); put16(lv, 6, 0x0800); put16(lv, 8, 0);
  put32(lv, 14, crc); put32(lv, 18, body.length); put32(lv, 22, body.length); put16(lv, 26, name.length);
  local.set(name, 30); local.set(body, 30 + name.length);
  const central = new Uint8Array(46 + name.length), cv = new DataView(central.buffer);
  put32(cv, 0, 0x02014b50); put16(cv, 4, 20); put16(cv, 6, 20); put16(cv, 8, 0x0800); put16(cv, 10, 0);
  put32(cv, 16, crc); put32(cv, 20, body.length); put32(cv, 24, body.length); put16(cv, 28, name.length); central.set(name, 46);
  return { local, central };
}
async function addBrowserEntry(zip: Uint8Array, browser: BrowserStoragePayload): Promise<Uint8Array> {
  if (zip.length > MAX_ARCHIVE_BYTES) throw new Error("Backup archive exceeds 256 MiB.");
  const source = new DataView(zip.buffer, zip.byteOffset, zip.byteLength);
  const end = findEocd(zip, source);
  const count = u16(source, end + 10), directorySize = u32(source, end + 12), directoryOffset = u32(source, end + 16);
  if (count >= 64 || directoryOffset + directorySize !== end) throw new Error("Backup ZIP directory is unsupported.");
  const locals: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let manifest: Record<string, unknown> | undefined;
  const browserBytes = encoder.encode(JSON.stringify(browser));
  const browserDigest = [...new Uint8Array(await crypto.subtle.digest("SHA-256", browserBytes))].map(x => x.toString(16).padStart(2, "0")).join("");
  let cursor = directoryOffset;
  for (let i = 0; i < count; i++) {
    if (u32(source, cursor) !== 0x02014b50) throw new Error("Backup ZIP directory is invalid.");
    const nameLen = u16(source, cursor + 28), extraLen = u16(source, cursor + 30), commentLen = u16(source, cursor + 32);
    const oldLocal = u32(source, cursor + 42), localName = u16(source, oldLocal + 26), localExtra = u16(source, oldLocal + 28);
    const path = decoder.decode(zip.subarray(cursor + 46, cursor + 46 + nameLen));
    if (path === "browser/state.json") throw new Error("Archive already has a browser storage entry.");
    if (path === "manifest.json") {
      const bytes = await inflateZipEntry(zip, source, cursor);
      manifest = JSON.parse(decoder.decode(bytes)) as Record<string, unknown>;
      if (!Array.isArray(manifest.entries)) throw new Error("Backup manifest entries are invalid.");
      manifest.entries.push({ path: "browser/state.json", kind: "browser", row_count: null,
        bytes: browserBytes.length, sha256: browserDigest });
      manifest.entries.sort((a, b) => String((a as Record<string, unknown>).path).localeCompare(String((b as Record<string, unknown>).path)));
      manifest.coverage = { ...(manifest.coverage as Record<string, unknown> || {}), browser: browser.coverage.status };
      const replacement = makeStoredEntry(path, encoder.encode(JSON.stringify(manifest)));
      const newOffset = locals.reduce((sum, item) => sum + item.length, 0);
      put32(new DataView(replacement.central.buffer), 42, newOffset);
      locals.push(replacement.local); central.push(replacement.central); cursor += 46 + nameLen + extraLen + commentLen;
      continue;
    }
    const localEnd = oldLocal + 30 + localName + localExtra + u32(source, cursor + 20);
    if (localEnd > directoryOffset) throw new Error("Backup ZIP entry is invalid.");
    const local = zip.slice(oldLocal, localEnd); const centralEntry = zip.slice(cursor, cursor + 46 + nameLen + extraLen + commentLen);
    const newOffset = locals.reduce((sum, item) => sum + item.length, 0);
    put32(new DataView(centralEntry.buffer), 42, newOffset);
    locals.push(local); central.push(centralEntry); cursor += centralEntry.length;
  }
  if (cursor !== end) throw new Error("Backup ZIP directory has trailing data.");
  if (!manifest) throw new Error("Backup manifest is missing.");
  const browserEntry = makeStoredEntry("browser/state.json", browserBytes);
  put32(new DataView(browserEntry.central.buffer), 42, locals.reduce((sum, item) => sum + item.length, 0));
  locals.push(browserEntry.local); central.push(browserEntry.central);
  const newDirectory = central.reduce((sum, item) => sum + item.length, 0);
  const directory = new Uint8Array(newDirectory); let offset = 0; for (const item of central) { directory.set(item, offset); offset += item.length; }
  const eocd = zip.slice(end, end + 22); const outEocd = new DataView(eocd.buffer); put16(outEocd, 8, count + 1); put16(outEocd, 10, count + 1);
  put32(outEocd, 12, newDirectory); put32(outEocd, 16, locals.reduce((sum, item) => sum + item.length, 0));
  const size = locals.reduce((sum, item) => sum + item.length, 0) + directory.length + eocd.length;
  if (size > MAX_ARCHIVE_BYTES) throw new Error("Backup archive exceeds 256 MiB.");
  const output = new Uint8Array(size); offset = 0;
  for (const item of locals) { output.set(item, offset); offset += item.length; }
  output.set(directory, offset); offset += directory.length; output.set(eocd, offset);
  return output;
}
export async function readBrowserBackup(archive: Uint8Array): Promise<BrowserStoragePayload | null> {
  const view = new DataView(archive.buffer, archive.byteOffset, archive.byteLength);
  const end = findEocd(archive, view); const count = u16(view, end + 10); let cursor = u32(view, end + 16);
  for (let i = 0; i < count; i++) {
    if (u32(view, cursor) !== 0x02014b50) throw new Error("Backup ZIP directory is invalid.");
    const nameLength = u16(view, cursor + 28), extraLength = u16(view, cursor + 30), commentLength = u16(view, cursor + 32);
    const name = decoder.decode(archive.subarray(cursor + 46, cursor + 46 + nameLength));
    if (name === "browser/state.json") {
      const local = u32(view, cursor + 42);
      if (u32(view, local) !== 0x04034b50 || u16(view, local + 8) !== 0) throw new Error("Browser backup entry is unsupported.");
      const localName = u16(view, local + 26), localExtra = u16(view, local + 28), size = u32(view, local + 22);
      const start = local + 30 + localName + localExtra; const bytes = archive.subarray(start, start + size);
      if (bytes.length !== size || crc32(bytes) !== u32(view, cursor + 16)) throw new Error("Browser backup checksum is invalid.");
      return JSON.parse(decoder.decode(bytes)) as BrowserStoragePayload;
    }
    cursor += 46 + nameLength + extraLength + commentLength;
  }
  return null;
}

/** Capture browser state beside the server archive without ever sending it to an endpoint that ignores it. */
export async function exportUiBackup(storage: Storage = localStorage): Promise<UiBackupExport> {
  const [response, browser] = await Promise.all([
    fetch("/api/backup/export", { method: "POST", credentials: "same-origin", cache: "no-store" }),
    exportBrowserStorage(storage),
  ]);
  if (!response.ok) throw new Error(`Backup export failed (${response.status}).`);
  const packed = await addBrowserEntry(new Uint8Array(await response.arrayBuffer()), browser);
  return { archive: new Blob([packed.slice().buffer as ArrayBuffer], { type: "application/zip" }), browser, coverage: browser.coverage.status };
}
export async function preflightBackup(archive: Blob): Promise<BackupPreflight> {
  const response = await fetch("/api/backup/preflight", { method: "POST", credentials: "same-origin", cache: "no-store",
    headers: { "Content-Type": "application/zip" }, body: archive });
  if (!response.ok) throw new Error(`Backup preflight failed (${response.status}).`);
  const result = await response.json() as BackupPreflight;
  return result;
}
export async function applyBackup(preflight: BackupPreflight, archive: Blob, storage: Storage = localStorage): Promise<UiBackupRestoreReceipt> {
  const archiveBytes = new Uint8Array(await new Promise<ArrayBuffer>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(archive);
  }));
  const browser = await readBrowserBackup(archiveBytes);
  if (browser) {
    await validateBrowserStorage(browser);
    const bytes = encoder.encode(JSON.stringify(browser));
    if (preflight.coverage?.browser !== browser.coverage.status) throw new Error("Browser backup coverage does not match preflight.");
    const view = new DataView(archiveBytes.buffer, archiveBytes.byteOffset, archiveBytes.byteLength);
    const end = findEocd(archiveBytes, view); let cursor = u32(view, end + 16);
    let matched = false;
    for (let i = 0; i < u16(view, end + 10); i++) {
      const nameLen = u16(view, cursor + 28), extraLen = u16(view, cursor + 30), commentLen = u16(view, cursor + 32);
      const name = decoder.decode(archiveBytes.subarray(cursor + 46, cursor + 46 + nameLen));
      if (name === "browser/state.json") matched = u32(view, cursor + 16) === crc32(bytes);
      cursor += 46 + nameLen + extraLen + commentLen;
    }
    if (!matched) throw new Error("Browser backup entry failed integrity validation.");
  }
  const server = await apiPost<BackupApplyReceipt>("/api/backup/apply", {
    preflight_token: preflight.preflight_token, archive_sha256: preflight.archive_sha256,
    target_revision: preflight.target_revision, confirm_digest: preflight.archive_sha256,
  });
  if (!server.persisted || !browser) return { server, browser: null, coverage: browser ? "partial" : "absent" };
  try {
    const receipt = await restoreBrowserStorage(browser, storage);
    return { server, browser: receipt, coverage: browser.coverage.status };
  } catch {
    return { server: { ...server, browser_failed: true }, browser: null, coverage: "partial" };
  }
}
