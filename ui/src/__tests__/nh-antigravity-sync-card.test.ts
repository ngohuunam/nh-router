import { describe, expect, it } from "vitest";
import "../components/clients/antigravity-sync-card";
import type { NhAntigravitySyncCard } from "../components/clients/antigravity-sync-card";

describe("<nh-antigravity-sync-card>", () => {
  it("renders status pills, exported count, and dispatches sync/unlock/unsync events in Light DOM", async () => {
    const el = document.createElement("nh-antigravity-sync-card") as NhAntigravitySyncCard;
    el.status = {
      client_id: "cli-antigravity-byom",
      exported_count: 2,
      exported_models: [{ alias: "gpt5", displayName: "GPT 5" }, { alias: "qwen4", displayName: "Qwen 4" }],
      surfaces: {
        desktop: { synced: true },
        ide: { synced: true },
        cli: { synced: false },
      },
    };
    el.clients = [{ id: "cli-custom", name: "Custom" }];
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.textContent).toContain("2 model BYOM");
    expect(el.textContent).toContain("Desktop: Đã đồng bộ");
    expect(el.textContent).toContain("CLI: Chưa sync");

    let unlocked: boolean | undefined;
    let synced = 0;
    let unsynced = 0;
    el.addEventListener("nh-agy-toggle-unlock", (e) => {
      unlocked = (e as CustomEvent<{ unlock: boolean }>).detail.unlock;
    });
    el.addEventListener("nh-agy-sync", () => { synced += 1; });
    el.addEventListener("nh-agy-unsync", () => { unsynced += 1; });

    const cb = el.querySelector('input[type="checkbox"]') as HTMLInputElement;
    cb.checked = true;
    cb.dispatchEvent(new Event("change", { bubbles: true }));
    expect(unlocked).toBe(true);

    const buttons = Array.from(el.querySelectorAll("nh-button"));
    buttons[0].dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    buttons[1].dispatchEvent(new CustomEvent("nh-click", { bubbles: true }));
    expect(synced).toBe(1);
    expect(unsynced).toBe(1);
    el.remove();
  });
});
