import { afterEach, describe, expect, it } from "vitest";
import "../components/dashboard/chart";
import type { NhChart } from "../components/dashboard/chart";

describe("<nh-chart> (§AF)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders stacked SVGs, focusgroup/tablist tabs, crosshair tooltip on hover, and agent summary in Light DOM", async () => {
    const el = document.createElement("nh-chart") as NhChart;
    el.series = [
      { label: "10:00", requests: 120, errors: 3, cachePct: 45, p50Ms: 180, p95Ms: 420 },
      { label: "11:00", requests: 180, errors: 6, cachePct: 52, p50Ms: 210, p95Ms: 510 },
      { label: "12:00", requests: 90, errors: 1, cachePct: 60, p50Ms: 150, p95Ms: 310 },
    ];
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelectorAll("svg.nh-chart__svg").length).toBe(2);
    expect(el.querySelector(".nh-chart__tabs")?.getAttribute("focusgroup")).toBe("tablist nomemory");
    expect(el.querySelector(".nh-chart__summary")?.textContent).toContain("390 request");
    expect(el.querySelector("svg text.nh-chart__axis-label")?.namespaceURI).toBe("http://www.w3.org/2000/svg");

    const bands = el.querySelectorAll<SVGElement>(".nh-chart__band");
    expect(bands.length).toBe(3);
    expect(bands[0].namespaceURI).toBe("http://www.w3.org/2000/svg");
    bands[1].dispatchEvent(new Event("pointerenter", { bubbles: true }));
    await el.updateComplete;
    const tip = el.querySelector(".nh-chart__tooltip");
    expect(tip?.textContent).toContain("11:00");
    expect(tip?.textContent).toContain("180");
  });

  it("renders loading skeleton and empty state cleanly", async () => {
    const el = document.createElement("nh-chart") as NhChart;
    el.loading = true;
    document.body.appendChild(el);
    await el.updateComplete;
    expect(el.querySelector("nh-loading")).not.toBeNull();

    el.loading = false;
    el.series = [];
    await el.updateComplete;
    expect(el.querySelector("nh-empty-state")).not.toBeNull();
  });
});
