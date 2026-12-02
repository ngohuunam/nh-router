import { afterEach, describe, expect, it, vi } from "vitest";
import "../screens/screen-providers";
import "../screens/screen-clients";
import type { NhScreenProviders } from "../screens/screen-providers";
import type { NhScreenClients } from "../screens/screen-clients";
import type { LegFormState } from "../screens/screen-providers-dialogs";
import { resetWorkspaceConfigForTests } from "../lib/ui-state";

const sourceConfig = {
  enabled: true,
  alias: "source-model",
  display_name: "Source BYOM",
  roles: ["executor"],
  thinking_efforts: ["low", "high"],
  default_thinking: "high",
};

function mockAntigravityFetch() {
  return vi.fn(async (url: string, init?: RequestInit) => {
    let body: unknown = { ok: true };
    if (!init?.method || init.method === "GET") {
      if (url === "/api/routing/catalog") body = {
        providers: [{
          id: "p1", name: "Provider", prefix: "P", base_url: "https://example.test",
          protocol: "openai", auth_mode: "api_key", billing_mode: "topup", status: "active",
        }],
        legs: [{
          id: "P-1", provider_id: "p1", name: "Source", model_id: "source/model", enabled: true,
          max_context: 200000, max_output: 8192,
          antigravity_config: { ...sourceConfig },
          credentials: [{ id: "key1", cred_type: "api_key", label: "Key", masked_value: "sk-••test", status: "active" }],
        }],
      };
      if (url === "/api/clients") body = { clients: [] };
      if (url === "/api/routing/state") body = { version: 1, templates: [] };
      if (url === "/api/antigravity/status") body = {
        client_id: "", model_prefix: "", unlock_orchestrator: false,
        exported_count: 0, exported_models: [], surfaces: {},
      };
    }
    return { ok: true, json: async () => body };
  });
}

type FetchMock = ReturnType<typeof mockAntigravityFetch>;

function requestBody(fetchMock: FetchMock, url: string, method: string) {
  const call = fetchMock.mock.calls.find(([u, init]) => u === url && init?.method === method);
  expect(call).toBeDefined();
  return JSON.parse(String(call![1]!.body));
}

function clickAction(root: ParentNode, label: string) {
  const button = root.querySelector(`nh-button[label="${label}"]`);
  expect(button).not.toBeNull();
  button!.dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
}

async function openLeg(action: "Nhân bản" | "Sửa Leg") {
  const el = document.createElement("nh-screen-providers") as NhScreenProviders;
  document.body.appendChild(el);
  await vi.waitFor(() => expect(el.querySelector('nh-button[label="Nhân bản"]')).not.toBeNull());
  clickAction(el, action);
  await el.updateComplete;
  const dialog = el.querySelector("#leg-dlg")!;
  return { el, dialog };
}

describe("Antigravity audit regressions", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    localStorage.clear();
    sessionStorage.clear();
    resetWorkspaceConfigForTests();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it.each([true, false])("AGY-AUD-11 clone disables BYOM and clears alias while preserving key-copy choice (%s)", async (copyKeys) => {
    const fetchMock = mockAntigravityFetch();
    vi.stubGlobal("fetch", fetchMock);
    const { el, dialog } = await openLeg("Nhân bản");
    const byom = dialog.querySelector('nh-form-field[label="Xuất model này sang Antigravity BYOM picker"]') as HTMLElement & { checked: boolean };
    const alias = dialog.querySelector('nh-form-field[label="Alias trên Antigravity"]') as HTMLElement & { value: string };
    expect(byom.checked).toBe(false);
    expect(alias.value).toBe("");
    const copy = Array.from(dialog.querySelectorAll("nh-form-field")).find((field) =>
      field.getAttribute("label")?.startsWith("Sao chép 1 key từ leg gốc"),
    ) as HTMLElement & { checked: boolean };
    expect(copy.checked).toBe(true);
    if (!copyKeys) {
      copy.dispatchEvent(new CustomEvent("nh-change", { detail: { checked: false }, bubbles: true }));
      await el.updateComplete;
    }
    clickAction(dialog, "Tạo Leg");
    await vi.waitFor(() => {
      const body = requestBody(fetchMock, "/api/legs", "POST");
      expect(body.antigravity_config).toEqual({ ...sourceConfig, enabled: false, alias: undefined });
      expect(body.model_id).toBe("source/model");
      expect(body.copy_keys_from_leg_id).toBe(copyKeys ? "P-1" : undefined);
      expect(body.copy_from_cred_ids).toBeUndefined();
    });
  });

  it("AGY-AUD-11 stale raw config cannot restore cloned BYOM enabled or alias", async () => {
    const fetchMock = mockAntigravityFetch();
    vi.stubGlobal("fetch", fetchMock);
    const { el, dialog } = await openLeg("Nhân bản");
    const state = el as unknown as { legForm: LegFormState };
    state.legForm = {
      ...state.legForm,
      antigravity_enabled: false,
      antigravity_alias: "",
      raw_antigravity_config: { ...sourceConfig },
    };
    await el.updateComplete;
    clickAction(dialog, "Tạo Leg");
    await vi.waitFor(() => {
      const body = requestBody(fetchMock, "/api/legs", "POST");
      expect(body.antigravity_config.enabled).toBe(false);
      expect(body.antigravity_config).not.toHaveProperty("alias");
      expect(body.antigravity_config.thinking_efforts).toEqual(["low", "high"]);
    });
  });

  it("AGY-AUD-11 editing preserves BYOM config and does not copy keys", async () => {
    const fetchMock = mockAntigravityFetch();
    vi.stubGlobal("fetch", fetchMock);
    const { dialog } = await openLeg("Sửa Leg");
    const byom = dialog.querySelector('nh-form-field[label="Xuất model này sang Antigravity BYOM picker"]') as HTMLElement & { checked: boolean };
    const alias = dialog.querySelector('nh-form-field[label="Alias trên Antigravity"]') as HTMLElement & { value: string };
    expect(byom.checked).toBe(true);
    expect(alias.value).toBe("source-model");
    clickAction(dialog, "Lưu Leg");
    await vi.waitFor(() => {
      const body = requestBody(fetchMock, "/api/legs/P-1", "PATCH");
      expect(body.antigravity_config).toEqual(sourceConfig);
      expect(body).not.toHaveProperty("copy_keys_from_leg_id");
      expect(body).not.toHaveProperty("copy_from_cred_ids");
    });
  });

  it("AGY-AUD-09 fresh Clients sync sends the reserved default client payload", async () => {
    const fetchMock = mockAntigravityFetch();
    vi.stubGlobal("fetch", fetchMock);
    const el = document.createElement("nh-screen-clients") as NhScreenClients;
    document.body.appendChild(el);
    await vi.waitFor(() => expect(el.querySelector("nh-antigravity-sync-card")).not.toBeNull());
    const card = el.querySelector("nh-antigravity-sync-card") as HTMLElement & { updateComplete: Promise<boolean> };
    await card.updateComplete;
    expect(card.querySelector("select")?.value).toBe("cli-antigravity-byom");
    card.dispatchEvent(new CustomEvent("nh-agy-sync", { bubbles: true }));
    await vi.waitFor(() => {
      expect(requestBody(fetchMock, "/api/antigravity/sync", "POST")).toEqual({
        client_id: "cli-antigravity-byom",
        model_prefix: "",
        unlock_orchestrator: false,
      });
    });
  });
});
