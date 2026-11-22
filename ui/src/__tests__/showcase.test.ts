import { afterEach, describe, expect, it } from "vitest";
import type { NhExternalLink } from "../components/providers/external-link";
import "../showcase/main";
import { REGISTRY, type NhShowcase } from "../showcase/main";

describe("nh-showcase", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    document.documentElement.setAttribute("data-theme", "light");
  });

  it("renders into Light DOM, displays button variants, and registers all 30 components", async () => {
    expect(REGISTRY.length).toBe(30);
    const el = document.createElement("nh-showcase") as NhShowcase;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector("nh-button[variant='primary']")).not.toBeNull();
    expect(el.querySelector("nh-button[variant='secondary']")).not.toBeNull();
    expect(el.querySelector("nh-button[variant='ghost']")).not.toBeNull();
    expect(el.querySelector("nh-button[variant='danger']")).not.toBeNull();
    expect(el.querySelector("nh-button[variant='secondary-danger']")).not.toBeNull();
  });

  it("switches through all 30 component tabs without runtime errors and checks composite table cell clicks", async () => {
    const el = document.createElement("nh-showcase") as NhShowcase;
    document.body.appendChild(el);
    await el.updateComplete;

    const navBtns = Array.from(el.querySelectorAll<HTMLButtonElement>(".sc-nav-item"));
    expect(navBtns.length).toBe(30);

    for (const btn of navBtns) {
      btn.click();
      await el.updateComplete;
      const title = el.querySelector(".sc-stage-title")?.textContent ?? "";
      expect(title.length).toBeGreaterThan(3);
    }

    // Verify §E · Table composite controls don't trigger false nh-row-click
    const tableBtn = navBtns.find((b) => b.dataset.componentId === "table")!;
    tableBtn.click();
    await el.updateComplete;
    const extHost = el.querySelector<NhExternalLink>("nh-external-link")!;
    await extHost.updateComplete;
    const extAnchor = extHost.querySelector<HTMLElement>("a");
    expect(extAnchor).not.toBeNull();
    extAnchor?.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    await el.updateComplete;
    expect(el.querySelector(".sc-log")?.textContent).not.toContain("nh-row-click");
  });

  it("toggles data-theme and mobile viewport stage", async () => {
    const el = document.createElement("nh-showcase") as NhShowcase;
    document.body.appendChild(el);
    await el.updateComplete;

    const buttons = Array.from(el.querySelectorAll(".sc-ctrl-btn")) as HTMLButtonElement[];
    const darkBtn = buttons.find((b) => b.textContent?.trim() === "Dark");
    const mobileBtn = buttons.find((b) => b.textContent?.trim() === "Mobile (390px)");

    darkBtn?.click();
    await el.updateComplete;
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");

    mobileBtn?.click();
    await el.updateComplete;
    expect(el.querySelector(".sc-stage--mobile")).not.toBeNull();
  });
});
