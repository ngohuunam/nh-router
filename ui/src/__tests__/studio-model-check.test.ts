import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-studio";
import type { NhScreenStudio } from "../screens/screen-studio";
import { setActiveDraft } from "../lib/draft-store";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

const templates = [{ id: "t1", name: "T", sort_order: 0, leg_ids: ["L1", "L2"] }];
const toast = vi.fn();

beforeEach(() => {
  toast.mockClear();
  window.addEventListener("nh-toast-push", toast);
});

function mockStudio(checkResult?: unknown, pending?: Promise<void>, jobStatus = "completed", disabledLegs: string[] = []) {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  const job = { id: "job-1", status: jobStatus, revision: 1, total: 2, completed_count: jobStatus === "completed" ? 2 : 1, passed: 1, failed: 0, skipped: 0, unsupported: 0, items: [
    { order: 1, leg_id: "L1", model_id: "model-a", status: jobStatus === "completed" ? "passed" : "running", latency_ms: 80 },
    { order: 2, leg_id: "L2", model_id: "model-b", status: jobStatus === "completed" ? "failed" : "queued", safe_message: "HTTP 400" },
  ] };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    if (url.endsWith("/api/model-checks/preview")) {
      const body = JSON.parse(String(init?.body));
      return { ok: true, json: async () => ({ preview_id: "preview-1", source: body.source, revision: body.expected_revision ?? body.expected_version, request_count: 2, items: job.items }) };
    }
    if (url === "/api/model-checks" && init?.method === "POST") return { ok: true, status: 202, json: async () => ({ ...job, status: jobStatus === "completed" ? "running" : jobStatus }) };
    if (url === "/api/model-checks/job-1/cancel") return { ok: true, json: async () => ({ ...job, status: "cancelled" }) };
    if (url === "/api/model-checks/job-1") return { ok: true, json: async () => ({ ...job, status: jobStatus, completed_count: jobStatus === "completed" ? 2 : 1 }) };
    if (url.includes("/check-model")) {
      if (pending) await pending;
      return { ok: true, json: async () => checkResult ?? { ok: true, reply: "pong", latency_ms: 123, cred_label: "Key 1", protocol: "openai" } };
    }
    return { ok: true, json: async () => url.includes("/state")
      ? { version: 2, templates: structuredClone(templates), clients: [] }
      : { providers: [{ id: "p1", name: "Provider", status: "active" }], legs: ["L1", "L2"].map((id) => ({
           id, name: id, provider_id: "p1", model_id: "model", enabled: !disabledLegs.includes(id),
          capabilities: {}, error_script: {}, credentials: [{ id: "cred-1", label: "Key A", status: "active" }],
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
  window.removeEventListener("nh-toast-push", toast);
  document.body.replaceChildren();
  setActiveDraft(null);
  localStorage.clear();
  sessionStorage.clear();
  resetWorkspaceConfigForTests();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  expect(toast).not.toHaveBeenCalled();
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

  it.each(["HTTP", "network"])("hiển thị lỗi %s inline mà không phát toast", async (kind) => {
    mockStudio();
    const el = await mount();
    await selectLeg(el, "L1");
    const fetchMock = vi.mocked(fetch);
    if (kind === "HTTP") {
      fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Không kiểm tra được model" }), { status: 503 }));
    } else {
      fetchMock.mockRejectedValueOnce(new Error("Không kiểm tra được model"));
    }
    await clickButton(el, "Kiểm tra model");
    await vi.waitFor(() => {
      const box = el.querySelector('[data-model-check="L1"] nh-note-box');
      expect(box?.getAttribute("variant")).toBe("error");
      expect(box?.textContent).toContain("Không kiểm tra được model");
    });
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

  it("preview rồi chạy kiểm tra tất cả model, hiển thị nguồn, revision và kết quả inline", async () => {
    const calls = mockStudio();
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra tất cả model…");
    await vi.waitFor(() => expect(el.querySelector('nh-button[label="Xem trước tất cả model"]')).not.toBeNull());
    expect(el.querySelector(".nh-studio-batch-check__setup")?.textContent).toContain("Sẽ kiểm tra cấu hình đang chạy");
    expect(el.querySelector(".nh-studio-batch-check__setup select" )).not.toBeNull();
    expect(el.querySelector(".nh-studio-batch-check__setup")?.textContent).not.toContain("Live đang hiển thị");
    await clickButton(el, "Xem trước tất cả model");
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-batch-check")?.textContent).toContain("Sẽ gửi tối đa 2"));
    expect(el.querySelector(".nh-studio-batch-check")?.textContent).toContain("revision 2");
    const preview = calls.find((c) => c.url.endsWith("/api/model-checks/preview"));
    expect(JSON.parse(String(preview?.init?.body))).toMatchObject({ scope: "leg_models", leg_id: "L1", source: "live", expected_version: 2 });
    await clickButton(el, "Bắt đầu kiểm tra 2 mục");
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-batch-check")?.textContent).toContain("model-b"));
    await vi.waitFor(() => expect(calls.some((c) => c.url === "/api/model-checks/job-1")).toBe(true));
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-batch-check")?.textContent).toContain("Đã xong 2/2"));
    expect(el.querySelector(".nh-studio-batch-check")?.textContent).toContain("model-b");
    expect(calls.some((c) => c.url === "/api/model-checks/job-1")).toBe(true);
    expect(toast).not.toHaveBeenCalled();
  });

  it("đóng phần thiết lập kiểm tra tất cả model từ Inspector", async () => {
    mockStudio();
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra tất cả model…");
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-batch-check__setup")).not.toBeNull());
    const setup = el.querySelector(".nh-studio-batch-check__setup")!;
    const heading = setup.querySelector(".nh-studio-batch-check__heading")!;
    expect(heading.querySelector("p")?.textContent).toContain("Chọn key");
    expect(heading.querySelector('nh-button[label="Đóng thiết lập kiểm tra"]')).toBeNull();
    expect(setup.querySelector(':scope > nh-button[label="Đóng thiết lập kiểm tra"]')).not.toBeNull();
    await clickButton(el, "Đóng thiết lập kiểm tra");
    expect(el.querySelector(".nh-studio-batch-check__setup")).toBeNull();
  });

  it("cho phép đóng panel sau preview mà không xóa preview", async () => {
    mockStudio();
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra tất cả model…");
    await vi.waitFor(() => expect(el.querySelector('nh-button[label="Xem trước tất cả model"]')).not.toBeNull());
    await clickButton(el, "Xem trước tất cả model");
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-batch-check")?.textContent).toContain("Sẽ gửi tối đa 2"));
    await clickButton(el, "Đóng phần kiểm tra model");
    expect(el.querySelector(".nh-studio-batch-check")).toBeNull();
    await clickButton(el, "Kiểm tra tất cả model…");
    expect(el.querySelector(".nh-studio-batch-check")?.textContent).toContain("Sẽ gửi tối đa 2");
  });

  it("mở lại panel đang chạy để xem tiến độ và dừng job, không tự gửi thêm lượt", async () => {
    const calls = mockStudio(undefined, undefined, "running");
    const el = await mount();
    await selectLeg(el, "L1");
    await clickButton(el, "Kiểm tra tất cả model…");
    await clickButton(el, "Xem trước tất cả model");
    await vi.waitFor(() => expect(el.querySelector('nh-button[label="Bắt đầu kiểm tra 2 mục"]')).not.toBeNull());
    await clickButton(el, "Bắt đầu kiểm tra 2 mục");
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-batch-check progress")).not.toBeNull());
    await clickButton(el, "Đóng phần kiểm tra model");
    expect(el.querySelector(".nh-studio-batch-check")).toBeNull();
    await clickButton(el, "Mở tiến độ kiểm tra…");
    await vi.waitFor(() => expect(el.querySelector(".nh-studio-batch-check progress")).not.toBeNull());
    expect(calls.filter((c) => c.url.startsWith("/api/model-checks") && c.init?.method === "POST")).toHaveLength(2);
    await clickButton(el, "Dừng kiểm tra");
    await vi.waitFor(() => expect(calls.some((c) => c.url === "/api/model-checks/job-1/cancel")).toBe(true));
  });

  it("kiểm tra toàn bộ dây từ header, không cần chọn phạm vi và có thao tác hủy job", async () => {
    const calls = mockStudio(undefined, undefined, "running");
    const el = await mount();
    const run = el.querySelector('.nh-studio-lane[data-tpl-id="t1"]')!;
    await clickButton(run, "Kiểm tra dây");
    await vi.waitFor(() => expect(run.querySelector(".nh-studio-chain-check-status")?.textContent).toContain("Đang kiểm tra"));
    const preview = calls.find((c) => c.url.endsWith("/api/model-checks/preview"));
    expect(JSON.parse(String(preview?.init?.body))).toMatchObject({ scope: "chain", template_id: "t1", source: "live", include_disabled: true, expected_version: 2 });
    await vi.waitFor(() => expect(run.querySelector('nh-button[label="Dừng"]')).not.toBeNull());
    await clickButton(run, "Dừng");
    await vi.waitFor(() => expect(calls.some((c) => c.url === "/api/model-checks/job-1/cancel")).toBe(true));
    expect(toast).not.toHaveBeenCalled();
  });

  it("nút kiểm tra dây nằm ở header và không yêu cầu menu chọn leg tắt", async () => {
    const calls = mockStudio(undefined, undefined, "running", ["L1"]);
    const el = await mount();
    const run = el.querySelector('.nh-studio-lane[data-tpl-id="t1"]')!;
    expect(run.querySelector('nh-collapsible .nh-collapsible__actions nh-button[label="Kiểm tra dây"]')).not.toBeNull();
    await clickButton(run, "Kiểm tra dây");
    await vi.waitFor(() => expect(run.querySelector(".nh-collapsible__actions .nh-studio-chain-check-status")).not.toBeNull());
    expect(run.querySelector(".nh-collapsible__body .nh-studio-chain-check-status")).toBeNull();
    const failedLeg = run.querySelector('nh-leg-card[leg-id="L1"]');
    expect(failedLeg?.getAttribute("status")).toBe("paused");
    expect(failedLeg?.getAttribute("toggle-disabled")).not.toBeNull();
    expect(run.querySelector('.nh-studio-chain-item__check[data-check-status="running"]')).toBeNull();
    expect(run.querySelector('nh-leg-card[leg-id="L1"][data-check-status="running"]')).not.toBeNull();
    expect(JSON.parse(String(calls.find((c) => c.url.endsWith("/api/model-checks/preview"))?.init?.body)).include_disabled).toBe(true);
    expect(run.querySelector('nh-popover[trigger-label="Kiểm tra dây"]')).toBeNull();
  });

  it("hiển thị indicator đang chạy ngay trên từng leg, kể cả leg tắt", async () => {
    mockStudio(undefined, undefined, "running", ["L1"]);
    const el = await mount();
    const run = el.querySelector('.nh-studio-lane[data-tpl-id="t1"]')!;
    await clickButton(run, "Kiểm tra dây");
    await vi.waitFor(() => expect(run.querySelector('nh-leg-card[leg-id="L1"][data-check-status="running"]')).not.toBeNull());
    expect(run.querySelector('.nh-studio-chain-item__check')).toBeNull();
    expect(run.querySelector('nh-leg-card[leg-id="L1"]')?.getAttribute("status")).toBe("paused");
  });

  it("phục hồi active chain job và hiển thị trạng thái gọn, đánh dấu stale", async () => {
    mockStudio();
    const el = await mount();
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      calls.push(url);
      if (url === "/api/model-checks?active=true") return { ok: true, json: async () => [{
        id: "resume-job", scope: "chain", template_id: "t1", source: "live", source_revision: 1,
        status: "running", revision: 2, total: 1, completed_count: 1, passed: 1, failed: 0, skipped: 0, unsupported: 0,
        items: [{ order: 1, leg_id: "L1", model_id: "model-a", status: "passed", protocol: "openai", http_status: 200, safe_reply: "OK" }],
      }] };
      if (url === "/api/model-checks/resume-job") return { ok: true, json: async () => ({
        id: "resume-job", status: "completed", revision: 3, total: 1, completed_count: 1, passed: 1,
        items: [{ order: 1, leg_id: "L1", model_id: "model-a", status: "passed", protocol: "openai", http_status: 200, safe_reply: "OK" }],
      }) };
      return { ok: true, json: async () => ({}) };
    }));
    await (el as unknown as { _resumeBatchChecks: () => Promise<void> })._resumeBatchChecks();
    await vi.waitFor(() => expect(calls).toContain("/api/model-checks/resume-job"));
    await vi.waitFor(() => expect(el.querySelector('.nh-studio-lane[data-tpl-id="t1"] .nh-studio-chain-check-status')?.textContent).toContain("Đã kiểm tra"));
    expect(el.querySelector('.nh-studio-lane[data-tpl-id="t1"] nh-leg-card[data-check-status="passed"]')).not.toBeNull();
  });
});
