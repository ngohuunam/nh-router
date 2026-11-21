import { describe, expect, it } from "vitest";
import "../components/app/command-palette/nh-command-palette";
import "../components/studio/error-script-dialog/nh-error-script-dialog";

describe("NH Router UI components", () => {
  it("ignores IME composition Enter on command palette", async () => {
    const el = document.createElement("nh-command-palette") as HTMLElement & { open: boolean; updateComplete: Promise<boolean> };
    el.open = true;
    document.body.appendChild(el);
    await el.updateComplete;
    const input = el.querySelector("input");
    expect(input).not.toBeNull();
    const composingEv = new KeyboardEvent("keydown", { key: "Enter", isComposing: true, bubbles: true });
    input?.dispatchEvent(composingEv);
    expect(el.open).toBe(true);
    el.remove();
  });

  it("renders 6 error classes in error script dialog", async () => {
    const el = document.createElement("nh-error-script-dialog") as HTMLElement & { open: boolean; legId: string; updateComplete: Promise<boolean> };
    el.open = true;
    el.legId = "A-1";
    document.body.appendChild(el);
    await el.updateComplete;
    const rows = el.querySelectorAll("tbody tr");
    expect(rows.length).toBe(6);
    el.remove();
  });
});
