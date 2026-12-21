import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/studio/error-script-dialog";
import { validateErrorScriptMap, type NhErrorScriptDialog } from "../components/studio/error-script-dialog";

async function settleDialog(el: NhErrorScriptDialog): Promise<void> {
  await el.updateComplete;
  const dlg = el.querySelector<any>("nh-dialog");
  if (dlg) await dlg.updateComplete;
  const children = Array.from(el.querySelectorAll<any>("nh-button, nh-segmented, nh-popover"));
  await Promise.all(children.map((c) => c.updateComplete));
}

describe("<nh-error-script-dialog> (§P)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders native <nh-dialog>, 7 error classes, preset chooser, always-visible tester, and step chips in Light DOM", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.setAttribute("leg-id", "A-1");
    el.open = true;
    el.providerLabel = "Prov A";
    el.modelId = "claude-sonnet";
    document.body.appendChild(el);
    await settleDialog(el);

    expect(el.shadowRoot).toBeNull();
    expect(el.legId).toBe("A-1");
    expect(el.querySelector("nh-dialog dialog")?.hasAttribute("open")).toBe(true);
    expect(el.querySelectorAll("[data-error-class]").length).toBe(7);
    expect(el.querySelector('[data-error-class="turn_limit"]')).not.toBeNull();
    expect(el.querySelector(".nh-esd__chip--stop")).not.toBeNull();
    const chooser = el.querySelector<HTMLSelectElement>(".nh-esd__library select")!;
    expect(Array.from(chooser.options).map((o) => o.value)).toEqual([
      "builtin:standard", "builtin:persistent", "builtin:fail_fast",
    ]);
    expect(chooser.value).toBe("builtin:standard");
    expect(el.querySelector("[data-rule-tester]")).not.toBeNull();
  });

  it("validates terminal steps, blocks saving invalid chains, and emits save-script when valid", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    document.body.appendChild(el);
    await settleDialog(el);

    const row5xx = el.querySelector('[data-error-class="5xx"]')!;
    const removeBtns = row5xx.querySelectorAll<HTMLButtonElement>(".nh-esd__chip-btn[aria-label='Gỡ bước']");
    removeBtns[removeBtns.length - 1].click(); // remove terminal next_leg, leaving only retry
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__validation--err")).not.toBeNull();
    const saveHost = Array.from(el.querySelectorAll<HTMLElement>("nh-button")).find(
      (b) => b.textContent?.includes("Lưu kịch bản"),
    )!;
    const saveBtn = saveHost.querySelector<HTMLButtonElement>("button")!;
    expect(saveBtn.disabled).toBe(true);

    // Add stop via popover select
    const addPopover = row5xx.querySelector("nh-popover")!;
    addPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "stop" }, bubbles: true }));
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__validation--ok")).not.toBeNull();
    expect(saveBtn.disabled).toBe(false);

    const saved = vi.fn();
    el.addEventListener("save-script", (e) => saved((e as CustomEvent).detail));
    saveBtn.click();
    expect(saved).toHaveBeenCalledWith(expect.objectContaining({ legId: "A-1" }));
  });

  it("allows returning from dirty custom state to Chuẩn, preserves custom on Giữ lại, and applies on confirm", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    el.preset = "standard";
    document.body.appendChild(el);
    await settleDialog(el);

    // Edit 5xx to enter dirty "custom" state
    const row5xx = el.querySelector('[data-error-class="5xx"]')!;
    const addPopover = row5xx.querySelector("nh-popover")!;
    addPopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "stop" }, bubbles: true }));
    await settleDialog(el);

    const chooser = el.querySelector<HTMLSelectElement>(".nh-esd__library select")!;
    const choose = async (value: string) => {
      chooser.value = value;
      chooser.dispatchEvent(new Event("change", { bubbles: true }));
      await settleDialog(el);
    };
    expect(chooser.value).toBe("draft");
    expect(el.querySelector(".nh-esd__library-state")?.textContent?.trim()).toBe("Đang chỉnh sửa");

    // Chọn "Chuẩn" khi đang sửa dở -> hiện xác nhận, chưa đổi lựa chọn.
    await choose("builtin:standard");
    await settleDialog(el);
    expect(el.querySelector(".nh-esd__confirm-preset")).not.toBeNull();
    expect(chooser.value).toBe("draft");

    // Giữ lại -> đóng xác nhận, bản nháp tùy chỉnh còn nguyên.
    const keepBtn = Array.from(el.querySelectorAll<HTMLElement>(".nh-esd__confirm-preset nh-button")).find(
      (b) => b.getAttribute("label") === "Giữ lại",
    )!;
    keepBtn.querySelector("button")!.click();
    await settleDialog(el);
    expect(el.querySelector(".nh-esd__confirm-preset")).toBeNull();
    expect(chooser.value).toBe("draft");
    expect((el as any)._dirty).toBe(true);

    // Chọn lại "Chuẩn" -> vẫn phải xác nhận, rồi "Áp dụng preset" mới thay bản nháp.
    await choose("builtin:standard");
    await settleDialog(el);
    expect(el.querySelector(".nh-esd__confirm-preset")).not.toBeNull();
    const applyBtn = Array.from(el.querySelectorAll<HTMLElement>(".nh-esd__confirm-preset nh-button")).find(
      (b) => b.getAttribute("label") === "Áp dụng preset",
    )!;
    applyBtn.querySelector("button")!.click();
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__confirm-preset")).toBeNull();
    expect(chooser.value).toBe("builtin:standard");
    expect(el.querySelector(".nh-esd__library-state")?.textContent?.trim()).toBe("Đang dùng: Chuẩn");
    expect((el as any)._dirty).toBe(false);
    expect((el as any)._draftScript["5xx"]).not.toEqual(
      expect.arrayContaining([expect.objectContaining({ action: "stop" })]),
    );
  });

  it("immediately switches non-dirty custom dialog to Chuẩn without confirm banner and emits preset='standard'", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    el.preset = "custom";
    el.script = {
      "429": [{ action: "next_leg" }],
      "5xx": [{ action: "stop" }],
      timeout: [{ action: "next_leg" }],
      network: [{ action: "next_leg" }],
      "401_403": [{ action: "next_leg" }],
      other: [{ action: "next_leg" }],
    };
    document.body.appendChild(el);
    await settleDialog(el);

    const chooser = el.querySelector<HTMLSelectElement>(".nh-esd__library select")!;
    expect(chooser.value).toBe("draft");
    chooser.value = "builtin:standard";
    chooser.dispatchEvent(new Event("change", { bubbles: true }));
    await settleDialog(el);

    expect(el.querySelector(".nh-esd__confirm-preset")).toBeNull();
    expect(chooser.value).toBe("builtin:standard");
    expect(el.querySelector(".nh-esd__library-state")?.textContent?.trim()).toBe("Đang dùng: Chuẩn");

    const saved = vi.fn();
    el.addEventListener("save-script", (e) => saved((e as CustomEvent).detail));
    const saveBtn = Array.from(el.querySelectorAll<HTMLElement>("nh-button"))
      .find((b) => b.getAttribute("label") === "Lưu kịch bản")!
      .querySelector("button")!;
    saveBtn.click();
    expect(saved).toHaveBeenCalledWith(expect.objectContaining({ legId: "A-1", preset: "standard" }));
  });

  it("enforces strict ceiling lock on turn_limit -> stop when turnLimitEligible=false and unlocks when true", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    el.turnLimitEligible = false;
    el.script = { turn_limit: [{ action: "stop" }] };
    document.body.appendChild(el);
    await settleDialog(el);

    const turnRow = el.querySelector('[data-error-class="turn_limit"]')!;
    expect(turnRow.querySelector(".nh-esd__row-lock")?.textContent).toContain("Đã khóa");
    const stopQuickBtn = Array.from(turnRow.querySelectorAll<HTMLButtonElement>(".nh-esd__turn-btn")).find((b) =>
      b.textContent?.includes("Dừng (HTTP 400)"),
    )!;
    expect(stopQuickBtn.disabled).toBe(true);

    // Invalid script with turn_limit: stop while !turnLimitEligible blocks Save
    expect(el.querySelector(".nh-esd__validation--err")).not.toBeNull();
    const saveBtn = Array.from(el.querySelectorAll<HTMLElement>("nh-button"))
      .find((b) => b.getAttribute("label") === "Lưu kịch bản")!
      .querySelector("button")!;
    expect(saveBtn.disabled).toBe(true);

    expect(validateErrorScriptMap({ turn_limit: [{ action: "stop" }] }, false).errors.length).toBeGreaterThan(0);

    // Switch to turnLimitEligible = true -> unlocks Dừng (HTTP 400)
    el.turnLimitEligible = true;
    await settleDialog(el);
    expect(turnRow.querySelector(".nh-esd__row-lock")).toBeNull();
    expect(stopQuickBtn.disabled).toBe(false);
    expect(saveBtn.disabled).toBe(false);

    // Reset to next_leg then click quick button to pick stop cleanly
    const nextLegBtn = Array.from(turnRow.querySelectorAll<HTMLButtonElement>(".nh-esd__turn-btn")).find((b) =>
      b.textContent?.includes("Leg kế"),
    )!;
    nextLegBtn.click();
    await settleDialog(el);
    stopQuickBtn.click();
    await settleDialog(el);

    const saved = vi.fn();
    el.addEventListener("save-script", (e) => saved((e as CustomEvent).detail));
    saveBtn.click();
    expect(saved).toHaveBeenCalledWith(
      expect.objectContaining({
        legId: "A-1",
        script: expect.objectContaining({ turn_limit: [{ action: "stop" }] }),
      }),
    );
  });

  it("supports custom rules (templates, HTTP codes, regex body), advanced step params, auto-lock switch, Rule Tester, and Multi-Leg apply", async () => {
    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "ANT-1";
    el.providerId = "p-ant";
    el.keyCount = 1;
    el.turnLimitEligible = true;
    el.otherLegs = [
      { legId: "ANT-2", label: "antitools · flash", providerId: "p-ant", script: {}, turnLimitEligible: true },
      { legId: "XING-1", label: "xingchi · gpt", providerId: "p-xing", script: {}, turnLimitEligible: false },
    ];
    document.body.appendChild(el);
    await settleDialog(el);

    // Single-key warning appears when keyCount=1 and auto_lock_keys is enabled
    expect(el.querySelector(".nh-esd__validation--ok")?.textContent).toContain("chỉ có 1 key");
    // Turn limit row has no duplicate step chain <ol>
    expect(el.querySelector('[data-error-class="turn_limit"] .nh-esd__chain')).toBeNull();

    // 1. Add custom rule from Quick Template (+ Mẫu nhanh -> tpl_403_waf)
    const templatePopover = Array.from(el.querySelectorAll("nh-popover")).find(
      (p) => p.getAttribute("trigger-label") === "+ Mẫu nhanh",
    )!;
    templatePopover.dispatchEvent(new CustomEvent("nh-popover-select", { detail: { id: "tpl_403_waf" }, bubbles: true }));
    await settleDialog(el);

    const customCards = el.querySelectorAll("[data-custom-rule-id]");
    expect(customCards.length).toBe(1);
    expect(customCards[0]?.textContent).toContain("403 Chặn WAF");

    // 2. Open advanced params gear on 429 cooldown step -> enable Retry-After and set after_failures=3
    const row429 = el.querySelector('[data-error-class="429"]')!;
    const gearBtn = row429.querySelector<HTMLButtonElement>('.nh-esd__chip-btn[aria-label="Tùy chỉnh tham số bước"]')!;
    gearBtn.click();
    await settleDialog(el);

    const advBar = row429.querySelector("[data-step-adv]")!;
    expect(advBar).not.toBeNull();
    const raCheck = advBar.querySelector<HTMLInputElement>('input[type="checkbox"]')!;
    raCheck.checked = true;
    raCheck.dispatchEvent(new Event("change"));
    const afInput = advBar.querySelector<HTMLInputElement>('input[type="number"]')!;
    afInput.value = "3";
    afInput.dispatchEvent(new Event("change"));
    await settleDialog(el);
    expect(row429.textContent).toContain("RA");
    expect(row429.textContent).toContain("≥3");

    // 3. Rule Tester (Thử nhanh) luôn hiển thị cạnh các lớp lỗi; thử HTTP 403 + "cloudflare" -> khớp custom rule #1.
    const tester = el.querySelector("[data-rule-tester]")!;
    const statusInput = tester.querySelector<HTMLInputElement>('input[aria-label="Mã HTTP thử nghiệm"]')!;
    statusInput.value = "403";
    statusInput.dispatchEvent(new Event("input"));
    const bodyInput = tester.querySelector<HTMLTextAreaElement>('textarea[aria-label="Nội dung response thử nghiệm"]')!;
    bodyInput.value = "Blocked by Cloudflare WAF";
    bodyInput.dispatchEvent(new Event("input"));
    await settleDialog(el);

    expect(tester.querySelector(".nh-esd__tester-match")?.textContent).toContain("403 Chặn WAF");
    expect(el.querySelector("[data-custom-rule-id]")?.classList.contains("nh-esd__row--matched")).toBe(true);

    // 4. Open Multi-Leg Apply and click "Cùng Provider" -> selects ANT-2
    const applyBtn = Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-esd__tool-btn")).find((b) =>
      b.textContent?.includes("Áp dụng nhiều Leg"),
    )!;
    applyBtn.click();
    await settleDialog(el);

    const sameProvBtn = Array.from(el.querySelectorAll<HTMLButtonElement>("[data-multi-leg-strip] .nh-esd__mini-btn")).find(
      (b) => b.textContent?.includes("Cùng Provider"),
    )!;
    sameProvBtn.click();
    await settleDialog(el);

    // 5. Save and verify emitted payload includes custom_rules, 429 extras, and targetLegIds=["ANT-2"]
    const saved = vi.fn();
    el.addEventListener("nh-save-script", (e) => saved((e as CustomEvent).detail));
    const saveHost = Array.from(el.querySelectorAll<HTMLElement>("nh-button")).find((b) =>
      b.getAttribute("label")?.includes("Lưu kịch bản"),
    )!;
    saveHost.querySelector("button")!.click();

    expect(saved).toHaveBeenCalledTimes(1);
    const payload = saved.mock.calls[0]![0];
    expect(payload.legId).toBe("ANT-1");
    expect(payload.targetLegIds).toEqual(["ANT-2"]);
    expect(payload.script.custom_rules.length).toBe(1);
    expect(payload.script.custom_rules[0].status_codes).toEqual([403]);
    expect(payload.script["429"][0]).toEqual(
      expect.objectContaining({ action: "cooldown_key", seconds: 15, respect_retry_after: true, after_failures: 3 }),
    );
  });

  it("validates ReDoS/length/count, preserves raw invalid codes, keeps gear in sync on step move, auto-sets delay_ms on exponential backoff, prunes turn_limit stop targets, and is idempotent on style registration", async () => {
    const mod = await import("../components/studio/error-script-dialog");
    const styleDocument = document.implementation.createHTMLDocument("isolated styles");
    mod.registerErrorScriptDialogStyles(styleDocument, "fixture-nonce");
    mod.registerErrorScriptDialogStyles(styleDocument, "fixture-nonce");
    const styles = styleDocument.querySelectorAll<HTMLStyleElement>('style[data-nh-style="nh-error-script-dialog-styles"]');
    expect(styles.length).toBe(1);
    expect(styles[0].nonce).toBe("fixture-nonce");

    const redos = validateErrorScriptMap({
      custom_rules: [{ id: "bad", name: "ReDoS", enabled: true, status_codes: [400], body_pattern: "re:(a+)+$", steps: [{ action: "next_leg" }] }],
    });
    expect(redos.errors.some((e) => e.includes("ReDoS"))).toBe(true);

    const tooLong = validateErrorScriptMap({
      custom_rules: [{ id: "long", name: "Long", enabled: true, status_codes: [400], body_pattern: "x".repeat(mod.MAX_BODY_PATTERN_LEN + 1), steps: [{ action: "next_leg" }] }],
    });
    expect(tooLong.errors.some((e) => e.includes(String(mod.MAX_BODY_PATTERN_LEN)))).toBe(true);

    const el = document.createElement("nh-error-script-dialog") as NhErrorScriptDialog;
    el.open = true;
    el.legId = "A-1";
    el.providerId = "prov-a";
    el.turnLimitEligible = true;
    el.otherLegs = [
      { legId: "A-2", label: "Leg A2", providerId: "prov-a", turnLimitEligible: true, preset: "standard", script: {} },
      { legId: "B-1", label: "Leg B1 (no limit)", providerId: "prov-b", turnLimitEligible: false, preset: "standard", script: {} },
    ];
    document.body.appendChild(el);
    await settleDialog(el);

    // Move 429 step 0 <-> step 1 while keeping terminal next_leg intact -> gear tracks the moved step
    const row429 = el.querySelector('[data-error-class="429"]')!;
    const gearBtn429 = row429.querySelectorAll<HTMLButtonElement>('.nh-esd__chip-btn[aria-label="Tùy chỉnh tham số bước"]')[0]!;
    gearBtn429.click();
    await settleDialog(el);
    expect(row429.querySelector("[data-step-adv]")?.getAttribute("data-step-adv")).toBe("429:0");
    row429.querySelectorAll<HTMLButtonElement>('.nh-esd__chip-btn[aria-label="Đưa bước sang phải"]')[0]!.click();
    await settleDialog(el);
    expect(row429.querySelector("[data-step-adv]")?.getAttribute("data-step-adv")).toBe("429:1");

    // Selecting exponential backoff on 5xx:0 auto-sets delay_ms = 500
    const row5xx = el.querySelector('[data-error-class="5xx"]')!;
    row5xx.querySelectorAll<HTMLButtonElement>('.nh-esd__chip-btn[aria-label="Tùy chỉnh tham số bước"]')[0]!.click();
    await settleDialog(el);
    const backoffSel = row5xx.querySelector<HTMLSelectElement>("[data-step-adv] .nh-esd__adv-select")!;
    backoffSel.value = "exponential";
    backoffSel.dispatchEvent(new Event("change"));
    await settleDialog(el);
    const delayInput = row5xx.querySelector<HTMLInputElement>("[data-step-adv] .nh-esd__adv-input")!;
    expect(delayInput.value).toBe("500");

    // Select both A-2 and B-1 in multi-leg apply, then switch turn_limit to "stop" -> B-1 (ineligible) must be excluded from save payload & count
    const applyBtn = Array.from(el.querySelectorAll<HTMLButtonElement>(".nh-esd__tool-btn")).find((b) => b.textContent?.includes("Áp dụng nhiều Leg"))!;
    applyBtn.click();
    await settleDialog(el);
    const allBtn = Array.from(el.querySelectorAll<HTMLButtonElement>("[data-multi-leg-strip] .nh-esd__mini-btn")).find((b) => b.textContent?.includes("Chọn tất cả"))!;
    allBtn.click();
    await settleDialog(el);
    expect(el.textContent).toContain("Lưu kịch bản (3 Leg)");

    const stopBtn = Array.from(el.querySelectorAll<HTMLButtonElement>('[data-error-class="turn_limit"] .nh-esd__turn-btn')).find((b) =>
      b.textContent?.includes("Dừng"),
    )!;
    stopBtn.click();
    await settleDialog(el);
    expect(el.textContent).toContain("Lưu kịch bản (2 Leg)");

    // Invalid HTTP code in custom rule preserves raw draft text & blocks save; deleting that rule clears error & re-enables save
    const addRuleHost = Array.from(el.querySelectorAll<HTMLElement>("nh-button")).find((b) => b.getAttribute("label") === "+ Thêm kịch bản")!;
    addRuleHost.querySelector("button")!.click();
    await settleDialog(el);
    const codeInput = el.querySelector<HTMLInputElement>('input[aria-label="Mã HTTP khớp kịch bản"]')!;
    codeInput.value = "9999";
    codeInput.dispatchEvent(new Event("change"));
    await settleDialog(el);
    expect(el.querySelector<HTMLInputElement>('input[aria-label="Mã HTTP khớp kịch bản"]')?.value).toBe("9999");
    expect(el.querySelector(".nh-esd__field-err")).not.toBeNull();
    const saveHost = Array.from(el.querySelectorAll<HTMLElement>("nh-button")).find((b) => b.getAttribute("label")?.includes("Lưu kịch bản"))!;
    expect(saveHost.hasAttribute("disabled")).toBe(true);

    el.querySelector<HTMLButtonElement>('[data-custom-rule-id] button[aria-label="Xóa kịch bản tùy chỉnh"]')!.click();
    await settleDialog(el);
    expect(saveHost.hasAttribute("disabled")).toBe(false);

    const saved = vi.fn();
    el.addEventListener("nh-save-script", (e) => saved((e as CustomEvent).detail));
    saveHost.querySelector("button")!.click();
    expect(saved).toHaveBeenCalledTimes(1);
    expect(saved.mock.calls[0]![0].targetLegIds).toEqual(["A-2"]);
  });
});
