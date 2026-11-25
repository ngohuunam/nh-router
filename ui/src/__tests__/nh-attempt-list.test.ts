import { afterEach, describe, expect, it, vi } from "vitest";
import type { NhButton } from "../components/common/button";
import "../components/logs/attempt-list";
import type { NhAttemptList } from "../components/logs/attempt-list";

describe("<nh-attempt-list> (§X)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders numbered attempts, fallback routeReason, Copy JSON feedback, and studio/filter events", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    const el = document.createElement("nh-attempt-list") as NhAttemptList;
    el.routeReason = "Fallback sang B-1 vì A-1 lỗi 502";
    el.attempts = [
      { attemptNo: 1, legId: "A-1", providerName: "Prov A", modelId: "claude-sonnet", maskedKey: "sk-••11", statusCode: 502, outcome: "error", latencyMs: 410, scriptAction: "next_leg", errorMessage: "Bad Gateway" },
      { attemptNo: 2, legId: "B-1", providerName: "Prov B", modelId: "gpt-4o", maskedKey: "sk-••22", statusCode: 200, outcome: "ok", latencyMs: 280 },
    ];
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.textContent).toContain("①");
    expect(el.textContent).toContain("②");
    expect(el.textContent).toContain("sk-••11");
    expect(el.textContent).toContain("Fallback sang B-1");

    const copyBtn = el.querySelector<HTMLButtonElement>(".nh-attempt-list__copy-btn")!;
    copyBtn.click();
    await Promise.resolve();
    await Promise.resolve();
    await el.updateComplete;
    expect(el.querySelector('[role="status"]')?.textContent).toBe("Đã sao chép JSON");

    const onFilter = vi.fn();
    el.addEventListener("nh-attempt-filter-leg", (e) => onFilter((e as CustomEvent).detail));
    const buttons = Array.from(el.querySelectorAll<NhButton>("nh-button"));
    await Promise.all(buttons.map((b) => b.updateComplete));
    buttons.find((b) => b.label === "Lọc theo leg này")!.querySelector("button")!.click();
    expect(onFilter).toHaveBeenCalledWith({ legId: "A-1" });
  });

  it("renders error badge when outcome='error' even with statusCode=200 and preserves outcome precedence matrix (EX-01)", async () => {
    const el = document.createElement("nh-attempt-list") as NhAttemptList;
    el.attempts = [
      { attemptNo: 1, legId: "B-1", statusCode: 200, outcome: "error", errorClass: "stream_error", errorMessage: "Unexpected EOF" },
      { attemptNo: 2, legId: "B-2", statusCode: 200, outcome: "ok" },
      { attemptNo: 3, legId: "B-3", statusCode: 200 },
      { attemptNo: 4, legId: "B-4", statusCode: 502 },
      { attemptNo: 5, legId: "B-5", statusCode: 200, outcome: "cooldown" },
      { attemptNo: 6, legId: "B-6", statusCode: 200, outcome: "retried" },
      { attemptNo: 7, legId: "B-7", statusCode: 0, outcome: "gate_blocked" },
    ];
    document.body.appendChild(el);
    await el.updateComplete;

    const items = Array.from(el.querySelectorAll<HTMLElement>(".nh-attempt-list__item"));
    expect(items).toHaveLength(7);

    // 1. statusCode=200 + outcome="error" -> error badge, NO success badge
    expect(items[0]!.textContent).toContain("HTTP 200");
    expect(items[0]!.querySelector(".nh-badge--error")).not.toBeNull();
    expect(items[0]!.querySelector(".nh-badge--success")).toBeNull();

    // 2. statusCode=200 + outcome="ok" -> success
    expect(items[1]!.querySelector(".nh-badge--success")).not.toBeNull();

    // 3. statusCode=200 + outcome=undefined -> fallback success
    expect(items[2]!.querySelector(".nh-badge--success")).not.toBeNull();

    // 4. statusCode=502 + outcome=undefined -> error
    expect(items[3]!.querySelector(".nh-badge--error")).not.toBeNull();
    expect(items[3]!.querySelector(".nh-badge--success")).toBeNull();

    // 5 & 6. cooldown / retried -> warning even if 200
    expect(items[4]!.querySelector(".nh-badge--warning")).not.toBeNull();
    expect(items[4]!.querySelector(".nh-badge--success")).toBeNull();
    expect(items[5]!.querySelector(".nh-badge--warning")).not.toBeNull();
    expect(items[5]!.querySelector(".nh-badge--success")).toBeNull();

    // 7. gate_blocked -> neutral
    expect(items[6]!.querySelector(".nh-badge--neutral")).not.toBeNull();
  });
});
