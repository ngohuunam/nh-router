import { html } from "lit";
import type { ChainHookItem, ChainTimeWindow } from "../lib/draft-store";

export interface TimeWindowDraft { start: string; end: string; tz_offset: string }
export interface TimeLockFormDraft {
  mode: "allow" | "block";
  time_windows: TimeWindowDraft[];
  time_touched: string[];
}
type WindowErrors = Partial<Record<keyof TimeWindowDraft, string>>;

export function defaultTimeWindows(): ChainTimeWindow[] {
  return [{ start_hour: 9, end_hour: 11, tz_offset: 7 }, { start_hour: 13, end_hour: 17, tz_offset: 7 }];
}

export function formatHookHour(hour: number): string {
  const minutes = Math.round(hour * 60);
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

function parseHour(value: string, end = false): number {
  if (end && value === "24:00") return 24;
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(value)) return NaN;
  const [hours, minutes] = value.split(":").map(Number);
  return hours! + minutes! / 60;
}

export function timeLockToForm(item: ChainHookItem): TimeLockFormDraft {
  return {
    mode: item.mode === "block" ? "block" : "allow",
    time_windows: (item.time_windows ?? defaultTimeWindows()).map((w) => ({
      start: formatHookHour(w.start_hour), end: formatHookHour(w.end_hour), tz_offset: String(w.tz_offset),
    })),
    time_touched: [],
  };
}

export function validateTimeWindows(windows: TimeWindowDraft[]): WindowErrors[] {
  return windows.map((w) => {
    const errors: WindowErrors = {};
    const start = parseHour(w.start);
    const end = parseHour(w.end, true);
    if (!Number.isFinite(start)) errors.start = "Nhập giờ bắt đầu theo HH:MM (00:00–23:59).";
    if (!Number.isFinite(end)) errors.end = "Nhập giờ kết thúc theo HH:MM (00:00–24:00).";
    else if (start === end) errors.end = "Giờ kết thúc phải khác giờ bắt đầu.";
    const offset = Number(w.tz_offset);
    if (!w.tz_offset.trim() || !Number.isFinite(offset) || offset < -12 || offset > 14) {
      errors.tz_offset = "Độ lệch UTC phải là số từ -12 đến +14 (vd: 7 hoặc 5.5).";
    }
    return errors;
  });
}

export function timeWindowsToWire(windows: TimeWindowDraft[]): ChainTimeWindow[] {
  return windows.map((w) => ({ start_hour: parseHour(w.start), end_hour: parseHour(w.end, true), tz_offset: Number(w.tz_offset) }));
}

export function summarizeTimeLock(item: ChainHookItem): string {
  const ranges = (item.time_windows ?? []).map((w) =>
    `${formatHookHour(w.start_hour)}–${formatHookHour(w.end_hour)} UTC${w.tz_offset >= 0 ? "+" : ""}${w.tz_offset}`);
  return `${item.mode === "block" ? "Block" : "Allow"} · ${ranges.join("; ")}`;
}

export function renderTimeLockFields(opts: {
  draft: TimeLockFormDraft;
  busy: boolean;
  onChange: (patch: Partial<TimeLockFormDraft>) => void;
}) {
  const { draft, onChange } = opts;
  const errors = validateTimeWindows(draft.time_windows);
  const touch = (key: string) => onChange({ time_touched: [...new Set([...draft.time_touched, key])] });
  const change = (index: number, key: keyof TimeWindowDraft, value: string) => onChange({
    time_windows: draft.time_windows.map((w, i) => i === index ? { ...w, [key]: value } : w),
    // Clear errors while the user corrects this row; validate again on blur or save.
    time_touched: draft.time_touched.filter((t) => !t.startsWith(`${index}.`)),
  });
  return html`
    <nh-select label="Chế độ khóa thời gian"
      .options=${[{ value: "allow", label: "Allow — cho phép trong khoảng giờ" }, { value: "block", label: "Block — chặn trong khoảng giờ" }]}
      .value=${draft.mode}
      ?disabled=${opts.busy}
      @nh-change=${(e: CustomEvent<{ value: string }>) => onChange({ mode: e.detail.value === "block" ? "block" : "allow" })}
    ></nh-select>
    <p class="nh-kpi-sub" style="margin:0;">${draft.mode === "block"
      ? "Trong bất kỳ khoảng giờ nào: chặn. Ngoài các khoảng giờ: cho phép."
      : "Trong bất kỳ khoảng giờ nào: cho phép. Ngoài các khoảng giờ: chặn."}
      Các khoảng giờ hợp lại (OR); tính cả giờ bắt đầu, không tính giờ kết thúc. Cho phép qua nửa đêm (vd: 22:00–00:00).
    </p>
    ${draft.time_windows.map((window, index) => html`
      <fieldset class="nh-stack nh-inspector-bounds" style="margin:0;min-inline-size:0;" data-time-window=${index}>
        <legend>Khoảng giờ ${index + 1}</legend>
        ${(["start", "end", "tz_offset"] as const).map((key) => {
          const label = key === "start" ? `Bắt đầu ${index + 1} (HH:MM)`
            : key === "end" ? `Kết thúc ${index + 1} (HH:MM)` : `Độ lệch UTC ${index + 1}`;
          const error = draft.time_touched.includes(`${index}.${key}`) ? errors[index]?.[key] || "" : "";
          return html`<nh-form-field
            label=${label} required monospace
            ?disabled=${opts.busy}
            hint=${key === "tz_offset" ? "Mặc định UTC+7 · nhập 7; hỗ trợ -12 đến +14." : key === "end" ? "24:00 là cuối ngày; 00:00 dùng cho khoảng qua nửa đêm." : "Giờ địa phương theo độ lệch UTC bên dưới."}
            pattern=${key === "start" ? "([01][0-9]|2[0-3]):[0-5][0-9]" : key === "end" ? "(([01][0-9]|2[0-3]):[0-5][0-9]|24:00)" : "[+-]?([0-9]+([.][0-9]+)?|[.][0-9]+)"}
            .value=${window[key]}
            error=${error}
            data-time-field=${key}
            @focusout=${() => touch(`${index}.${key}`)}
            @nh-input=${(e: CustomEvent<{ value: string }>) => change(index, key, e.detail.value)}
          ></nh-form-field>`;
        })}
        <nh-button size="sm" variant="secondary-danger" label=${`Xóa khoảng giờ ${index + 1}`}
          ?disabled=${opts.busy || draft.time_windows.length <= 1}
          @nh-click=${() => {
            if (draft.time_windows.length > 1) onChange({ time_windows: draft.time_windows.filter((_, i) => i !== index), time_touched: [] });
          }}
        ></nh-button>
      </fieldset>`)}
    <nh-button size="sm" variant="secondary" label="Thêm khoảng giờ" ?disabled=${opts.busy}
      @nh-click=${() => onChange({
        time_windows: [...draft.time_windows, { start: "09:00", end: "11:00", tz_offset: "7" }], time_touched: [],
      })}
    ></nh-button>
  `;
}
