import { afterEach, describe, expect, it, vi } from "vitest";
import type { NhButton } from "../components/common/button";
import "../components/logs/turn-row";
import type { NhTurnChildRequest, NhTurnRow } from "../components/logs/turn-row";

function makeChild(i: number): NhTurnChildRequest {
  return {
    id: `req-${i}`,
    timeText: "10:00:01",
    requestType: "TEXT_TOOL",
    modelId: "claude-sonnet",
    pathHops: [{ legId: "A-1", status: "ok" }],
    latencyMs: 320,
    totalTokens: 1500,
    cachePct: 25,
    status: "ok",
  };
}

describe("<nh-turn-row> (§W)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("expands child requests in inline batches of 10 with no internal scroll container", async () => {
    const el = document.createElement("nh-turn-row") as NhTurnRow;
    el.sessionId = "sess-1";
    el.turnId = "turn-1";
    el.turnLabel = "#1 · Code review";
    el.requestCount = 13;
    el.totalChildCount = 13;
    el.requests = Array.from({ length: 13 }, (_, i) => makeChild(i + 1));
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const toggle = el.querySelector<HTMLButtonElement>(".nh-turn-row__toggle")!;
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(el.querySelectorAll(".nh-turn-row__child-btn").length).toBe(0);

    toggle.click();
    await el.updateComplete;
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(el.querySelectorAll(".nh-turn-row__child-btn").length).toBe(10);

    const moreBtnHost = el.querySelector<NhButton>(".nh-turn-row__more nh-button")!;
    await moreBtnHost.updateComplete;
    expect(moreBtnHost.label).toBe("Hiện thêm 10 (còn 3)");

    const onLoadMore = vi.fn();
    el.addEventListener("nh-turn-load-more", (e) => onLoadMore((e as CustomEvent).detail));
    moreBtnHost.querySelector("button")!.click();
    await el.updateComplete;

    expect(onLoadMore).toHaveBeenCalledWith(expect.objectContaining({ sessionId: "sess-1", turnId: "turn-1", offset: 10 }));
    expect(el.querySelectorAll(".nh-turn-row__child-btn").length).toBe(13);
    expect(el.querySelector(".nh-turn-row__more")).toBeNull();
  });

  it("renders feature tags, protocol badge, error stage, wire warning, and In|Out|Cache|% breakdown", async () => {
    const el = document.createElement("nh-turn-row") as NhTurnRow;
    el.sessionId = "sess-2";
    el.turnId = "turn-2";
    el.turnLabel = "turn-2 (10:00:00)";
    el.clientName = "zcode";
    el.requestTypes = ["TEXT_TOOL", "VISION"];
    el.srcProto = "openai";
    el.protocol = "gemini_v1beta";
    el.requestCount = 1;
    el.inputTokens = 1200;
    el.outputTokens = 300;
    el.cachedTokens = 600;
    el.cachePct = 50;
    el.costVnd = 450;
    el.latencyMs = 950;
    el.status = "error";
    el.errorStageLabel = "Upstream Timeout";
    el.errorStageVariant = "error";
    el.driftCount = 2;
    el.expanded = true;
    el.requests = [{
      ...makeChild(1),
      inputTokens: 1200,
      outputTokens: 300,
      cachedTokens: 600,
      cachePct: 50,
      costVnd: 450,
      srcProto: "openai",
      protocol: "gemini_v1beta",
      status: "error",
      errorStageLabel: "Upstream Timeout",
      errorStageVariant: "error",
      driftCount: 2,
    }];
    document.body.appendChild(el);
    await el.updateComplete;

    const summaryText = el.querySelector(".nh-turn-row__summary")?.textContent || "";
    expect(summaryText).toContain("TEXT + TOOL");
    expect(summaryText).toContain("VISION");
    expect(summaryText).toContain("OAI→GEM");
    expect(summaryText).toContain("Upstream Timeout");
    expect(summaryText).toContain("⚠ Wire (2)");
    expect(summaryText).toContain("In 1,2k");
    expect(summaryText).toContain("Out 300");
    expect(summaryText).toContain("Cache 600");
    expect(summaryText).toContain("50%");
    expect(summaryText).toContain("450đ");

    const childText = el.querySelector(".nh-turn-row__child-btn")?.textContent || "";
    expect(childText).toContain("TEXT + TOOL");
    expect(childText).toContain("In 1,2k");
    expect(childText).toContain("⚠ Wire (2)");
  });
});
