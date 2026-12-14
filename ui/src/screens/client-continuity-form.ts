export type Mode = "inherit" | "enabled" | "disabled";
export interface Summary {
  mode: Mode;
  effective_enabled: boolean | null;
  runtime_synced?: boolean | null;
}

// Defaults for a fresh override, never taken from the inherited runtime profile.
const defaults = {
  client_idle_timeout_s: null as number | null,
  first_content_deadline_s: 600,
  transport_margin_s: 15,
  independent_provider_reserve_s: 0,
  heartbeat_s: 0,
  header_deadline_s: 600,
  hard_deadline_s: 3600,
  idle_s: 600,
  max_dispatches: 24,
};
export type Field = keyof typeof defaults;
export type Delivery = { mode: "direct" | "buffered"; provider_ids?: string[] };
type Policy = Partial<typeof defaults> & { stream?: Delivery };
export type Receipt = { client_id: string; revision: string; mode: Mode; configured_policy: Policy };
export interface Limits {
  mode: Delivery["mode"];
  source: string;
  first_s: number | null;
  max_dispatches: number;
  provider_cap_s: number | null;
  leg_cap_s: number | null;
  attempt_cap_s: number | null;
  max_bytes: number | null;
  user_inactive: "stop" | "error_script";
}
type Route = { provider_id: string; leg_id: string | null };

// A rollback belongs to one tab and one exact revision. Storage may be disabled.
const temporaryReceipts = new Map<string, Receipt>();
function rollbackFor(data: Profile): Receipt | undefined {
  const key = `nh:continuity:undo:${data.client_id}`;
  let receipt = data.rollback ?? temporaryReceipts.get(key);
  try {
    if (!receipt) receipt = JSON.parse(sessionStorage.getItem(key) ?? "null");
  } catch { return; }
  if (receipt?.client_id !== data.client_id || receipt.revision !== data.revision) {
    temporaryReceipts.delete(key);
    return;
  }
  if (data.rollback) {
    try {
      sessionStorage.setItem(key, JSON.stringify(receipt));
      temporaryReceipts.delete(key);
    } catch { temporaryReceipts.set(key, receipt); }
  }
  return receipt;
}

const keys = Object.keys(defaults) as Field[];
export interface Profile extends Summary {
  client_id: string;
  revision: string;
  runtime_synced: boolean | null;
  effective_revision: string | null;
  policy_source: "client" | "env_client" | "env_default" | "system" | null;
  configured_policy: Policy;
  effective_policy: (typeof defaults & { stream?: Delivery }) | null;
  catalog_revision: number;
  effective_streams: (Route & Limits)[] | null;
  stream_preview?: (Route & { before: Limits; after: Limits })[];
  decision?: "convert" | "keep_admin" | "keep_legacy" | "already_migrated";
  retained_rules?: string[];
  rollback?: Receipt;
  persisted?: boolean;
  validation_warnings: string[];
  derived_deadlines: {
    primary_s: number; reserve_s: number; margin_s: number; first_s: number;
    header_s: number; idle_s: number; hard_s: number;
  } | null;
}

export function summaryLabel(summary?: Summary): string {
  if (!summary) return "Xem cấu hình";
  if (summary.runtime_synced === false || summary.effective_enabled === null) return "Chưa đồng bộ";
  if (summary.mode === "inherit") return summary.effective_enabled ? "Kế thừa · Bật" : "Kế thừa · Tắt";
  return summary.effective_enabled ? "Đang bật" : "Đã tắt";
}

export const preset300 = {
  client_idle_timeout_s: 300,
  first_content_deadline_s: 285,
  transport_margin_s: 15,
  independent_provider_reserve_s: 75,
  heartbeat_s: 0,
};

export class ContinuityForm {
  mode: Mode;
  values: Record<Field, string>;
  heartbeat: boolean;
  delivery: Delivery["mode"] | "legacy";
  scoped: boolean;
  retireLegacy = false;
  providers: Set<string>;
  action?: { migrate_stream: true } | { restore: Receipt };
  readonly undo?: Receipt;
  preset = false;
  touched = new Set<Field>();

  constructor(readonly saved: Profile) {
    this.mode = saved.mode;
    this.undo = rollbackFor(saved);
    const stream = saved.configured_policy.stream;
    this.delivery = stream?.mode ?? (saved.mode === "enabled" ? "legacy" : "direct");
    this.providers = new Set(stream?.provider_ids);
    this.scoped = this.providers.size > 0;
    this.values = Object.fromEntries(keys.map(key => [key, String(saved.configured_policy[key] ?? defaults[key] ?? "")])) as Record<Field, string>;
    this.heartbeat = Number(this.values.heartbeat_s) > 0;
  }

  applyPreset() {
    this.preset = true;
    this.mode = "enabled";
    this.heartbeat = false;
    for (const [key, value] of Object.entries(preset300)) this.values[key as Field] = String(value);
  }

  get payload() {
    const configured_policy: Policy = {};
    if (this.mode === "disabled" && (this.saved.mode !== "disabled" || this.retireLegacy || this.saved.configured_policy.stream)) {
      configured_policy.stream = { mode: "direct" };
    }
    if (this.mode === "enabled") {
      if (this.delivery !== "legacy") {
        configured_policy.stream = { mode: this.delivery };
        if (this.delivery === "buffered" && this.scoped) configured_policy.stream.provider_ids = [...this.providers];
      }
      for (const key of keys) {
        const raw = this.values[key].trim();
        const value = key === "heartbeat_s" && !this.heartbeat ? 0 : Number(raw.replace(",", "."));
        if (key === "client_idle_timeout_s" && !raw) {
          if (key in this.saved.configured_policy) configured_policy[key] = null;
          continue;
        }
        // Keep sparse overrides sparse, including explicit zeroes in the saved policy and preset.
        if (value !== defaults[key] || key in this.saved.configured_policy || (this.preset && key in preset300)) {
          configured_policy[key] = value;
        }
      }
    }
    return { mode: this.mode, configured_policy, revision: this.saved.revision };
  }

  get dirty() {
    if (this.action || this.mode !== this.saved.mode) return true;
    if (this.mode !== "enabled") return this.retireLegacy;
    const policy = this.payload.configured_policy;
    const stream = this.saved.configured_policy.stream;
    if (policy.stream?.mode !== stream?.mode || this.scopeMissing) return true;
    if (policy.stream?.mode === "buffered") {
      const ids = stream?.provider_ids ?? [];
      const selected = policy.stream.provider_ids ?? [];
      if (ids.length !== selected.length || ids.some(id => !selected.includes(id))) return true;
    }
    return Object.keys(this.errors).length > 0 || keys.some(key => (policy[key] ?? null) !== (this.saved.configured_policy[key] ?? null));
  }

  get scopeMissing() {
    return this.mode === "enabled" && this.delivery === "buffered" && this.scoped && !this.providers.size;
  }

  get proposal() {
    return this.action ? { ...this.action, revision: this.saved.revision } : this.payload;
  }

  get errors() {
    const errors: Partial<Record<Field, string>> = {};
    if (this.mode !== "enabled") return errors;
    const p = { ...defaults, ...this.payload.configured_policy };
    for (const key of keys) {
      if (key === "heartbeat_s" && !this.heartbeat) continue;
      const value = p[key];
      if (value === null) continue;
      const zero = key === "transport_margin_s" || key === "independent_provider_reserve_s";
      if (!/^(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?$/.test(this.values[key].trim())) {
        errors[key] = "Nhập một số hợp lệ.";
      } else if (key === "max_dispatches") {
        if (!Number.isInteger(value) || value < 1 || value > 24) errors[key] = "Nhập số nguyên từ 1 đến 24.";
      } else if (value > 86400 || (!zero && value === 0)) {
        errors[key] = zero ? "Nhập từ 0 đến 86.400 giây." : "Nhập số lớn hơn 0 và tối đa 86.400 giây.";
      }
    }
    if (Object.keys(errors).length) return errors;
    if (p.client_idle_timeout_s !== null && p.transport_margin_s >= p.client_idle_timeout_s) {
      errors.transport_margin_s = "Đệm phải ngắn hơn thời gian chờ của client.";
    } else {
      // Reject impossible intervals early. Only the server supplies the displayed timeline.
      const first = Math.min(p.first_content_deadline_s, p.hard_deadline_s,
        p.client_idle_timeout_s === null ? Infinity : p.client_idle_timeout_s - p.transport_margin_s);
      if (p.independent_provider_reserve_s >= first) {
        errors.independent_provider_reserve_s = `Dự phòng phải ngắn hơn ${first} giây.`;
      }
      const limit = Math.min(first, p.header_deadline_s);
      if (p.heartbeat_s >= limit) errors.heartbeat_s = `Chu kỳ phải ngắn hơn ${limit} giây.`;
    }
    return errors;
  }
}
