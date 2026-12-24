import { afterEach, expect, it, vi } from "vitest";
import "../components/app/backup/nh-backup-panel";

afterEach(() => { document.body.innerHTML = ""; sessionStorage.clear(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

it("shows backup scope, excluded data, and an understandable status in light DOM", async () => {
  const panel = document.createElement("nh-backup-panel");
  document.body.append(panel);
  await (panel as HTMLElement & { updateComplete: Promise<boolean> }).updateComplete;
  expect(panel.shadowRoot).toBeNull();
  expect(panel.textContent).toContain("request logs");
  expect(panel.textContent).toContain("cùng master key");
  expect(panel.textContent).toContain("API key");
  expect(panel.textContent).toContain("mật khẩu");
  expect(panel.querySelector('[role="status"]')?.textContent).toContain("Chưa có thao tác");
});

it("does not open destructive confirmation until a preflight succeeds", async () => {
  const panel = document.createElement("nh-backup-panel");
  document.body.append(panel);
  await (panel as HTMLElement & { updateComplete: Promise<boolean> }).updateComplete;
  expect(panel.querySelector("dialog")?.open).toBe(false);
  expect(panel.querySelector(".nh-backup__preview .nh-backup__danger")).toBeNull();
});

it("shows a native progress state and blocks duplicate file inspection", async () => {
  let release!: (response: Response) => void;
  const fetch = vi.fn(() => new Promise<Response>((resolve) => { release = resolve; }));
  vi.stubGlobal("fetch", fetch);
  const panel = document.body.appendChild(document.createElement("nh-backup-panel"));
  await panel.updateComplete;
  const input = panel.querySelector<HTMLInputElement>("#backup-file")!;
  Object.defineProperty(input, "files", { value: [new File(["archive"], "qa.zip")] });
  input.dispatchEvent(new Event("change"));
  await vi.waitFor(() => expect(panel.querySelector("progress")).not.toBeNull());
  expect(panel.querySelector("progress")?.hasAttribute("value")).toBe(false);
  expect(panel.querySelector("progress")?.getAttribute("aria-label")).toBe("Đang xử lý bản sao lưu");
  expect(input.disabled).toBe(true);
  input.dispatchEvent(new Event("change"));
  expect(fetch).toHaveBeenCalledTimes(1);
  release(new Response(JSON.stringify({ preflight_token: "qa", archive_sha256: "a", target_revision: "r1",
    expires_at: Date.now() / 1000 + 900, coverage: { server: "complete", browser: "absent", tray_config: "absent", ui_users: "complete" },
    diff: {}, warnings: [], log_preserved: true, browser: "absent", requires_same_key: true })));
  await vi.waitFor(() => expect(panel.querySelector(".nh-backup__preview")).not.toBeNull());
  expect(panel.querySelector("progress")).toBeNull();
  expect(panel.querySelector(".nh-backup__preview")?.textContent).toContain("Không có trong bản sao lưu");
  expect(panel.querySelector(".nh-backup__preview")?.textContent).toContain("Tray: Không có trong bản sao lưu");
  expect(panel.querySelector(".nh-backup__preview")?.textContent).toContain("Người dùng UI: Đầy đủ");
  expect(panel.querySelector(".nh-backup__preview")?.textContent).toContain("có thể không khớp catalog mới");
  expect(panel.querySelector(".nh-backup__preview")?.textContent).toContain("Cùng key: bắt buộc");
  expect(fetch).toHaveBeenCalledTimes(1);
  vi.spyOn(Date, "now").mockReturnValue(Date.now() + 901000);
  panel.querySelector<HTMLButtonElement>(".nh-backup__danger")!.click();
  await panel.updateComplete;
  expect(panel.querySelector('[role="alert"]')?.textContent).toContain("hết hạn");
  expect(panel.querySelector(".nh-backup__preview")).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it("shows portable credential warning without requiring the legacy source key", async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({
    preflight_token: "qa", archive_sha256: "a", target_revision: "r1", expires_at: Date.now() / 1000 + 900,
    coverage: { server: "complete", browser: "absent" }, diff: {},
    warnings: ["plaintext_credentials"], log_preserved: true, browser: "absent", requires_same_key: false,
  })));
  vi.stubGlobal("fetch", fetch);
  const panel = document.body.appendChild(document.createElement("nh-backup-panel"));
  await panel.updateComplete;
  const input = panel.querySelector<HTMLInputElement>("#backup-file")!;
  Object.defineProperty(input, "files", { value: [new File(["zip"], "portable.zip")] });
  input.dispatchEvent(new Event("change"));
  await vi.waitFor(() => expect(panel.querySelector(".nh-backup__preview")).not.toBeNull());
  const preview = panel.querySelector(".nh-backup__preview")?.textContent ?? "";
  expect(preview).toContain("Cùng key: không yêu cầu");
  expect(preview).toContain("API key/token");
  expect(preview).toContain("không bao gồm mật khẩu");
  expect(preview).not.toContain("Archive ciphertext");
});

it.each([
  { name: "missing key requirement", patch: { requires_same_key: undefined }, reason: "chưa đầy đủ" },
  { name: "invalid diff", patch: { diff: { clients: { added: "private-value", replaced: 1, removed: 0, unchanged: 0 } } }, reason: "chưa đầy đủ" },
  { name: "expired response", patch: { expires_at: 1 }, reason: "hết hạn" },
])("blocks destructive controls for $name", async ({ patch, reason }) => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({
    preflight_token: "qa", archive_sha256: "a", target_revision: "r1", expires_at: Date.now() / 1000 + 900,
    coverage: { server: "complete", browser: "absent" }, diff: {}, warnings: [], log_preserved: true,
    browser: "absent", requires_same_key: true, ...patch,
  })));
  vi.stubGlobal("fetch", fetch);
  const panel = document.body.appendChild(document.createElement("nh-backup-panel"));
  await panel.updateComplete;
  const input = panel.querySelector<HTMLInputElement>("#backup-file")!;
  Object.defineProperty(input, "files", { value: [new File(["zip"], "qa.zip")] });
  input.dispatchEvent(new Event("change"));
  await vi.waitFor(() => expect(panel.querySelector('[role="alert"]')?.textContent).toContain(reason));
  expect(panel.textContent).not.toContain("private-value");
  expect(panel.querySelector(".nh-backup__preview")).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it("blocks a preview without a log preservation guarantee", async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({
    preflight_token: "qa", archive_sha256: "a", target_revision: "r1", expires_at: Date.now() / 1000 + 900,
    coverage: { server: "complete", browser: "absent" }, diff: {}, warnings: [], log_preserved: false,
    browser: "absent", requires_same_key: true,
  })));
  vi.stubGlobal("fetch", fetch);
  const panel = document.body.appendChild(document.createElement("nh-backup-panel"));
  await panel.updateComplete;
  const input = panel.querySelector<HTMLInputElement>("#backup-file")!;
  Object.defineProperty(input, "files", { value: [new File(["zip"], "qa.zip")] });
  input.dispatchEvent(new Event("change"));
  await vi.waitFor(() => expect(panel.querySelector('[role="alert"]')?.textContent).toContain("nhật ký"));
  expect(panel.querySelector(".nh-backup__preview")).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it("reports failed preflight and keeps data unchanged", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Archive checksum mismatch." }), { status: 400 })));
  const panel = document.createElement("nh-backup-panel");
  document.body.append(panel);
  await (panel as HTMLElement & { updateComplete: Promise<boolean> }).updateComplete;
  const input = panel.querySelector<HTMLInputElement>("#backup-file")!;
  const file = new File(["invalid"], "bad.zip", { type: "application/zip" });
  Object.defineProperty(input, "files", { value: [file] });
  input.dispatchEvent(new Event("change"));
  await vi.waitFor(() => expect(panel.querySelector('[role="alert"]')?.textContent).toContain("Checksum không khớp"));
  expect(document.activeElement).toBe(panel.querySelector('[role="alert"]'));
  expect(panel.querySelector(".nh-backup__preview .nh-backup__danger")).toBeNull();
  expect(panel.querySelector('[role="status"]')?.textContent).toContain("không thay đổi");
});

it("explains the same-key failure without exposing server detail", async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({
    detail: "Archive ciphertext cannot be opened with supplied key",
  }), { status: 400 }));
  vi.stubGlobal("fetch", fetch);
  const panel = document.body.appendChild(document.createElement("nh-backup-panel"));
  await panel.updateComplete;
  const input = panel.querySelector<HTMLInputElement>("#backup-file")!;
  Object.defineProperty(input, "files", { value: [new File(["zip"], "qa.zip")] });
  input.dispatchEvent(new Event("change"));
  await vi.waitFor(() => expect(panel.querySelector('[role="alert"]')?.textContent).toContain("cùng khóa mã hóa"));
  expect(panel.textContent).not.toContain("Archive ciphertext");
  expect(fetch).toHaveBeenCalledTimes(1);
});
