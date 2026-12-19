import { html, nothing } from "lit";
import type { NhDialog } from "../components/common/dialog";
import { applyDraftOpWithState, type ClientRoutePolicies, type ClientRoutePolicy } from "../lib/draft-store";
import { pushToast } from "../lib/toast-bus";
import { formatHookHour, timeWindowsToWire, validateTimeWindows, type TimeWindowDraft } from "./screen-studio-time-lock";

const REQUEST_TYPES = ["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"] as const;
type RequestType = (typeof REQUEST_TYPES)[number];
type WindowForm = TimeWindowDraft & { mode: "allow" | "block" };
interface RuleForm { template: string; aliases: string; priority: string; enabled: boolean; windows: WindowForm[] }
interface EditorOptions {
  id: string; name: string; version: number;
  templates: Array<{ id: string; name: string }>;
  assignments: Record<string, string | null>;
  policies: ClientRoutePolicies;
}

// Own the dialog contents so list/SSE refreshes cannot reset an in-progress edit.
export class RoutePolicyEditor {
  private dialog!: NhDialog;
  private options!: EditorOptions;
  private type: RequestType = "TEXT_TOOL";
  private forms: Partial<Record<RequestType, RuleForm[]>> = {};
  private dirty = new Set<RequestType>();
  private error = "";
  private saving = false;
  private sequence = 0;

  constructor(private host: HTMLElement) {}

  dispose() { this.sequence++; }

  async open(options: EditorOptions) {
    if (this.saving) return;
    const sequence = ++this.sequence;
    this.options = structuredClone(options);
    this.type = "TEXT_TOOL";
    this.forms = {};
    this.dirty.clear();
    this.error = "";
    for (const type of REQUEST_TYPES) {
      this.forms[type] = (options.policies[options.id]?.[type] ?? []).map(rule => ({
        template: rule.template_id, aliases: (rule.model_aliases ?? []).join("\n"),
        priority: String(rule.priority ?? 0), enabled: rule.enabled !== false,
        windows: (rule.time_windows ?? []).map(window => ({
          start: formatHookHour(window.start_hour), end: formatHookHour(window.end_hour),
          tz_offset: String(window.tz_offset ?? 7), mode: window.mode === "block" ? "block" : "allow",
        })),
      }));
    }
    this.dialog = this.host.querySelector<NhDialog>("#cli-route-policy-dlg")!;
    this.render();
    await this.dialog.updateComplete;
    if (sequence === this.sequence && this.host.isConnected) this.dialog.show();
  }

  private get rules() { return this.forms[this.type] ?? []; }

  private edit(update: () => void) {
    if (this.saving) return;
    update();
    this.dirty.add(this.type);
    this.error = "";
    this.render();
  }

  private wire(rules: RuleForm[]): ClientRoutePolicy[] {
    return rules.map(rule => ({
      template_id: rule.template,
      model_aliases: rule.aliases.split(/[,\n]/).map(alias => alias.trim()).filter(Boolean),
      priority: Number(rule.priority), enabled: rule.enabled,
      time_windows: timeWindowsToWire(rule.windows).map((window, index) => ({ ...window, mode: rule.windows[index]!.mode })),
    }));
  }

  private validate(type: RequestType): string {
    const rules = this.forms[type] ?? [];
    if (rules.length && !this.options.assignments[type]) return `${type}: cần gán dây mặc định trước khi thêm quy tắc.`;
    const aliases = new Set<string>();
    for (const [index, rule] of rules.entries()) {
      const prefix = `${type}, quy tắc ${index + 1}: `;
      if (!this.options.templates.some(template => template.id === rule.template)) return prefix + "chọn dây đích còn tồn tại.";
      if (!rule.priority.trim() || !Number.isSafeInteger(Number(rule.priority)) || Number(rule.priority) < 0) {
        return prefix + "độ ưu tiên phải là số nguyên từ 0 trở lên.";
      }
      const values = this.wire([rule])[0]!.model_aliases;
      if (!values.length && !rule.windows.length) return prefix + "nhập ít nhất một alias hoặc khung giờ.";
      for (const alias of values) {
        const key = alias.toLowerCase();
        if (aliases.has(key)) return prefix + `alias bị trùng: ${alias}.`;
        aliases.add(key);
      }
      const invalid = validateTimeWindows(rule.windows).flatMap(errors => Object.values(errors));
      if (invalid.length) return prefix + invalid[0];
    }
    return "";
  }

  private save = async () => {
    if (this.saving) return;
    for (const type of this.dirty) {
      this.error = this.validate(type);
      if (this.error) { this.type = type; await this.showError(); return; }
    }
    const sequence = this.sequence;
    this.saving = true;
    this.render();
    try {
      for (const type of [...this.dirty]) {
        const policies = this.wire(this.forms[type] ?? []);
        await applyDraftOpWithState("set_route_policy", { client_id: this.options.id, request_type: type, policies }, (state, result) => {
          const all = state.client_route_policies ??= structuredClone(this.options.policies);
          const slots = all[this.options.id] ??= {};
          const normalized = Array.isArray(result.policies) ? result.policies as ClientRoutePolicy[] : policies;
          if (normalized.length) slots[type] = normalized;
          else delete slots[type];
          if (!Object.keys(slots).length) delete all[this.options.id];
          return state;
        }, this.options.version);
        this.dirty.delete(type);
      }
      if (sequence !== this.sequence) return;
      this.dialog.close();
      pushToast({ variant: "info", title: `Đã lưu điều phối của ${this.options.name} vào bản nháp`,
        description: "Nhấn Áp dụng ở Clients để Router sử dụng các quy tắc mới." });
    } catch (error) {
      if (sequence === this.sequence) this.error = error instanceof Error ? error.message : String(error);
    } finally {
      this.saving = false;
    }
    if (sequence === this.sequence) await this.showError();
  };

  private async showError() {
    this.render();
    await this.dialog.updateComplete;
    this.dialog.querySelector<HTMLElement>('[role="alert"]')?.focus();
  }

  private renderRule(rule: RuleForm, index: number) {
    return html`<fieldset class="nh-stack" style="min-inline-size:0;margin:0;">
      <legend>Quy tắc ${index + 1}</legend>
      <nh-select label="Dây đích" required .value=${rule.template} ?disabled=${this.saving}
        .options=${this.options.templates.map(template => ({ value: template.id, label: template.name }))}
        @nh-change=${(event: CustomEvent<{ value: string }>) => this.edit(() => { rule.template = event.detail.value; })}></nh-select>
      <nh-form-field name="route-aliases" label="Model aliases" kind="textarea" monospace .value=${rule.aliases} ?disabled=${this.saving}
        hint="Mỗi dòng hoặc dấu phẩy là một alias. Giữ khoảng trắng bên trong tên; khớp không phân biệt hoa/thường."
        @nh-input=${(event: CustomEvent<{ value: string }>) => this.edit(() => { rule.aliases = event.detail.value; })}></nh-form-field>
      <nh-form-field name="route-priority" label="Độ ưu tiên" type="number" .value=${rule.priority}
        ?disabled=${this.saving} hint="Số lớn được xét trước. Cùng ưu tiên giữ thứ tự quy tắc."
        @nh-input=${(event: CustomEvent<{ value: string }>) => this.edit(() => { rule.priority = event.detail.value; })}></nh-form-field>
      <nh-form-field name="route-enabled" label="Bật quy tắc" kind="switch" .checked=${rule.enabled} ?disabled=${this.saving}
        @nh-change=${(event: CustomEvent<{ checked: boolean }>) => this.edit(() => { rule.enabled = event.detail.checked; })}></nh-form-field>
      ${rule.windows.map((window, windowIndex) => html`<fieldset class="nh-stack" style="min-inline-size:0;margin:0;">
        <legend>Khung giờ ${windowIndex + 1}</legend>
        <nh-select label="Chế độ khung giờ" .value=${window.mode} ?disabled=${this.saving}
          .options=${[{ value: "allow", label: "Allow — chọn dây đích" }, { value: "block", label: "Block — bỏ qua quy tắc" }]}
          @nh-change=${(event: CustomEvent<{ value: string }>) => this.edit(() => { window.mode = event.detail.value === "block" ? "block" : "allow"; })}></nh-select>
        ${(["start", "end", "tz_offset"] as const).map(key => html`<nh-form-field name=${`route-${index}-${windowIndex}-${key}`}
          data-route-hour=${key} label=${key === "start" ? "Bắt đầu (HH:MM)" : key === "end" ? "Kết thúc (HH:MM)" : "Độ lệch UTC"}
          .value=${window[key]} required monospace ?disabled=${this.saving}
          hint=${key === "tz_offset" ? "Từ -12 đến +14; mặc định UTC+7." : "Giờ địa phương; hỗ trợ qua nửa đêm, 24:00 là cuối ngày."}
          @nh-input=${(event: CustomEvent<{ value: string }>) => this.edit(() => { window[key] = event.detail.value; })}></nh-form-field>`)}
        <nh-button size="sm" variant="secondary-danger" label=${`Xóa khung giờ ${windowIndex + 1}`} ?disabled=${this.saving}
          @nh-click=${() => this.edit(() => { rule.windows.splice(windowIndex, 1); })}></nh-button>
      </fieldset>`)}
      <nh-button size="sm" variant="secondary" label="Thêm khung giờ" ?disabled=${this.saving}
        @nh-click=${() => this.edit(() => { rule.windows.push({ start: "09:00", end: "17:00", tz_offset: "7", mode: "allow" }); })}></nh-button>
      <nh-button size="sm" variant="secondary-danger" label=${`Xóa quy tắc ${index + 1}`} ?disabled=${this.saving}
        @nh-click=${() => this.edit(() => { this.rules.splice(index, 1); })}></nh-button>
    </fieldset>`;
  }

  private render() {
    const defaultId = this.options.assignments[this.type];
    const defaultName = this.options.templates.find(template => template.id === defaultId)?.name || defaultId;
    this.dialog.heading = `Điều phối — ${this.options.name}`;
    this.dialog.closedby = this.saving ? "none" : "closerequest";
    this.dialog.body = html`<form id="cli-route-policy-form" class="nh-stack" aria-label="Điều phối dây của Client" novalidate
      @submit=${(event: SubmitEvent) => { event.preventDefault(); void this.save(); }}>
      <nh-select label="Loại request" name="route-request-type" .value=${this.type} ?disabled=${this.saving}
        .options=${REQUEST_TYPES.map(value => ({ value, label: value }))}
        @nh-change=${(event: CustomEvent<{ value: RequestType }>) => {
          if (!this.saving && REQUEST_TYPES.includes(event.detail.value)) { this.type = event.detail.value; this.error = ""; this.render(); }
        }}></nh-select>
      <p class="nh-kpi-sub">Dây mặc định: <strong>${defaultName || "Chưa gán"}</strong>.
        Alias được xét trước lịch và không bị giới hạn bởi khung giờ. Nếu không có quy tắc khớp, Router dùng dây mặc định.
        Khung giờ lặp hằng ngày theo độ lệch UTC đã nhập.</p>
      ${this.rules.length ? this.rules.map((rule, index) => this.renderRule(rule, index))
        : html`<p>Chưa có quy tắc cho ${this.type}.</p>`}
      ${!defaultId ? html`<nh-note-box variant="warning" message="Gán dây mặc định cho loại request này trước khi thêm quy tắc. Vẫn có thể xóa quy tắc đã lưu."></nh-note-box>` : nothing}
      <nh-button size="sm" variant="secondary" label="Thêm quy tắc" ?disabled=${this.saving || !defaultId}
        @nh-click=${() => this.edit(() => this.rules.push({ template: this.options.templates[0]?.id ?? "", aliases: "",
          priority: "0", enabled: true, windows: [] }))}></nh-button>
      ${this.error ? html`<div role="alert" tabindex="-1"><nh-note-box variant="error" .message=${this.error}></nh-note-box></div>` : nothing}
    </form>`;
    this.dialog.footer = html`
      <nh-button variant="secondary" label="Hủy" ?disabled=${this.saving} @nh-click=${() => this.dialog.close()}></nh-button>
      <nh-button variant="primary" type="submit" label="Lưu vào bản nháp" ?loading=${this.saving} ?disabled=${this.saving}
        @nh-click=${() => this.dialog.querySelector<HTMLFormElement>("form")?.requestSubmit()}></nh-button>`;
  }
}
