import type { NhToastInput } from "../components/common/toast";
import type { NhTableSortDirection } from "../components/common/table";
import type { NhChartPoint } from "../components/dashboard/chart";
import type { NhTurnChildRequest } from "../components/logs/turn-row";
import type { ErrorPresetKey, NhErrorScriptMap } from "../components/studio/error-script-dialog";

export interface ShowcaseItem {
  id: string;
  group: "common" | "studio" | "providers" | "logs" | "clients" | "app";
  section: string;
  name: string;
  tag: string;
  status: "DESIGNED" | "SPECIFIED" | "IMPLEMENTED" | "TESTED" | "APPROVED";
}

export interface DemoTemplateRow {
  id: string;
  template: string;
  client: string;
  type: string;
  status: string;
  statusVariant: "success" | "warning" | "neutral" | "error";
  turns: number;
  cost: string;
}

export interface DemoInteractiveRow {
  id: string;
  selected: boolean;
  name: string;
  chainLabel: string;
  chainVariant: "chain-text" | "chain-vision" | "chain-image";
  statusLabel: string;
  statusVariant: "success" | "warning" | "error" | "neutral";
  cooldownSeconds: number;
  gate: "allow" | "block";
  enabled: boolean;
  weight: string;
  testing: boolean;
  assignedTpl: string;
  tags: string[];
  token: string;
  docsUrl: string;
}

export interface ShowcaseCtx {
  simLoading: boolean;
  cooldownDemo: number;
  segPeriod: string;
  segTextGate: string;
  segImageGate: string;
  tableSortKey: string;
  tableSortDir: NhTableSortDirection;
  interactiveRows: DemoInteractiveRow[];
  interactiveSortKey: string;
  interactiveSortDir: NhTableSortDirection;
  eventLog: string;
  dialogGuardMessage: string;
  filterQuery: string;
  filterChip: string;
  selectVal: string;
  scriptDlgOpen: boolean;
  scriptPreset: ErrorPresetKey;
  scriptMap: NhErrorScriptMap;
  paletteOpen: boolean;
  tagsDemo: string[];
  pageDemo: number;
  pageSizeDemo: number;
  turnExpanded: boolean;
  assignReqVal: string;
  assignOptVal: string;
  chartMode: "requests" | "tokens";
  setLog: (msg: string) => void;
  pushToast: (t: NhToastInput) => void;
  showDialog: (id: string) => void;
  closeDialog: (id: string, ret?: string) => void;
  updateState: (patch: Partial<ShowcaseCtx>) => void;
}

export const REGISTRY: ShowcaseItem[] = [
  { id: "button", group: "common", section: "§A", name: "Button", tag: "<nh-button>", status: "APPROVED" },
  { id: "badge", group: "common", section: "§B", name: "Badge", tag: "<nh-badge>", status: "APPROVED" },
  { id: "form-field", group: "common", section: "§C", name: "Form Field", tag: "<nh-form-field>", status: "APPROVED" },
  { id: "segmented", group: "common", section: "§D", name: "Segmented", tag: "<nh-segmented>", status: "APPROVED" },
  { id: "table", group: "common", section: "§E", name: "Table", tag: "<nh-table>", status: "APPROVED" },
  { id: "toast", group: "common", section: "§F", name: "Toast", tag: "<nh-toast>", status: "APPROVED" },
  { id: "empty-state", group: "common", section: "§G", name: "Empty State", tag: "<nh-empty-state>", status: "APPROVED" },
  { id: "dialog", group: "common", section: "§H", name: "Dialog", tag: "<nh-dialog>", status: "APPROVED" },
  { id: "popover", group: "common", section: "§J", name: "Popover", tag: "<nh-popover>", status: "APPROVED" },
  { id: "collapsible", group: "common", section: "§K", name: "Collapsible", tag: "<nh-collapsible>", status: "APPROVED" },
  { id: "loading", group: "common", section: "§L", name: "Loading", tag: "<nh-loading>", status: "APPROVED" },
  { id: "process-bar", group: "common", section: "§N", name: "Process Bar", tag: "<nh-process-bar>", status: "APPROVED" },
  { id: "note-box", group: "common", section: "§AA", name: "Note Box", tag: "<nh-note-box>", status: "APPROVED" },
  { id: "select", group: "common", section: "§AC", name: "Select", tag: "<nh-select>", status: "APPROVED" },
  { id: "quick-filter", group: "common", section: "§AE", name: "Quick Filter", tag: "<nh-quick-filter>", status: "APPROVED" },
  { id: "leg-card", group: "studio", section: "§O", name: "Leg Card", tag: "<nh-leg-card>", status: "APPROVED" },
  { id: "error-script-dialog", group: "studio", section: "§P", name: "Error Script", tag: "<nh-error-script-dialog>", status: "APPROVED" },
  { id: "external-link", group: "providers", section: "§Q", name: "External Link", tag: "<nh-external-link>", status: "APPROVED" },
  { id: "masked-secret", group: "providers", section: "§R", name: "Masked Secret", tag: "<nh-masked-secret>", status: "APPROVED" },
  { id: "danger-zone", group: "providers", section: "§S", name: "Danger Zone", tag: "<nh-danger-zone>", status: "APPROVED" },
  { id: "quota-bar", group: "providers", section: "§T", name: "Quota Bar", tag: "<nh-quota-bar>", status: "APPROVED" },
  { id: "oauth-row", group: "providers", section: "§U", name: "OAuth Row", tag: "<nh-oauth-row>", status: "APPROVED" },
  { id: "path-cell", group: "logs", section: "§V", name: "Path Cell", tag: "<nh-path-cell>", status: "APPROVED" },
  { id: "turn-row", group: "logs", section: "§W", name: "Turn Row", tag: "<nh-turn-row>", status: "APPROVED" },
  { id: "attempt-list", group: "logs", section: "§X", name: "Attempt List", tag: "<nh-attempt-list>", status: "APPROVED" },
  { id: "tag-chip", group: "logs", section: "§Y", name: "Tag Chip", tag: "<nh-tag-chip>", status: "APPROVED" },
  { id: "pagination", group: "logs", section: "§AD", name: "Pagination", tag: "<nh-pagination>", status: "APPROVED" },
  { id: "assign-cell", group: "clients", section: "§Z", name: "Assign Cell", tag: "<nh-assign-cell>", status: "APPROVED" },
  { id: "command-palette", group: "app", section: "§AB", name: "Command Palette", tag: "<nh-command-palette>", status: "APPROVED" },
  { id: "chart", group: "app", section: "§AF", name: "Chart", tag: "<nh-chart>", status: "APPROVED" },
];

export const DEMO_TABLE_ROWS: DemoTemplateRow[] = [
  { id: "t1", template: "Chuẩn", client: "Claude Code", type: "TEXT + TOOL", status: "Đang chạy", statusVariant: "success", turns: 12480, cost: "312.400đ" },
  { id: "t2", template: "Tiết kiệm", client: "Cursor", type: "VISION", status: "Cooldown", statusVariant: "warning", turns: 8214, cost: "198.750đ" },
  { id: "t3", template: "Dự phòng", client: "Cline", type: "TEXT + TOOL", status: "Đã tắt", statusVariant: "neutral", turns: 1036, cost: "24.900đ" },
];

export const DEMO_COMPACT_ROWS: DemoTemplateRow[] = [
  { id: "c1", template: "Chuẩn", client: "Claude Code", type: "TEXT", status: "Đang chạy", statusVariant: "success", turns: 12480, cost: "312.400đ" },
  { id: "c2", template: "Tiết kiệm", client: "Cursor", type: "VISION", status: "Lỗi 5xx", statusVariant: "error", turns: 8214, cost: "198.750đ" },
];

export const INITIAL_INTERACTIVE_ROWS: DemoInteractiveRow[] = [
  { id: "r1", selected: true, name: "Claude Sonnet 4", chainLabel: "TEXT", chainVariant: "chain-text", statusLabel: "Đang chạy", statusVariant: "success", cooldownSeconds: 0, gate: "allow", enabled: true, weight: "70", testing: false, assignedTpl: "tpl-std", tags: ["prod"], token: "nhc_demo_token_r1", docsUrl: "https://console.anthropic.com" },
  { id: "r2", selected: false, name: "GPT-4o Vision", chainLabel: "VISION", chainVariant: "chain-vision", statusLabel: "Cooldown", statusVariant: "warning", cooldownSeconds: 45, gate: "allow", enabled: true, weight: "20", testing: false, assignedTpl: "tpl-fast", tags: ["vision"], token: "nhc_demo_token_r2", docsUrl: "https://platform.openai.com" },
  { id: "r3", selected: false, name: "Flux Pro", chainLabel: "IMAGE", chainVariant: "chain-image", statusLabel: "Lỗi 5xx", statusVariant: "error", cooldownSeconds: 0, gate: "block", enabled: false, weight: "0", testing: false, assignedTpl: "tpl-std", tags: ["backup", "5xx"], token: "nhc_demo_token_r3", docsUrl: "https://bfl.ml" },
  { id: "r4", selected: false, name: "Local Ollama", chainLabel: "TEXT", chainVariant: "chain-text", statusLabel: "Đã tắt", statusVariant: "neutral", cooldownSeconds: 0, gate: "allow", enabled: false, weight: "10", testing: false, assignedTpl: "tpl-fast", tags: ["local"], token: "nhc_demo_token_r4", docsUrl: "https://ollama.com" },
];

export const DEMO_TURN_CHILDREN: NhTurnChildRequest[] = Array.from({ length: 13 }, (_, idx) => ({
  id: `req-${idx + 1}`,
  timeText: `10:12:${String(idx + 1).padStart(2, "0")}`,
  requestType: idx % 4 === 0 ? "VISION" : "TEXT_TOOL",
  modelId: idx % 2 === 0 ? "claude-sonnet-4" : "gpt-4o",
  pathHops: idx === 2 ? [{ legId: "A-1", status: "error" }, { legId: "B-1", status: "ok" }] : [{ legId: "A-1", status: "ok" }],
  latencyMs: 240 + idx * 35,
  totalTokens: 1200 + idx * 140,
  cachePct: idx % 3 === 0 ? 64 : 18,
  status: idx === 2 ? "recovered" : "ok",
}));

export const DEMO_CHART_SERIES: NhChartPoint[] = [
  { label: "09:00", requests: 42, errors: 1, cachePct: 38, p50Ms: 165, p95Ms: 390, inputTok: 12000, outputTok: 4200, cacheReadTok: 5800 },
  { label: "10:00", requests: 88, errors: 2, cachePct: 44, p50Ms: 185, p95Ms: 440, inputTok: 28000, outputTok: 9100, cacheReadTok: 14200 },
  { label: "11:00", requests: 124, errors: 5, cachePct: 51, p50Ms: 210, p95Ms: 560, inputTok: 39000, outputTok: 12500, cacheReadTok: 21000 },
  { label: "12:00", requests: 65, errors: 0, cachePct: 58, p50Ms: 145, p95Ms: 310, inputTok: 19500, outputTok: 6400, cacheReadTok: 11800 },
  { label: "13:00", requests: 110, errors: 3, cachePct: 62, p50Ms: 175, p95Ms: 420, inputTok: 34000, outputTok: 10900, cacheReadTok: 22400 },
];
