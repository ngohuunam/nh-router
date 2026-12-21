import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-studio";
import type { NhScreenStudio } from "../screens/screen-studio";
import { setActiveDraft } from "../lib/draft-store";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

const templates = [{ id: "t1", name: "T", sort_order: 0, leg_ids: ["L1", "L2"] }];

function mockStudio(checkResult?: unknown, pending?: Promise<void>) {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    if (url.includes("/check-model")) {
      if (pending) await pending;
      return { ok: true, json: async () => checkResult ?? { ok: true, reply: "pong", latency_ms: 123, cred_label: "Key 1", protocol: "openai" } };
    }
    return { ok: true, json: async () => url.includes("/state")
      ? { version: 2, templates: structuredClone(templates), clients: [] }
      : { providers: [{ id: "p1", name: "Provider", status: "active" }], legs: ["L1", "L2"].map((id) => ({
          id, name: id, provider_id: "p1", model_id: "model", enabled: true,
          capabilities: {}, error_script: {}, credentials: [{ status: "active" }],
        })) } };
  }));
  return calls;
}

async function mount() {
  const el = document.createElement("nh-screen-studio") as NhScreenStudio;
  document.body.appendChild(el);
  await el.whenReady;
  await el.updateComplete;
  return el;
}

async function selectLeg(el: NhScreenStudio, id: string) {
  el.querySelector(`nh-leg-card[leg-id="${id}"]`)!.dispatchEvent(new CustomEvent("nh-leg-select"));
  await el.updateComplete;
}

async function clickButton(el: Element, label: string) {
  const button = el.querySelector(`nh-button[label="${label}"]`)! as HTMLElement & { updateComplete: Promise<boolean> };
  await button.updateComplete;
  button.querySelector("button")!.click();
}

afterEach(() => {
  document.body.replaceChildren();
  setActiveDraft(null);
  localStorage.clear();
  sessionStorage.clear();
  resetWorkspaceConfigForTests();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Studio Inspector — kiểm tra model hoạt động thật", () => {
  it("gửi POST tới leg đang chọn và hiển thị phản hồi kèm thời gian", async () => {
    const calls = mockStudio();
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra model");
    await vi.waitFor(() => {
      expect(el.querySelector('[data-model-check="L1"] nh-note-box')?.textContent).toContain("Model hoạt động");
    });
    const post = calls.find((c) => c.url.includes("/check-model"));
    expect(post?.url).toBe("/api/legs/L1/check-model");
    expect(post?.init?.method).toBe("POST");
    const box = el.querySelector('[data-model-check="L1"] nh-note-box')!;
    expect(box.textContent).toContain("pong");
    expect(box.textContent).toContain("123 ms");
    expect(box.textContent).toContain("Key 1");
  });

  it("hiển thị lỗi từ backend khi model không hoạt động", async () => {
    mockStudio({ ok: false, error: "HTTP 401: invalid api key", latency_ms: 42, cred_label: "Key 1", protocol: "openai" });
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra model");
    await vi.waitFor(() => {
      expect(el.querySelector('[data-model-check="L1"] nh-note-box')?.textContent).toContain("Model không hoạt động");
    });
    const box = el.querySelector('[data-model-check="L1"] nh-note-box')!;
    expect(box.getAttribute("variant")).toBe("error");
    expect(box.textContent).toContain("HTTP 401: invalid api key");
    expect(box.textContent).toContain("42 ms");
  });

  it("khoá nút khi đang kiểm tra và không gửi trùng", async () => {
    let release!: () => void;
    const pending = new Promise<void>((resolve) => { release = resolve; });
    const calls = mockStudio(undefined, pending);
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra model");
    await vi.waitFor(() => {
      expect(el.querySelector('[data-model-check="L1"] nh-note-box')?.textContent).toContain("Đang kiểm tra model");
    });
    const busyButton = el.querySelector('nh-button[label="Đang kiểm tra…"]') as HTMLElement & { disabled: boolean };
    expect(busyButton.disabled).toBe(true);
    (el as unknown as { _checkModel: (leg: unknown) => Promise<void> })._checkModel({ id: "L1" });
    release();
    await vi.waitFor(() => {
      expect(el.querySelector('[data-model-check="L1"] nh-note-box')?.textContent).toContain("Model hoạt động");
    });
    expect(calls.filter((c) => c.url.includes("/check-model"))).toHaveLength(1);
  });

  it("xoá kết quả cũ khi chuyển sang leg khác", async () => {
    mockStudio();
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra model");
    await vi.waitFor(() => {
      expect(el.querySelector('[data-model-check="L1"] nh-note-box')?.textContent).toContain("Model hoạt động");
    });
    await selectLeg(el, "L2");
    expect(el.querySelector('[data-model-check="L1"]')).toBeNull();
    expect(el.querySelector('[data-model-check="L2"] nh-note-box')).toBeNull();
    await selectLeg(el, "L1");
    expect(el.querySelector('[data-model-check="L1"] nh-note-box')).toBeNull();
  });
});
