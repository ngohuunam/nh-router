import { afterEach, expect, it, vi } from "vitest";
import { getActiveDraft, setActiveDraft } from "../lib/draft-store";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";
import "../screens/screen-clients";
import type { NhScreenClients } from "../screens/screen-clients";

const templates = [{ id: "base", name: "Mặc định" }, { id: "alternate", name: "Dây đêm" }];
const clients = [{ id: "cli", name: "Editor", enabled: false, assignments: { TEXT_TOOL: "base" } }];
const rule = {
  template_id: "alternate", priority: 0, enabled: true,
  model_aliases: ["day route"], time_windows: [{ start_hour: 22.5, end_hour: 6, tz_offset: 7, mode: "allow" }],
};

async function setup(rules: unknown[] = [], slots: Record<string, unknown[]> = {}, assignments: Record<string, string> = { TEXT_TOOL: "base" }) {
  const client_route_policies = { cli: { TEXT_TOOL: rules, ...slots } };
  const ops: Array<{ tool: string; args: { client_id: string; request_type: string; policies: unknown[] } }> = [];
  const requests: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    requests.push(url);
    let payload: unknown = {};
    if (url === "/api/clients") payload = { clients: clients.map(client => ({ ...client, assignments })) };
    else if (url.endsWith("/routing/state")) payload = { version: 2, templates, client_route_policies };
    else if (url.endsWith("/drafts")) payload = {
      draft_id: "d-route", base_version: 2, draft_revision: 1,
      state: { templates, client_assignments: { cli: assignments }, leg_overrides: {}, client_route_policies },
    };
    else if (url.endsWith("/ops")) {
      const op = JSON.parse(String(init?.body));
      ops.push(op);
      payload = { ...op.args, draft_revision: 2 };
    } else if (url.endsWith("/diff")) payload = { draft_revision: 2, changes_count: 1, summary_lines: ["Điều phối"] };
    return { ok: true, json: async () => payload };
  }));
  const screen = document.createElement("nh-screen-clients") as NhScreenClients;
  document.body.appendChild(screen);
  await screen.whenReady;
  await screen.updateComplete;
  await click(screen, "[data-route-policy=cli]");
  const dialog = await vi.waitFor(() => {
    const result = screen.querySelector("#cli-route-policy-dlg dialog[open]");
    expect(result).not.toBeNull();
    return result!;
  });
  return { screen, dialog, ops, requests };
}

async function click(root: ParentNode, selector: string) {
  const button = root.querySelector(selector) as HTMLElement & { updateComplete: Promise<boolean> };
  expect(button).not.toBeNull();
  await button.updateComplete;
  button.querySelector("button")!.click();
}

afterEach(() => {
  document.body.replaceChildren();
  setActiveDraft(null);
  sessionStorage.clear();
  localStorage.clear();
  resetWorkspaceConfigForTests();
  vi.unstubAllGlobals();
});

it("stages alias and overnight schedule for one slot without committing", async () => {
  const { screen, dialog, ops } = await setup();
  expect(dialog.textContent).toContain("Mặc định");
  await click(dialog, 'nh-button[label="Thêm quy tắc"]');
  const template = dialog.querySelector('nh-select[label="Dây đích"]')!;
  template.dispatchEvent(new CustomEvent("nh-change", { detail: { value: "alternate" } }));
  dialog.querySelector('[name="route-aliases"]')!.dispatchEvent(new CustomEvent("nh-input", { detail: { value: "day route" } }));
  await click(dialog, 'nh-button[label="Thêm khung giờ"]');
  for (const [key, value] of [["start", "22:30"], ["end", "06:00"]]) {
    dialog.querySelector(`[data-route-hour=${key}]`)!.dispatchEvent(new CustomEvent("nh-input", { detail: { value } }));
  }
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(ops).toEqual([
    { tool: "set_route_policy", args: { client_id: "cli", request_type: "TEXT_TOOL", policies: [rule] } },
  ]));
  await vi.waitFor(() => expect(screen.querySelector("#cli-route-policy-dlg dialog[open]")).toBeNull());
  expect(getActiveDraft()?.state.client_route_policies?.["cli"]?.["TEXT_TOOL"]).toEqual([rule]);
  expect(screen.querySelector("[data-route-policy=cli]")?.textContent).toContain("1 quy tắc");
});

it("clears all rules in the selected slot without resurfacing live rules in the draft", async () => {
  const { screen, dialog, ops } = await setup([rule]);
  await click(dialog, 'nh-button[label="Xóa quy tắc 1"]');
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(ops[0]?.args.policies).toEqual([]));
  await vi.waitFor(() => expect(screen.querySelector("#cli-route-policy-dlg dialog[open]")).toBeNull());
  await click(screen, "[data-route-policy=cli]");
  await vi.waitFor(() => expect(screen.querySelector("#cli-route-policy-dlg dialog[open]")?.textContent).toContain("Chưa có quy tắc"));
});

async function change(dialog: Element, selector: string, value: string, event = "nh-input") {
  const element = dialog.querySelector(selector)!;
  expect(element).not.toBeNull();
  element.dispatchEvent(new CustomEvent(event, { detail: { value } }));
  await (element as Element & { updateComplete: Promise<boolean> }).updateComplete;
  await Promise.resolve();
}

it("preserves unsaved edits across request type switches and SSE, stages only changed slots", async () => {
  const { screen, dialog, ops, requests } = await setup([rule], { VISION: [rule] }, { TEXT_TOOL: "base", VISION: "base" });
  await change(dialog, '[name="route-aliases"]', "new text alias");
  await change(dialog, 'nh-select[label="Loại request"]', "VISION", "nh-change");
  await change(dialog, '[name="route-aliases"]', "vision alias");
  await change(dialog, 'nh-select[label="Loại request"]', "TEXT_TOOL", "nh-change");
  expect((dialog.querySelector('[name="route-aliases"]') as Element & { value: string }).value).toBe("new text alias");
  window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev: "routing_committed" } }));
  await screen.updateComplete;
  expect((dialog.querySelector('[name="route-aliases"]') as Element & { value: string }).value).toBe("new text alias");
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(ops).toHaveLength(2));
  expect(ops.map(op => op.args.request_type)).toEqual(["TEXT_TOOL", "VISION"]);
  expect(ops[1].args.policies).toEqual([{ ...rule, model_aliases: ["vision alias"] }]);
  expect(requests.some(url => url.endsWith("/commit"))).toBe(false);
});

it("validates missing conditions, duplicate aliases, invalid times and priorities before staging", async () => {
  const { dialog, ops } = await setup();
  await click(dialog, 'nh-button[label="Thêm quy tắc"]');
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(dialog.querySelector('[role="alert"]')?.textContent).toContain("ít nhất một alias hoặc khung giờ"));
  expect(document.activeElement).toBe(dialog.querySelector('[role="alert"]'));
  await change(dialog, '[name="route-aliases"]', "same, SAME");
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(dialog.querySelector('[role="alert"]')?.textContent).toContain("alias bị trùng"));
  await change(dialog, '[name="route-aliases"]', "valid");
  await change(dialog, '[name="route-priority"]', "-1");
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(dialog.querySelector('[role="alert"]')?.textContent).toContain("số nguyên từ 0"));
  await change(dialog, '[name="route-priority"]', "2");
  await click(dialog, 'nh-button[label="Thêm khung giờ"]');
  await change(dialog, '[data-route-hour="end"]', "09:00");
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(dialog.querySelector('[role="alert"]')?.textContent).toContain("phải khác giờ bắt đầu"));
  expect(ops).toEqual([]);
});

it("allows clearing an unassigned optional slot while the client is disabled", async () => {
  const { dialog, ops } = await setup([], { VISION: [rule] });
  await change(dialog, 'nh-select[label="Loại request"]', "VISION", "nh-change");
  expect(dialog.querySelector('nh-button[label="Thêm quy tắc"] button')?.hasAttribute("disabled")).toBe(true);
  await click(dialog, 'nh-button[label="Xóa quy tắc 1"]');
  await click(dialog, 'nh-button[label="Lưu vào bản nháp"]');
  await vi.waitFor(() => expect(ops).toEqual([
    { tool: "set_route_policy", args: { client_id: "cli", request_type: "VISION", policies: [] } },
  ]));
});

it("cancels without staging and reopens from saved policies", async () => {
  const { screen, dialog, ops } = await setup([rule]);
  await change(dialog, '[name="route-aliases"]', "discard this alias");
  await click(dialog, 'nh-button[label="Hủy"]');
  await click(screen, "[data-route-policy=cli]");
  await vi.waitFor(() => expect((dialog.querySelector('[name="route-aliases"]') as Element & { value: string }).value).toBe("day route"));
  expect(ops).toEqual([]);
});
