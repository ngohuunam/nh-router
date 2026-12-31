import { afterEach, describe, expect, it } from "vitest";
import { setActiveUserId } from "../lib/ui-state";
import {
  WARNING_PREFS_STORAGE_KEY,
  filterWarningToast,
  listWarningGroups,
  setAllWarningsEnabled,
  setWarningGroupEnabled,
  setWarningItemEnabled,
} from "../lib/toast-warning-prefs";

const CONFIG_TOAST = {
  variant: "warning" as const,
  title: "Cảnh báo cấu hình (3)",
  description: [
    "Leg A6API-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
    "Leg AGENTTR-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
    "Leg FAN-3: một cảnh báo khác.",
  ].join(" · "),
};

const RETRY_GROUP = "stream_error có bước retry: có nguy cơ trả trùng nội dung.";

describe("tuỳ chọn cảnh báo toast theo user trên trình duyệt", () => {
  afterEach(() => {
    setActiveUserId("all");
    localStorage.clear();
    sessionStorage.clear();
  });

  it("gom cùng nội dung khác ID leg thành một nhóm, lọc từng dòng và tách biệt theo user", () => {
    const all = filterWarningToast(CONFIG_TOAST, "huy");
    expect(all?.title).toBe("Cảnh báo cấu hình (3)");
    expect(all?.description).toContain("Leg A6API-1:");
    expect(listWarningGroups("qa")).toEqual([]);

    const groups = listWarningGroups("huy");
    expect(groups).toHaveLength(2);
    const retry = groups.find((g) => g.label === RETRY_GROUP);
    expect(retry?.items).toHaveLength(2);
    expect(retry?.items.map((item) => item.text)).toEqual([
      "Leg A6API-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
      "Leg AGENTTR-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
    ]);
    expect(retry?.enabled).toBe(true);
    expect(retry?.indeterminate).toBe(false);

    const a6 = retry!.items.find((item) => item.text.startsWith("Leg A6API-1:"))!;
    setWarningItemEnabled(a6.key, false, "huy");
    const filtered = filterWarningToast(CONFIG_TOAST, "huy");
    expect(filtered?.title).toBe("Cảnh báo cấu hình (2)");
    expect(filtered?.description).not.toContain("A6API-1");
    expect(filtered?.description).toContain("AGENTTR-1");
    expect(filtered?.description).toContain("FAN-3");

    // User khác vẫn nhận đủ cảnh báo và không thấy lựa chọn của "huy".
    expect(filterWarningToast(CONFIG_TOAST, "qa")?.title).toBe("Cảnh báo cấu hình (3)");
    expect(listWarningGroups("qa").every((g) => g.disabledCount === 0)).toBe(true);

    setWarningGroupEnabled(retry!.key, false, "huy");
    const oneLeft = filterWarningToast(CONFIG_TOAST, "huy");
    expect(oneLeft?.title).toBe("Cảnh báo cấu hình (1)");
    expect(oneLeft?.description).toBe("Leg FAN-3: một cảnh báo khác.");
    expect(filterWarningToast(CONFIG_TOAST, "qa")?.title).toBe("Cảnh báo cấu hình (3)");
  });

  it("công tắc nhóm có trạng thái chưa chọn một phần và bật lại nhóm sẽ bật đủ mọi dòng", () => {
    filterWarningToast(CONFIG_TOAST, "huy");
    const retry = listWarningGroups("huy").find((g) => g.label === RETRY_GROUP)!;
    setWarningItemEnabled(retry.items[0].key, false, "huy");

    let next = listWarningGroups("huy").find((g) => g.key === retry.key)!;
    expect(next.enabled).toBe(true);
    expect(next.indeterminate).toBe(true);
    expect(next.disabledCount).toBe(1);

    setWarningGroupEnabled(retry.key, false, "huy");
    next = listWarningGroups("huy").find((g) => g.key === retry.key)!;
    expect(next.enabled).toBe(false);
    expect(next.indeterminate).toBe(false);
    expect(next.disabledCount).toBe(2);

    setWarningGroupEnabled(retry.key, true, "huy");
    next = listWarningGroups("huy").find((g) => g.key === retry.key)!;
    expect(next.enabled).toBe(true);
    expect(next.indeterminate).toBe(false);
    expect(next.disabledCount).toBe(0);
    expect(filterWarningToast(CONFIG_TOAST, "huy")?.title).toBe("Cảnh báo cấu hình (3)");
  });

  it("quản lý cảnh báo thường, bỏ qua toast không phải cảnh báo và không mất danh sách khi đang tắt", () => {
    const generic = { variant: "warning" as const, title: "Lưu ý bảo toàn khóa", description: "Nên xem lại khóa." };
    expect(filterWarningToast(generic, "huy")).toEqual(generic);
    expect(filterWarningToast({ variant: "error", title: "Lỗi khác", description: "Không quản lý." }, "huy")).toEqual({
      variant: "error",
      title: "Lỗi khác",
      description: "Không quản lý.",
    });

    const group = listWarningGroups("huy").find((g) => g.label === "Lưu ý bảo toàn khóa")!;
    expect(group.items[0].text).toBe("Nên xem lại khóa.");
    setWarningGroupEnabled(group.key, false, "huy");
    expect(filterWarningToast(generic, "huy")).toBeNull();
    expect(listWarningGroups("huy")).toHaveLength(1);
    expect(listWarningGroups("huy")[0].enabled).toBe(false);

    setWarningGroupEnabled(group.key, true, "huy");
    expect(filterWarningToast(generic, "huy")).toEqual(generic);
  });

  it("quản lý từng dòng của 'Cảnh báo (N)' và cảnh báo thường có nhiều phần", () => {
    const clientWarnings = {
      variant: "warning" as const,
      title: "Cảnh báo (2)",
      description: [
        "Leg A6API-1: stream_error có bước retry: có nguy cơ trả trùng nội dung.",
        "Leg FAN-3: một cảnh báo khác.",
      ].join(" · "),
    };
    expect(filterWarningToast(clientWarnings, "huy")?.title).toBe("Cảnh báo (2)");
    const retry = listWarningGroups("huy").find((g) => g.label === RETRY_GROUP)!;
    const a6 = retry.items.find((item) => item.text.startsWith("Leg A6API-1:"))!;
    setWarningItemEnabled(a6.key, false, "huy");
    const reduced = filterWarningToast(clientWarnings, "huy");
    expect(reduced?.title).toBe("Cảnh báo (1)");
    expect(reduced?.description).toBe("Leg FAN-3: một cảnh báo khác.");

    const multiGeneric = {
      variant: "warning" as const,
      title: "Lưu ý bảo toàn khóa",
      description: "Nên xem lại khóa. · Nên sao lưu khóa.",
    };
    filterWarningToast(multiGeneric, "qa");
    const genericGroup = listWarningGroups("qa")[0];
    expect(genericGroup.items).toHaveLength(2);
    setWarningItemEnabled(genericGroup.items[0].key, false, "qa");
    const genericReduced = filterWarningToast(multiGeneric, "qa");
    expect(genericReduced?.title).toBe("Lưu ý bảo toàn khóa");
    expect(genericReduced?.description).toBe("Nên sao lưu khóa.");
  });

  it("bật/tắt tất cả áp dụng cho user hiện hành, lưu localStorage và chịu được dữ liệu hỏng", () => {
    filterWarningToast(CONFIG_TOAST);
    setAllWarningsEnabled(false);
    expect(filterWarningToast(CONFIG_TOAST)).toBeNull();
    expect(listWarningGroups().every((g) => g.disabledCount === g.items.length)).toBe(true);
    expect(localStorage.getItem(`nh_u_huy::${WARNING_PREFS_STORAGE_KEY}`)).toBeNull();
    expect(localStorage.getItem(WARNING_PREFS_STORAGE_KEY)).toContain("disabledGroups");

    setActiveUserId("huy");
    filterWarningToast(CONFIG_TOAST);
    setAllWarningsEnabled(false, "huy");
    expect(localStorage.getItem(`nh_u_huy::${WARNING_PREFS_STORAGE_KEY}`)).toContain("disabledGroups");
    // "Tất cả" vẫn giữ tuỳ chọn riêng của mình, không bị ghi đè bởi user "huy".
    expect(localStorage.getItem(WARNING_PREFS_STORAGE_KEY)).toContain("stream_error");
    setAllWarningsEnabled(true, "huy");
    expect(filterWarningToast(CONFIG_TOAST, "huy")?.title).toBe("Cảnh báo cấu hình (3)");

    localStorage.setItem("nh_u_qa::" + WARNING_PREFS_STORAGE_KEY, "{not-json");
    expect(listWarningGroups("qa")).toEqual([]);
  });
});
