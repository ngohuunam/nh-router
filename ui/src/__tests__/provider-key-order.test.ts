import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-providers";
import type { NhScreenProviders } from "../screens/screen-providers";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

type MockCred = {
  id: string;
  cred_type: string;
  label: string;
  masked_value: string;
  status: string;
  sort_order: number;
  last_error?: string;
};

const provider = {
  id: "p1", name: "XING", prefix: "X", base_url: "https://example.test", protocol: "openai",
  auth_mode: "api_key", billing_mode: "subscription", status: "active",
};

function json(data: unknown) {
  return { ok: true, status: 200, json: async () => data };
}

function mountFetch(initial: MockCred[]) {
  const creds = initial.map((cred) => ({ ...cred }));
  const requests: Array<{ url: string; method: string; body: Record<string, unknown> }> = [];
  let failNext: "reorder" | "toggle" | "" = "";
  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method || "GET";
    const body = init.body ? JSON.parse(String(init.body)) as Record<string, unknown> : {};
    requests.push({ url, method, body });
    if (url === "/api/routing/catalog") {
      return json({
        providers: [provider],
        legs: [{
          id: "L-1", provider_id: "p1", name: "codex", model_id: "gpt-5", enabled: true,
          max_context: 128000, allow_context_up_to: 128000,
          capabilities: { TEXT: { supported: true, mode: "allow" }, TOOL: { supported: true, mode: "allow" } },
          error_script_preset: "standard", error_script: {}, credentials: creds.map((cred) => ({ ...cred })),
        }],
      });
    }
    if (url.endsWith("/keys/reorder") && method === "POST") {
      if (failNext === "reorder") {
        failNext = "";
        return { ok: false, status: 500, text: async () => JSON.stringify({ detail: "not today" }) };
      }
      const ids = body.cred_ids as string[];
      creds.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id)).forEach((cred, index) => { cred.sort_order = index; });
      return json({ ok: true, leg_id: "L-1", credentials: creds.map((cred) => ({ ...cred })) });
    }
    if (url.startsWith("/api/keys/") && method === "PATCH") {
      if (failNext === "toggle") {
        failNext = "";
        return { ok: false, status: 503, text: async () => JSON.stringify({ detail: "provider busy" }) };
      }
      const id = decodeURIComponent(url.split("/")[3]!);
      const cred = creds.find((item) => item.id === id);
      if (!cred) return { ok: false, status: 404, text: async () => "missing key" };
      cred.status = String(body.status);
      if (cred.status === "active") cred.last_error = "";
      return json({ ok: true, credential: cred });
    }
    return json({ ok: true });
  });
  return { creds, requests, fetchMock, fail: (kind: "reorder" | "toggle") => { failNext = kind; } };
}

async function mount(initial: MockCred[]) {
  const mock = mountFetch(initial);
  vi.stubGlobal("fetch", mock.fetchMock);
  const el = document.createElement("nh-screen-providers") as NhScreenProviders;
  document.body.appendChild(el);
  await vi.waitFor(() => expect(el.querySelectorAll(".nh-key-item").length).toBe(initial.length));
  return { el, ...mock };
}

function cred(id: string, label: string, status = "active", sort_order = 0): MockCred {
  return { id, cred_type: "api_key", label, masked_value: `sk-••${id}`, status, sort_order };
}

function order(el: HTMLElement): string[] {
  return Array.from(el.querySelectorAll<HTMLElement>(".nh-key-item")).map((item) => item.dataset.credId || "");
}

function button(el: HTMLElement, label: string): HTMLButtonElement {
  const found = el.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`);
  if (!found) throw new Error(`Không tìm thấy nút: ${label}`);
  return found;
}

afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = "";
  localStorage.clear();
  sessionStorage.clear();
  resetWorkspaceConfigForTests();
});

describe("Providers — thứ tự gọi key và bật/tắt", () => {
  it("hiển thị grip, nút lên/xuống theo biên và switch đúng trạng thái", async () => {
    const { el } = await mount([
      cred("k1", "Key Một", "active", 0), cred("k2", "Key Hai", "disabled", 1), cred("k3", "Key Ba", "active", 2),
    ]);
    expect(order(el)).toEqual(["k1", "k2", "k3"]);
    expect(button(el, "Kéo sắp xếp key Key Một").classList.contains("nh-key-item__handle")).toBe(true);
    expect(button(el, "Đưa key Key Một lên").disabled).toBe(true);
    expect(button(el, "Đưa key Key Một xuống").disabled).toBe(false);
    expect(button(el, "Đưa key Key Ba xuống").disabled).toBe(true);
    const switches = Array.from(el.querySelectorAll<HTMLInputElement>('.nh-key-list input[type="checkbox"][role="switch"]'));
    expect(switches.map((input) => input.getAttribute("aria-label"))).toEqual([
      "Bật/tắt key Key Một", "Bật/tắt key Key Hai", "Bật/tắt key Key Ba",
    ]);
    expect(switches.map((input) => input.checked)).toEqual([true, false, true]);
    expect(el.querySelector(".nh-key-list")?.getAttribute("role")).toBe("list");
  });

  it("đưa key xuống rồi lên bằng nút và lưu đúng hoán vị lên API", async () => {
    const { el, requests } = await mount([
      cred("k1", "Key Một", "active", 0), cred("k2", "Key Hai", "active", 1), cred("k3", "Key Ba", "active", 2),
    ]);
    button(el, "Đưa key Key Một xuống").click();
    await vi.waitFor(() => expect(order(el)).toEqual(["k2", "k1", "k3"]));
    await vi.waitFor(() => expect(requests.filter((r) => r.url.endsWith("/keys/reorder"))).toHaveLength(1));
    expect(requests.find((r) => r.url.endsWith("/keys/reorder"))?.body).toEqual({ cred_ids: ["k2", "k1", "k3"] });
    await vi.waitFor(() => expect(button(el, "Đưa key Key Một lên").disabled).toBe(false));
    button(el, "Đưa key Key Một lên").click();
    await vi.waitFor(() => expect(order(el)).toEqual(["k1", "k2", "k3"]));
    const reorders = requests.filter((r) => r.url.endsWith("/keys/reorder"));
    await vi.waitFor(() => expect(reorders).toHaveLength(2));
    expect(reorders[1]?.body).toEqual({ cred_ids: ["k1", "k2", "k3"] });
  });

  it("kéo handle thả lên đầu danh sách sẽ gọi reorder", async () => {
    const { el, requests } = await mount([
      cred("k1", "Key Một", "active", 0), cred("k2", "Key Hai", "active", 1), cred("k3", "Key Ba", "active", 2),
    ]);
    const list = el.querySelector<HTMLElement>(".nh-key-list")!;
    const items = Array.from(el.querySelectorAll<HTMLElement>(".nh-key-item"));
    const rect = (top: number, height: number) => ({ left: 0, top, right: 300, bottom: top + height, width: 300, height, x: 0, y: top, toJSON: () => ({}) }) as DOMRect;
    items.forEach((item, index) => vi.spyOn(item, "getBoundingClientRect").mockReturnValue(rect(index * 60, 54)));
    vi.spyOn(list, "getBoundingClientRect").mockReturnValue(rect(0, 180));
    vi.spyOn(window, "scrollBy").mockImplementation(() => {});
    const handle = button(el, "Kéo sắp xếp key Key Ba");
    Object.defineProperty(handle, "setPointerCapture", { configurable: true, value: vi.fn() });
    Object.defineProperty(handle, "hasPointerCapture", { configurable: true, value: vi.fn(() => false) });
    Object.defineProperty(handle, "releasePointerCapture", { configurable: true, value: vi.fn() });
    const pointer = (type: string, y: number) => {
      const event = new Event(type, { bubbles: true, cancelable: true }) as PointerEvent;
      for (const [key, value] of Object.entries({ pointerId: 1, button: 0, isPrimary: true, clientX: 10, clientY: y })) {
        Object.defineProperty(event, key, { value });
      }
      return event;
    };
    handle.dispatchEvent(pointer("pointerdown", 130));
    window.dispatchEvent(pointer("pointermove", 10));
    expect(el.querySelectorAll("[data-drop-before], [data-drop-after]")).toHaveLength(1);
    window.dispatchEvent(pointer("pointerup", 10));
    await vi.waitFor(() => expect(order(el)).toEqual(["k3", "k1", "k2"]));
    await vi.waitFor(() => expect(requests.find((r) => r.url.endsWith("/keys/reorder"))?.body).toEqual({ cred_ids: ["k3", "k1", "k2"] }));
    expect(el.querySelectorAll(".nh-studio-dragging, [data-drop-before], [data-drop-after]")).toHaveLength(0);
  });

  it("toggle gửi PATCH disabled rồi active và cập nhật trạng thái key", async () => {
    const { el, requests } = await mount([cred("k1", "Key Một", "active", 0), cred("k2", "Key Hai", "active", 1)]);
    const input = () => el.querySelector<HTMLInputElement>('.nh-key-list input[aria-label="Bật/tắt key Key Một"]')!;
    input().click();
    await vi.waitFor(() => expect(requests.some((r) => r.method === "PATCH" && r.url === "/api/keys/k1" && r.body.status === "disabled")).toBe(true));
    await vi.waitFor(() => expect(el.querySelector('.nh-key-item[data-cred-id="k1"]')?.textContent).toContain("Đã tắt"));
    await vi.waitFor(() => expect(input().checked).toBe(false));
    await vi.waitFor(() => expect(input().disabled).toBe(false));
    input().click();
    await vi.waitFor(() => expect(requests.some((r) => r.method === "PATCH" && r.url === "/api/keys/k1" && r.body.status === "active")).toBe(true));
    await vi.waitFor(() => expect(el.querySelector('.nh-key-item[data-cred-id="k1"]')?.textContent).toContain("Active"));
    await vi.waitFor(() => expect(input().checked).toBe(true));
  });

  it("khôi phục thứ tự và trạng thái toggle khi API lỗi", async () => {
    const { el, fail } = await mount([cred("k1", "Key Một", "active", 0), cred("k2", "Key Hai", "active", 1)]);
    fail("reorder");
    button(el, "Đưa key Key Một xuống").click();
    await vi.waitFor(() => expect(order(el)).toEqual(["k1", "k2"]));
    await vi.waitFor(() => expect(button(el, "Đưa key Key Một xuống").disabled).toBe(false));
    const input = () => el.querySelector<HTMLInputElement>('.nh-key-list input[aria-label="Bật/tắt key Key Một"]')!;
    await vi.waitFor(() => expect(input().disabled).toBe(false));
    fail("toggle");
    input().click();
    await vi.waitFor(() => expect(input().checked).toBe(true));
    await vi.waitFor(() => expect(input().disabled).toBe(false));
    expect(el.querySelector('.nh-key-item[data-cred-id="k1"]')?.textContent).toContain("Active");
  });
});
