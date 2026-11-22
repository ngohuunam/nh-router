import { afterEach, describe, expect, it } from "vitest";
import { html } from "lit";
import "../components/common/process-bar";
import "../components/common/button";
import type { NhProcessBar } from "../components/common/process-bar";

describe("<nh-process-bar> (§N)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders draft and simulation variants in Light DOM with readable text and actions", async () => {
    const el = document.createElement("nh-process-bar") as NhProcessBar;
    el.variant = "draft";
    el.label = "Bản nháp #2 — 3 thay đổi chưa commit";
    el.summary = "Thêm B-1 vào Chuẩn";
    el.actions = html`<nh-button variant="primary" size="sm" label="Commit → v5"></nh-button>`;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector(".nh-process-bar--draft")).not.toBeNull();
    expect(el.textContent).toContain("Bản nháp #2");
    expect(el.querySelector("nh-button")).not.toBeNull();

    el.variant = "simulation";
    el.timestamp = "14:05";
    await el.updateComplete;
    expect(el.querySelector(".nh-process-bar--simulation")).not.toBeNull();
    expect(el.textContent).toContain("14:05");
  });
});
