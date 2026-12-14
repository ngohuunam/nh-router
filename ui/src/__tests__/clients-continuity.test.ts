import { afterEach, beforeEach, expect, it, vi } from "vitest";
import "../screens/screen-clients";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

const url = "/api/clients/c1/session-continuity";
const preset = {
  client_idle_timeout_s: 300, first_content_deadline_s: 285, transport_margin_s: 15,
  independent_provider_reserve_s: 75, heartbeat_s: 0,
};
const profile = {
  client_id: "c1", mode: "enabled", configured_policy: preset, revision: "r:1", effective_revision: "r:1",
  effective_policy: { ...preset, header_deadline_s: 285, hard_deadline_s: 3600, idle_s: 285, max_dispatches: 24 },
  policy_source: "client", effective_enabled: true, runtime_synced: true, validation_warnings: ["Đã giới hạn header"],
  derived_deadlines: { primary_s: 210, reserve_s: 75, margin_s: 15, first_s: 285, header_s: 285, hard_s: 3600, idle_s: 285 },
};
const inherited = { ...profile, mode: "inherit", configured_policy: {}, policy_source: "env_client",
  effective_policy: { ...profile.effective_policy, heartbeat_s: 20 } };
const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
const api = vi.fn<(path: string, options: RequestInit) => Promise<Response>>();
let firstEnabled = false;
const screen = () => document.querySelector("nh-screen-clients")!;
const dlg = () => screen().querySelector(".nh-continuity dialog")!;
const trigger = (id = "c1") => screen().querySelector<HTMLButtonElement>(`[data-continuity="${id}"] button`)!;
const field = (key: string) => dlg().querySelector<HTMLInputElement>(`[data-field="${key}"] input`)!;
const button = (label: string) => [...dlg().querySelectorAll("button")].find(b => b.textContent.trim() === label)!;
const body = (index: number) => JSON.parse(String(api.mock.calls[index][1].body));
const tick = (ms = 0) => vi.advanceTimersByTimeAsync(ms);
async function click(label: string) {
  button(label).click();
  await tick();
}
async function fill(key: string, value: string) {
  const input = field(key);
  input.value = value;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new Event("focusout", { bubbles: true }));
  await tick();
}
async function open(value: unknown = profile) {
  api.mockResolvedValueOnce(response(value));
  trigger().click();
  await tick(350);
  expect(dlg().hasAttribute("open")).toBe(true);
}
beforeEach(async () => {
  vi.useFakeTimers();
  firstEnabled = false;
  api.mockReset().mockImplementation(async () => response(profile));
  const clients = ["inherit", "inherit", "enabled", "disabled"].map((mode, i) => ({
    id: `c${i + 1}`, name: `Client ${i + 1}`, enabled: true, token: "sample", token_masked: "••••",
    assignments: { TEXT_TOOL: "tpl" }, session_continuity: { mode, effective_enabled: i === 1 || i === 2 },
  }));
  vi.stubGlobal("fetch", async (path: string, options: RequestInit) => {
    if (path.includes("session-continuity") || options?.method) return api(path, options);
    clients[0].session_continuity.effective_enabled = firstEnabled;
    return response(path === "/api/clients" ? { clients } : path === "/api/antigravity/status" ? null : {});
  });
  document.body.append(document.createElement("nh-screen-clients"));
  await tick();
});
afterEach(() => {
  document.body.replaceChildren();
  sessionStorage.removeItem("nh:continuity:undo:c1");
  vi.useRealTimers();
  vi.unstubAllGlobals();
  resetWorkspaceConfigForTests();
});

it("renders all four list states without detail calls, then hydrates one client without preview", async () => {
  expect([...screen().querySelectorAll("[data-continuity] button")].map(b => b.textContent.trim()))
    .toEqual(["Kế thừa · Tắt", "Kế thừa · Bật", "Đang bật", "Đã tắt"]);
  expect(api).not.toHaveBeenCalled();
  await open();
  expect(dlg().textContent).toContain("Bảo vệ phiên — Session Continuity");
  expect(field("header_deadline_s").value).toBe("600");
  expect(dlg().textContent).toContain("Đã giới hạn header");
  expect(button("Lưu").disabled).toBe(true);
  expect(api).toHaveBeenCalledTimes(1);
});

it("keeps inherited heartbeat separate, applies preset explicitly and saves only this profile", async () => {
  await open(inherited);
  expect(field("heartbeat")).toBeNull();
  await click("Bật riêng");
  expect(field("heartbeat").checked).toBe(false);
  expect(field("client_idle_timeout_s").value).toBe("");
  await click("Preset 300 giây");
  expect(button("Lưu").disabled).toBe(true);
  await tick(400);
  expect(api.mock.calls[1][0]).toBe(`${url}/preview`);
  expect(api.mock.calls[1][1].method).toBe("POST");
  expect(body(1)).toEqual({ mode: "enabled", configured_policy: { ...preset, stream: { mode: "direct" } }, revision: "r:1" });
  for (const range of ["0–210", "210–285", "285–300"]) expect(dlg().textContent).toContain(range);
  await click("Lưu");
  expect(api.mock.calls[2][0]).toBe(url);
  expect(api.mock.calls[2][1].method).toBe("PUT");
  expect(body(2)).toEqual(body(1));
  expect(dlg().hasAttribute("open")).toBe(false);
  expect(trigger().textContent).toContain("Đang bật");
  await open();
  expect(field("client_idle_timeout_s").value).toBe("300");
  expect(api).toHaveBeenCalledTimes(4);
});

it("rejects invalid fields before preview and handles decimal heartbeat opt-in and opt-out", async () => {
  await open();
  for (const [key, invalid, valid] of [["max_dispatches", "1.5", "24"], ["transport_margin_s", "300", "15"],
    ["independent_provider_reserve_s", "285", "75"], ["hard_deadline_s", "86401", "3600"]]) {
    await fill(key, invalid);
    await tick(400);
    expect(button("Lưu").disabled).toBe(true);
    expect(dlg().querySelector('[aria-invalid="true"]')).not.toBeNull();
    await fill(key, valid);
  }
  field("heartbeat").click();
  await tick();
  expect(dlg().textContent).toContain(": keepalive");
  await fill("heartbeat_s", "285");
  await tick(400);
  expect(api).toHaveBeenCalledTimes(1);
  await fill("heartbeat_s", "15.5");
  await tick(400);
  expect(body(1).configured_policy.heartbeat_s).toBe(15.5);
  field("heartbeat").click();
  await tick(400);
  expect(field("heartbeat_s")).toBeNull();
  expect(button("Lưu").disabled).toBe(true);
});

it("stages reset until Save and sends DELETE with the loaded revision", async () => {
  await open();
  api.mockImplementation(async () => response(inherited));
  await click("Khôi phục kế thừa");
  await tick(400);
  expect(body(1)).toEqual({ mode: "inherit", configured_policy: {}, revision: "r:1" });
  await click("Lưu");
  expect(api.mock.calls[2][0]).toBe(`${url}?revision=r%3A1`);
  expect(api.mock.calls[2][1].method).toBe("DELETE");
});

it("keeps edits across refresh, then cancels with no queued preview or write", async () => {
  await open();
  await fill("first_content_deadline_s", "222");
  firstEnabled = true;
  window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "snapshot_reloaded" } }));
  await tick();
  expect(trigger().textContent).toContain("Kế thừa · Bật");
  expect(field("first_content_deadline_s").value).toBe("222");
  expect(dlg().textContent).toContain("Chưa lưu");
  await click("Hủy");
  await tick(500);
  expect(api).toHaveBeenCalledTimes(1);
  await open();
  expect(field("first_content_deadline_s").value).toBe("285");
});

it("ignores stale detail on fast client switch and stale preview after another edit", async () => {
  let finish!: (r: Response) => void;
  const delay = () => new Promise<Response>(resolve => { finish = resolve; });
  api.mockImplementationOnce(delay);
  trigger().click();
  await tick(400);
  await click("Hủy");
  api.mockResolvedValueOnce(response({ ...profile, client_id: "c2" }));
  trigger("c2").click();
  await tick(400);
  finish(response(inherited));
  await tick();
  expect(dlg().textContent).toContain("Client 2");
  api.mockImplementationOnce(delay);
  await fill("first_content_deadline_s", "260");
  await tick(400);
  api.mockResolvedValueOnce(response({ ...profile, client_id: "c2", validation_warnings: ["Mới nhất"] }));
  await fill("first_content_deadline_s", "255");
  await tick(400);
  finish(response({ ...profile, client_id: "c2" }));
  await tick();
  expect(dlg().textContent).toContain("Mới nhất");
  expect(field("first_content_deadline_s").value).toBe("255");
});

it("recovers from GET and preview failures, handles a save conflict without silently replacing edits", async () => {
  api.mockResolvedValueOnce(response({ detail: "Lỗi tải" }, 503));
  trigger().click();
  await tick(400);
  expect(dlg().textContent).toContain("Lỗi tải");
  await click("Thử lại");
  api.mockResolvedValueOnce(response({ detail: "Lỗi xem trước" }, 422));
  await fill("idle_s", "200");
  await tick(400);
  expect(button("Lưu").disabled).toBe(true);
  expect(dlg().textContent).toContain("Lỗi xem trước");
  await click("Thử lại");
  await tick(400);
  api.mockResolvedValueOnce(response({ detail: "revision conflict" }, 409));
  await click("Lưu");
  expect(dlg().textContent).not.toContain("revision conflict");
  expect(dlg().textContent).toContain("đã thay đổi");
  expect(field("idle_s").value).toBe("200");
  expect(button("Lưu").disabled).toBe(true);
  await click("Tải lại");
  expect(field("idle_s").value).toBe("600");
});

it("disables duplicate submission and retries unsynced save using the returned revision", async () => {
  await open();
  const disabled = { ...profile, mode: "disabled", configured_policy: { stream: { mode: "direct" } }, effective_enabled: false };
  api.mockResolvedValueOnce(response(disabled));
  await click("Tắt riêng");
  await tick(400);
  let finish!: (r: Response) => void;
  api.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
  button("Lưu").click();
  button("Lưu").click();
  await tick();
  expect(api).toHaveBeenCalledTimes(3);
  expect(button("Hủy").disabled).toBe(true);
  const cancel = new Event("cancel", { cancelable: true });
  dlg().dispatchEvent(cancel);
  expect(cancel.defaultPrevented).toBe(true);
  expect(body(2)).toEqual({ mode: "disabled", configured_policy: disabled.configured_policy, revision: "r:1" });
  finish(response({ ...disabled, revision: "r:2", runtime_synced: false }));
  await tick();
  expect(dlg().textContent).toContain("chưa đồng bộ");
  api.mockResolvedValueOnce(response(disabled));
  await click("Lưu");
  expect(body(3).revision).toBe("r:2");
});

it("preserves explicit null and raw durations, even when the effective policy is clamped", async () => {
  const configured_policy = { client_idle_timeout_s: null, header_deadline_s: 800, idle_s: 720 };
  await open({ ...profile, configured_policy });
  expect(field("header_deadline_s").value).toBe("800");
  await fill("max_dispatches", "9");
  await tick(400);
  expect(body(1).configured_policy).toEqual({ ...configured_policy, max_dispatches: 9 });
  await click("Hủy");
  await open();
  await fill("client_idle_timeout_s", "");
  await tick(400);
  expect(body(3).configured_policy).toEqual({ ...preset, client_idle_timeout_s: null });
});

const legacy = { mode: "buffered", source: "provider_toggle", first_s: 240, max_dispatches: 2,
  provider_cap_s: 200, leg_cap_s: 90, attempt_cap_s: 90, max_bytes: 8388608, user_inactive: "stop" };
const unified = { ...legacy, source: "profile", first_s: 285, max_dispatches: 24, user_inactive: "error_script" };
const route = { provider_id: "p-a", leg_id: "l-1" };
const old = { ...profile, catalog_revision: 6, effective_streams: [{ ...route, ...legacy }] };
const scoped = { ...profile, configured_policy: { ...preset, stream: { mode: "buffered", provider_ids: ["p-a"] } },
  catalog_revision: 7, effective_streams: [{ ...route, ...unified }] };

it("previews and saves exact providers, never widens an empty selection, reloads and switches to direct", async () => {
  await open({ ...inherited, effective_streams: [{ ...route, ...legacy }, { ...route, ...legacy, leg_id: "l-2" }] });
  await click("Preset 300 giây");
  expect(button("Trực tiếp").getAttribute("aria-checked")).toBe("true");
  await click("Giữ đến khi hoàn tất");
  await click("Chọn Provider");
  await tick(300);
  expect(api).toHaveBeenCalledTimes(1);
  expect(button("Lưu").disabled).toBe(true);
  expect(dlg().querySelectorAll('[data-provider="p-a"] input')).toHaveLength(1);
  api.mockResolvedValueOnce(response(scoped));
  dlg().querySelector<HTMLInputElement>('[data-provider="p-a"] input')!.click();
  await tick(300);
  expect(body(1).configured_policy).toEqual(scoped.configured_policy);
  expect(dlg().textContent).toContain("chi phí");
  api.mockResolvedValueOnce(response({ ...scoped, revision: "r:2" }));
  await click("Lưu");
  expect(body(2)).toEqual(body(1));
  await open({ ...scoped, revision: "r:2" });
  expect(dlg().querySelector<HTMLInputElement>('[data-provider="p-a"] input')!.checked).toBe(true);
  expect(button("Lưu").disabled).toBe(true);
  await click("Tất cả Provider");
  await tick(300);
  expect(body(4).configured_policy.stream).toEqual({ mode: "buffered" });
  await click("Trực tiếp");
  await tick(300);
  expect(body(5).configured_policy.stream).toEqual({ mode: "direct" });
});

it("shows legacy limits, stages conversion with the preview catalog and restores the exact receipt after reopening", async () => {
  await open(old);
  for (const text of ["Cấu hình cũ", "p-a", "l-1", "240 giây", "90 giây", "2 lượt", "thiếu lượt"]) {
    expect(dlg().textContent).toContain(text);
  }
  const rollback = { client_id: "c1", mode: "enabled", configured_policy: preset, revision: "r:2" };
  api.mockResolvedValueOnce(response({ ...scoped, decision: "convert", stream_preview: [{ ...route, before: legacy, after: unified }] }));
  await click("Xem trước chuyển đổi");
  await tick(300);
  expect(body(1)).toEqual({ migrate_stream: true, revision: "r:1" });
  expect(api.mock.calls[1][0]).toBe(`${url}/preview`);
  for (const text of ["240 giây", "285 giây", "USER_INACTIVE", "Error Script"]) expect(dlg().textContent).toContain(text);
  api.mockResolvedValueOnce(response({ ...scoped, persisted: true, revision: "r:2", rollback }));
  await click("Lưu");
  expect(body(2)).toEqual({ ...body(1), catalog_revision: 7 });
  expect(api.mock.calls[2][1].method).toBe("PUT");
  await open({ ...scoped, revision: "r:2" });
  api.mockResolvedValueOnce(response({ ...old, revision: "r:2" }));
  await click("Hoàn tác lần lưu trước");
  await tick(300);
  expect(api.mock.calls[4][0]).toBe(`${url}/preview`);
  expect(body(4)).toEqual({ restore: rollback, revision: "r:2" });
  api.mockResolvedValueOnce(response({ ...old, revision: "r:3" }));
  await click("Lưu");
  expect(body(5)).toEqual(body(4));
  expect(api.mock.calls[5][1].method).toBe("PUT");
  await open({ ...old, revision: "r:3" });
  expect(button("Hoàn tác lần lưu trước")).toBeUndefined();
});

it("keeps admin rules visible when disabled and prevents no-op migrations", async () => {
  await open(old);
  const rule = { ...route, ...legacy, source: "env:guard", max_dispatches: 1, first_s: 60 };
  api.mockResolvedValueOnce(response({ ...old, decision: "keep_admin", retained_rules: ["guard"] }));
  await click("Xem trước chuyển đổi");
  await tick(300);
  expect(button("Lưu").disabled).toBe(true);
  expect(dlg().textContent).toContain("guard");
  await click("Quay lại chỉnh sửa");
  api.mockResolvedValueOnce(response({ ...profile, mode: "disabled", effective_enabled: false, effective_streams: [rule] }));
  await click("Tắt riêng");
  await tick(300);
  expect(body(2).configured_policy).toEqual({ stream: { mode: "direct" } });
  for (const text of ["guard", "60 giây", "1 lượt", "Giữ đến khi hoàn tất"]) expect(dlg().textContent).toContain(text);
});

it("can retire legacy buffering on an already disabled client and rejects a stale receipt", async () => {
  sessionStorage.setItem("nh:continuity:undo:c1", JSON.stringify({ client_id: "c1", revision: "r:0", mode: "inherit", configured_policy: {} }));
  const disabled = { ...old, mode: "disabled", effective_enabled: false, configured_policy: {} };
  await open(disabled);
  expect(button("Hoàn tác lần lưu trước")).toBeUndefined();
  expect(button("Lưu").disabled).toBe(true);
  const direct = { ...disabled, configured_policy: { stream: { mode: "direct" } }, effective_streams: [] };
  api.mockResolvedValueOnce(response(direct));
  await click("Tắt đệm cũ cho client này");
  await tick(300);
  expect(body(1)).toEqual({ mode: "disabled", revision: "r:1", configured_policy: direct.configured_policy });
  api.mockResolvedValueOnce(response({ ...direct, revision: "r:2" }));
  await click("Lưu");
  expect(body(2)).toEqual(body(1));
  expect(trigger().textContent).toContain("Đã tắt");
});
