import { afterEach, describe, expect, it, vi } from "vitest";
import "../components/logs/pagination";
import { computePaginationWindow, type NhPagination } from "../components/logs/pagination";

describe("<nh-pagination> (§AD)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("caps page window to <=7 items, displays new-rows pill, and emits page events", async () => {
    expect(computePaginationWindow(10, 50).length).toBeLessThanOrEqual(7);

    const el = document.createElement("nh-pagination") as NhPagination;
    el.page = 2;
    el.pageSize = 50;
    el.total = 480;
    el.newRowsCount = 4;
    document.body.appendChild(el);
    await el.updateComplete;

    expect(el.shadowRoot).toBeNull();
    expect(el.querySelector('nav[aria-label="Phân trang"]')).not.toBeNull();
    expect(el.querySelector(".nh-pagination__new-pill")?.textContent).toContain("Có 4 dòng mới");

    const onJumpNew = vi.fn();
    const onPageChange = vi.fn();
    el.addEventListener("nh-page-jump-new", onJumpNew);
    el.addEventListener("nh-page-change", (e) => onPageChange((e as CustomEvent).detail));

    el.querySelector<HTMLButtonElement>(".nh-pagination__new-pill")?.click();
    expect(onJumpNew).toHaveBeenCalledTimes(1);
    expect(onPageChange).toHaveBeenCalledWith({ page: 1, pageSize: 50 });
  });
});
