import { afterEach, describe, expect, it } from "vitest";
import "../components/providers/quota-bar";
import type { NhQuotaBar } from "../components/providers/quota-bar";

describe("<nh-quota-bar> (§T)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders native <progress> with warn/full tones without tabindex or inner text", async () => {
    const el = document.createElement("nh-quota-bar") as NhQuotaBar;
    el.label = "Ngân sách tháng";
    el.used = 88;
    el.limit = 100;
    el.unit = "$";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const prog = el.querySelector("progress");
    expect(prog).not.toBeNull();
    expect(prog?.hasAttribute("tabindex")).toBe(false);
    expect(prog?.textContent).toBe("");
    expect(prog?.classList.contains("nh-quota-bar__progress--warn")).toBe(true);

    el.used = 105;
    await el.updateComplete;
    expect(el.querySelector("progress")?.classList.contains("nh-quota-bar__progress--full")).toBe(true);
  });

  it("hides <progress> completely when unknown=true", async () => {
    const el = document.createElement("nh-quota-bar") as NhQuotaBar;
    el.label = "Quota gói Pro";
    el.unknown = true;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector("progress")).toBeNull();
    expect(el.querySelector(".nh-quota-bar__unknown")?.textContent).toContain("Không có API kiểm tra hạn mức");
  });
});
