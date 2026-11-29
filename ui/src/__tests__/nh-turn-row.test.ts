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
    expect(summaryText).toContain("⚡50%");
    expect(summaryText).toContain("450đ");
    expect(el.querySelector(".nh-turn-row__summary .nh-tok-cell")?.getAttribute("title")).toContain("Cache: 600");
    expect(el.querySelector(".nh-turn-row__summary .nh-tok-in")).not.toBeNull();
    expect(el.querySelector(".nh-turn-row__summary .nh-tok-out")).not.toBeNull();
    expect(el.querySelector(".nh-turn-row__summary .nh-tok-cache")).not.toBeNull();

    const childText = el.querySelector(".nh-turn-row__child-btn")?.textContent || "";
    expect(childText).toContain("TEXT + TOOL");
    expect(childText).toContain("In 1,2k");
    expect(childText).toContain("⚠ Wire (2)");
    expect(el.querySelector(".nh-turn-row__child-btn .nh-tok-in")).not.toBeNull();
    expect(el.querySelector(".nh-turn-row__child-btn .nh-tok-out")).not.toBeNull();
    expect(el.querySelector(".nh-turn-row__child-btn .nh-tok-cache")).not.toBeNull();
  });

  it("copies exact turnId without toggling expand and hides copy button when turnId is empty", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    const el = document.createElement("nh-turn-row") as NhTurnRow;
    el.sessionId = "sess-copy";
    el.turnId = "turn_14_1bfe74e0";
    el.turnLabel = "turn_14_1bfe74e0 (25/11/2026 22:10:01)";
    el.requestCount = 2;
    document.body.appendChild(el);
    await el.updateComplete;

    const copyBtn = el.querySelector<HTMLButtonElement>(".nh-turn-row__copy-btn");
    expect(copyBtn).not.toBeNull();
    const onCopy = vi.fn();
    const onToggle = vi.fn();
    el.addEventListener("nh-turn-id-copy", (e) => onCopy((e as CustomEvent).detail));
    el.addEventListener("nh-turn-toggle", onToggle);

    copyBtn!.click();
    await vi.waitFor(() => {
      expect(writeText).toHaveBeenCalledWith("turn_14_1bfe74e0");
      expect(el.querySelector(".nh-turn-row__copy-btn")?.classList.contains("nh-turn-row__copy-btn--copied")).toBe(true);
    });
    expect(onCopy).toHaveBeenCalledWith({ sessionId: "sess-copy", turnId: "turn_14_1bfe74e0" });
    expect(onToggle).not.toHaveBeenCalled();
    expect(el.expanded).toBe(false);

    el.turnId = "   ";
    await el.updateComplete;
    expect(el.querySelector(".nh-turn-row__copy-btn")).toBeNull();
  });

  it("uses role=button without nested button tags on child request rows and supports Enter/Space", async () => {
    const el = document.createElement("nh-turn-row") as NhTurnRow;
    el.sessionId = "sess-kb";
    el.turnId = "turn-kb";
    el.expanded = true;
    el.requestCount = 1;
    el.requests = [makeChild(7)];
    document.body.appendChild(el);
    await el.updateComplete;

    const childRow = el.querySelector<HTMLElement>(".nh-turn-row__child-btn")!;
    expect(childRow.tagName).toBe("DIV");
    expect(childRow.getAttribute("role")).toBe("button");
    expect(childRow.closest("button")).toBeNull();

    const selected: string[] = [];
    el.addEventListener("nh-turn-request-select", (e) => selected.push((e as CustomEvent<{ requestId: string }>).detail.requestId));
    childRow.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    childRow.dispatchEvent(new KeyboardEvent("keydown", { key: " ", bubbles: true }));
    childRow.click();
    expect(selected).toEqual(["req-7", "req-7", "req-7"]);
  });

  it("renders count-matched inline skeleton rows without spurious load-more footer on initial expand", async () => {
    const el1 = document.createElement("nh-turn-row") as NhTurnRow;
    el1.sessionId = "sess-skel-1";
    el1.turnId = "turn-skel-1";
    el1.requestCount = 1;
    el1.totalChildCount = 1;
    el1.loading = true;
    el1.expanded = true;
    el1.requests = [];
    document.body.appendChild(el1);
    await el1.updateComplete;

    expect(el1.querySelectorAll(".nh-turn-row__child-skeleton").length).toBe(1);
    expect(el1.querySelector("nh-loading")).toBeNull();
    expect(el1.querySelector(".nh-turn-row__more")).toBeNull();

    const el15 = document.createElement("nh-turn-row") as NhTurnRow;
    el15.sessionId = "sess-skel-15";
    el15.turnId = "turn-skel-15";
    el15.requestCount = 15;
    el15.totalChildCount = 15;
    el15.loading = true;
    el15.expanded = true;
    el15.requests = [];
    document.body.appendChild(el15);
    await el15.updateComplete;

    expect(el15.querySelectorAll(".nh-turn-row__child-skeleton").length).toBe(10);
    expect(el15.querySelector(".nh-turn-row__more .nh-turn-row__more-skeleton")).not.toBeNull();
    expect(el15.querySelector(".nh-turn-row__more nh-button")).toBeNull();

    const elToggle = document.createElement("nh-turn-row") as NhTurnRow;
    elToggle.sessionId = "sess-skel-toggle";
    elToggle.turnId = "turn-skel-toggle";
    elToggle.requestCount = 4;
    elToggle.totalChildCount = 4;
    elToggle.requests = [];
    elToggle.addEventListener("nh-turn-toggle", (e) => {
      if ((e as CustomEvent<{ expanded: boolean }>).detail.expanded) {
        elToggle.loading = true;
      }
    });
    document.body.appendChild(elToggle);
    await elToggle.updateComplete;

    elToggle.querySelector<HTMLButtonElement>(".nh-turn-row__toggle")!.click();
    await elToggle.updateComplete;
    expect(elToggle.querySelectorAll(".nh-turn-row__child-skeleton").length).toBe(4);
    expect(elToggle.textContent).not.toContain("Chưa có request nào khớp bộ lọc");
  });
});
