import { afterEach, describe, expect, it, vi } from "vitest";
import { html } from "lit";
import "../components/common/collapsible";
import type { NhCollapsible } from "../components/common/collapsible";
import { nhCollapsibleStyles } from "../components/common/collapsible/nh-collapsible.styles";
import { maskedSecretStyles } from "../components/providers/masked-secret/nh-masked-secret.styles";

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

  it("renders CSS Grid trigger with top-right pinned badge, summary-meta row, and full-width mobile actions", async () => {
    const el = document.createElement("nh-collapsible") as NhCollapsible;
    el.variant = "lane";
    el.setAttribute("heading", "Tên rất dài để kiểm tra wrap không đẩy badge Bật xuống dòng");
    el.setAttribute("badge-text", "Bật");
    el.setAttribute("summary-meta", "deepseek-flash-economy · ctx 128k/200k");
    document.body.appendChild(el);
    await el.updateComplete;

    const trigger = el.querySelector<HTMLButtonElement>(".nh-collapsible__trigger")!;
    expect(trigger.classList.contains("nh-collapsible__trigger--has-badge")).toBe(true);
    expect(trigger.querySelector(".nh-collapsible__badge")?.getAttribute("label")).toBe("Bật");
    expect(trigger.querySelector(".nh-collapsible__meta")?.textContent).toContain("deepseek-flash-economy · ctx 128k/200k");

    expect(nhCollapsibleStyles).toMatch(/\.nh-collapsible__trigger\s*\{[^}]*display:\s*grid/);
    expect(nhCollapsibleStyles).toMatch(/@media\s*\(max-width:\s*639px\)[\s\S]*grid-template-columns:\s*auto minmax\(0,\s*1fr\)\s*auto/);
    expect(nhCollapsibleStyles).toMatch(/\.nh-collapsible__badge\s*\{[^}]*grid-column:\s*3/);
    expect(nhCollapsibleStyles).toMatch(/@media\s*\(max-width:\s*639px\)[\s\S]*\.nh-collapsible__badge\s*\{[^}]*justify-self:\s*end/);
    expect(nhCollapsibleStyles).toMatch(/\.nh-collapsible__meta\s*\{[^}]*grid-column:\s*2\s*\/\s*-1[\s\S]*grid-row:\s*2/);
    expect(nhCollapsibleStyles).toMatch(/\.nh-collapsible__actions\s*\{[^}]*flex:\s*1 1 100%/);
    expect(maskedSecretStyles).toMatch(/@media\s*\(max-width:\s*639px\)[\s\S]*\.nh-masked-secret\s*\{[^}]*flex-wrap:\s*wrap/);
  });
});
