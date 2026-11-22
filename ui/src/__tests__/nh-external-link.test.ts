import { afterEach, describe, expect, it } from "vitest";
import "../components/providers/external-link";
import type { NhExternalLink } from "../components/providers/external-link";

describe("<nh-external-link> (§Q)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("renders safe http/https links in Light DOM with rel=noopener noreferrer and sr-only tab note", async () => {
    const el = document.createElement("nh-external-link") as NhExternalLink;
    el.href = "https://platform.claude.com/settings/billing";
    el.label = "Mở trang nạp tiền";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    const anchor = el.querySelector<HTMLAnchorElement>("a.nh-external-link");
    expect(anchor).not.toBeNull();
    expect(anchor?.getAttribute("target")).toBe("_blank");
    expect(anchor?.getAttribute("rel")).toBe("noopener noreferrer");
    expect(anchor?.textContent).toContain("Mở trang nạp tiền");
    expect(anchor?.querySelector(".sr-only")?.textContent).toContain("mở tab mới");
  });

  it("rejects empty or unsafe schemes like javascript:", async () => {
    const el = document.createElement("nh-external-link") as NhExternalLink;
    el.href = "javascript:alert(1)";
    el.label = "Xấu";
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.querySelector("a")).toBeNull();

    el.href = "";
    await el.updateComplete;
    expect(el.querySelector("a")).toBeNull();
  });
});
