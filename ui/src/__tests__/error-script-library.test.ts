import { afterEach, expect, it } from "vitest";
import { errorScriptLibrary, getNewLegErrorScript } from "../lib/error-script-library";
import { PRESET_SCRIPTS } from "../components/studio/error-script-dialog";
import { setActiveUserId } from "../lib/ui-state";
afterEach(() => localStorage.clear());
it("persists named scripts, rejects duplicates, and isolates the default by user", () => {
  localStorage.clear();
  setActiveUserId("alice");
  errorScriptLibrary.save("Riêng", "fail_fast", PRESET_SCRIPTS.fail_fast);
  expect(errorScriptLibrary.list()[0].name).toBe("Riêng");
  expect(() => errorScriptLibrary.save("riêng", "standard", PRESET_SCRIPTS.standard)).toThrow();
  errorScriptLibrary.setDefault("fail_fast", PRESET_SCRIPTS.fail_fast);
  expect(getNewLegErrorScript().error_script_preset).toBe("fail_fast");
  const copy = getNewLegErrorScript(); copy.error_script["5xx"] = [];
  expect(getNewLegErrorScript().error_script["5xx"]).not.toEqual([]);
  setActiveUserId("bob");
  expect(errorScriptLibrary.list()).toEqual([]);
  expect(getNewLegErrorScript().error_script_preset).toBe("standard");
});

it("deletes a saved script for the active user only and keeps the independent default snapshot", () => {
  setActiveUserId("alice");
  errorScriptLibrary.save("Giữ lại", "standard", PRESET_SCRIPTS.standard);
  errorScriptLibrary.save("Tạm", "fail_fast", PRESET_SCRIPTS.fail_fast);
  errorScriptLibrary.setDefault("fail_fast", PRESET_SCRIPTS.fail_fast);

  errorScriptLibrary.remove("  tạm  ");

  expect(errorScriptLibrary.list().map((entry) => entry.name)).toEqual(["Giữ lại"]);
  expect(getNewLegErrorScript().error_script_preset).toBe("fail_fast");
  expect(errorScriptLibrary.list()[0]!.script).not.toHaveProperty("auto_lock_keys", false);
  expect(() => errorScriptLibrary.remove("Tạm")).toThrow("Không tìm thấy kịch bản để xóa.");
  expect(() => errorScriptLibrary.remove("   ")).toThrow("Tên kịch bản cần xóa không hợp lệ.");
});
