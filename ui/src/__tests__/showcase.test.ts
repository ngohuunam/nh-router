import { afterEach, describe, expect, it } from "vitest";
import "../showcase/main";
import type { NhShowcase } from "../showcase/main";

describe("nh-showcase", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    document.documentElement.setAttribute("data-theme", "light");
  });

  it("renders into Light DOM and displays button variants", async () => {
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
