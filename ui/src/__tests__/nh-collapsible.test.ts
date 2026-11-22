import { afterEach, describe, expect, it, vi } from "vitest";
import { html } from "lit";
import "../components/common/collapsible";
import type { NhCollapsible } from "../components/common/collapsible";

describe("<nh-collapsible> (§K)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    localStorage.clear();
  });

  it("renders native <details> variant in Light DOM with always-visible badge", async () => {
    const el = document.createElement("nh-collapsible") as NhCollapsible;
    el.variant = "details";
    el.heading = "Chi tiết 3 lần thử";
    el.badgeText = "1 lỗi";
    el.badgeVariant = "error";
    el.body = html`<p>Nội dung chi tiết</p>`;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const details = el.querySelector("details")!;
    expect(details.open).toBe(false);
    expect(el.querySelector("summary")?.textContent).toContain("1 lỗi");
    expect(el.querySelector("summary h1, summary h2, summary h3")).toBeNull();

    details.open = true;
    details.dispatchEvent(new Event("toggle"));
    await el.updateComplete;
    expect(el.open).toBe(true);
  });

  it("renders lane variant with hidden='until-found', beforematch auto-expand, and storageKey persistence", async () => {
    const el = document.createElement("nh-collapsible") as NhCollapsible;
    el.variant = "lane";
    el.heading = "Chuẩn";
    el.draggable = true;
    el.storageKey = "lane-chuan";
    el.body = html`<p>Leg A-1</p>`;
    document.body.appendChild(el);
    await el.updateComplete;

    const onToggle = vi.fn();
    el.addEventListener("nh-toggle", (e) => onToggle((e as CustomEvent).detail));

    const trigger = el.querySelector<HTMLButtonElement>(".nh-collapsible__trigger")!;
    const panel = el.querySelector<HTMLElement>(".nh-collapsible__lane-panel")!;
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(panel.getAttribute("hidden")).toBe("until-found");

    panel.dispatchEvent(new Event("beforematch", { bubbles: true }));
    await el.updateComplete;
    expect(el.open).toBe(true);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    expect(panel.hasAttribute("hidden")).toBe(false);
    expect(onToggle).toHaveBeenCalledWith({ open: true });
    expect(localStorage.getItem("nh_col_lane-chuan")).toBe("1");
  });
});
