import { PRESET_SCRIPTS, cloneErrorScript, validateErrorScriptMap, type ErrorPresetKey, type NhErrorScriptMap } from "../components/studio/error-script-dialog";
import { getUserStorageKey } from "./ui-state";

type Entry = { name: string; preset: ErrorPresetKey; script: NhErrorScriptMap };
type Library = { entries: Entry[]; defaultScript?: Omit<Entry, "name"> };
const KEY = "nh_error_script_library_v1";
function read(): Library {
  const raw = JSON.parse(localStorage.getItem(getUserStorageKey(KEY)) || '{"entries":[]}');
  if (!raw || !Array.isArray(raw.entries)) throw new Error("Dữ liệu thư viện kịch bản không hợp lệ.");
  return raw;
}
function checked(preset: ErrorPresetKey, script: NhErrorScriptMap) {
  const copy = cloneErrorScript(script);
  if (!["standard", "persistent", "fail_fast", "custom"].includes(preset)
    || validateErrorScriptMap(copy, true).errors.length) throw new Error("Kịch bản không hợp lệ.");
  return { preset, script: copy };
}
export const errorScriptLibrary = {
  list(): Entry[] { return read().entries.map(e => ({ name: e.name, ...checked(e.preset, e.script) })); },
  save(name: string, preset: ErrorPresetKey, script: NhErrorScriptMap): void {
    name = name.trim();
    if (!name || name.length > 80) throw new Error("Tên kịch bản cần từ 1 đến 80 ký tự.");
    const data = read();
    if (data.entries.some(e => e.name.toLocaleLowerCase() === name.toLocaleLowerCase()))
      throw new Error("Tên kịch bản đã tồn tại. Hãy chọn tên khác.");
    if (data.entries.length >= 100) throw new Error("Đã đạt giới hạn 100 kịch bản.");
    data.entries.push({ name, ...checked(preset, script) });
    localStorage.setItem(getUserStorageKey(KEY), JSON.stringify(data));
  },
  setDefault(preset: ErrorPresetKey, script: NhErrorScriptMap): void {
    const data = read();
    data.defaultScript = checked(preset, script);
    localStorage.setItem(getUserStorageKey(KEY), JSON.stringify(data));
  },
  remove(name: string): void {
    const wanted = name.trim();
    if (!wanted) throw new Error("Tên kịch bản cần xóa không hợp lệ.");
    const data = read();
    const key = wanted.toLocaleLowerCase();
    if (!data.entries.some(e => e.name.toLocaleLowerCase() === key))
      throw new Error("Không tìm thấy kịch bản để xóa.");
    // Default is an independent snapshot, not a pointer by name: keep it until the user changes it.
    data.entries = data.entries.filter(e => e.name.toLocaleLowerCase() !== key);
    localStorage.setItem(getUserStorageKey(KEY), JSON.stringify(data));
  },
};
export function getNewLegErrorScript(): { error_script_preset: ErrorPresetKey; error_script: NhErrorScriptMap } {
  const fallback = { preset: "standard" as const, script: PRESET_SCRIPTS.standard };
  let value: Omit<Entry, "name"> = fallback;
  try { const saved = read().defaultScript; if (saved) value = checked(saved.preset, saved.script); }
  catch { /* Corrupt/unavailable browser storage must not prevent leg creation. */ }
  return { error_script_preset: value.preset, error_script: cloneErrorScript(value.script) };
}
