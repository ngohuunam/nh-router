import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/logs/path-cell";
import type { NhPathCell } from "../components/logs/path-cell";

describe("<nh-path-cell> (§V)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders compressed chains for >3 hops, gate-blocked text, and error snippet in Light DOM", async () => {
    const el = document.createElement("nh-path-cell") as NhPathCell;
    el.hops = [
      { legId: "A-1", status: "error" },
      { legId: "B-1", status: "cooldown" },
      { legId: "C-1", status: "ok" },
      { legId: "D-1", status: "ok" },
    ];
    el.finalError = true;
    el.errorSnippet = "HTTP 502 upstream timeout after 30s";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector(".nh-path-cell--final-error")).not.toBeNull();
    expect(el.textContent).toContain("A-1");
    expect(el.textContent).toContain("… (+2)");
    expect(el.textContent).toContain("D-1");
    expect(el.querySelector(".nh-path-cell__hop--error")?.textContent).toBe("A-1");
    expect(el.querySelector(".nh-path-cell__snippet")?.textContent).toContain("HTTP 502");
  });

  it("renders muted gate-blocked state when no legs ran", async () => {
    const el = document.createElement("nh-path-cell") as NhPathCell;
    el.hops = [];
    el.gateBlocked = true;
    el.gateReason = "thiếu TOOL";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector(".nh-path-cell__gate")?.textContent).toContain("bị cổng chặn");
  });

  it("emits nh-hop-click with cleaned legId and stopPropagation on hop click", async () => {
    const parentClicks = vi.fn();
    const wrap = document.createElement("div");
    wrap.addEventListener("click", parentClicks);
    const el = document.createElement("nh-path-cell") as NhPathCell;
    el.hops = [{ legId: "A-1 (gate)", status: "gate-blocked" }, { legId: "B-1", status: "ok" }];
    wrap.appendChild(el);
    document.body.appendChild(wrap);
    await el.updateComplete;

    const hops: CustomEvent[] = [];
    el.addEventListener("nh-hop-click", (e) => hops.push(e as CustomEvent));
    const btns = el.querySelectorAll<HTMLButtonElement>(".nh-path-cell__hop");
    btns[0]?.click();
    expect(hops).toHaveLength(1);
    expect(hops[0]?.detail).toMatchObject({ legId: "A-1", rawLegId: "A-1 (gate)" });
    expect(parentClicks).not.toHaveBeenCalled();
  });
});
