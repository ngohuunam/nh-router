import "../styles/tokens.css";
import "../styles/animation.css";
import "./showcase.css";
import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import "../components/common/button";
import "../components/common/badge";
import "../components/common/form-field";
import "../components/common/segmented";
import type { NhSegmentedOption } from "../components/common/segmented";
import "../components/common/table";
import type { NhTableColumn, NhTableSortDirection } from "../components/common/table";
import "../components/common/toast";
import type { NhToast, NhToastInput } from "../components/common/toast";
import "../components/common/empty-state";

interface ShowcaseItem {
  id: string;
  section: string;
  name: string;
  tag: string;
  status: "DESIGNED" | "SPECIFIED" | "IMPLEMENTED" | "TESTED" | "APPROVED";
}

const REGISTRY: ShowcaseItem[] = [
  { id: "button", section: "§A", name: "Button", tag: "<nh-button>", status: "APPROVED" },
  { id: "badge", section: "§B", name: "Badge", tag: "<nh-badge>", status: "APPROVED" },
  { id: "form-field", section: "§C", name: "Form Field", tag: "<nh-form-field>", status: "APPROVED" },
  { id: "segmented", section: "§D", name: "Segmented", tag: "<nh-segmented>", status: "APPROVED" },
  { id: "table", section: "§E", name: "Table", tag: "<nh-table>", status: "APPROVED" },
  { id: "toast", section: "§F", name: "Toast", tag: "<nh-toast>", status: "APPROVED" },
  { id: "empty-state", section: "§G", name: "Empty State", tag: "<nh-empty-state>", status: "APPROVED" },
];

interface DemoTemplateRow {
  id: string;
  template: string;
  client: string;
  type: string;
  status: string;
  statusVariant: "success" | "warning" | "neutral" | "error";
  turns: number;
  cost: string;
}

const DEMO_TABLE_ROWS: DemoTemplateRow[] = [
  { id: "t1", template: "Chuẩn", client: "Claude Code", type: "TEXT + TOOL", status: "Đang chạy", statusVariant: "success", turns: 12480, cost: "312.400đ" },
  { id: "t2", template: "Tiết kiệm", client: "Cursor", type: "VISION", status: "Cooldown", statusVariant: "warning", turns: 8214, cost: "198.750đ" },
  { id: "t3", template: "Dự phòng", client: "Cline", type: "TEXT + TOOL", status: "Đã tắt", statusVariant: "neutral", turns: 1036, cost: "24.900đ" },
];

const DEMO_COMPACT_ROWS: DemoTemplateRow[] = [
  { id: "c1", template: "Chuẩn", client: "Claude Code", type: "TEXT", status: "Đang chạy", statusVariant: "success", turns: 12480, cost: "312.400đ" },
  { id: "c2", template: "Tiết kiệm", client: "Cursor", type: "VISION", status: "Lỗi 5xx", statusVariant: "error", turns: 8214, cost: "198.750đ" },
];

interface DemoInteractiveRow {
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
}

interface DemoEmptyRow {
  id: string;
  name: string;
  sub: string;
}

const INITIAL_INTERACTIVE_ROWS: DemoInteractiveRow[] = [
  {
    id: "r1",
    selected: true,
    name: "Claude Sonnet 4",
    chainLabel: "TEXT",
    chainVariant: "chain-text",
    statusLabel: "Đang chạy",
    statusVariant: "success",
    cooldownSeconds: 0,
    gate: "allow",
    enabled: true,
    weight: "70",
    testing: false,
  },
  {
    id: "r2",
    selected: false,
    name: "GPT-4o Vision",
    chainLabel: "VISION",
    chainVariant: "chain-vision",
    statusLabel: "Cooldown",
    statusVariant: "warning",
    cooldownSeconds: 45,
    gate: "allow",
    enabled: true,
    weight: "20",
    testing: false,
  },
  {
    id: "r3",
    selected: false,
    name: "Flux Pro",
    chainLabel: "IMAGE",
    chainVariant: "chain-image",
    statusLabel: "Lỗi 5xx",
    statusVariant: "error",
    cooldownSeconds: 0,
    gate: "block",
    enabled: false,
    weight: "0",
    testing: false,
  },
  {
    id: "r4",
    selected: false,
    name: "Local Ollama",
    chainLabel: "TEXT",
    chainVariant: "chain-text",
    statusLabel: "Đã tắt",
    statusVariant: "neutral",
    cooldownSeconds: 0,
    gate: "allow",
    enabled: false,
    weight: "10",
    testing: false,
  },
];

const PERIOD_OPTIONS: NhSegmentedOption[] = [
  { value: "1h", label: "1H" },
  { value: "24h", label: "24H" },
  { value: "7d", label: "7D" },
  { value: "30d", label: "30D" },
];

const checkIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>`;
const trashIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`;
const undoIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11"/></svg>`;
const plusIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/><path d="M12 5v14"/></svg>`;
const circlePlusIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 8v8"/><path d="M8 12h8"/></svg>`;
const searchIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`;
const alertIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>`;
const xCircleIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/></svg>`;
const databaseIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/></svg>`;
const botIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/></svg>`;

@customElement("nh-showcase")
export class NhShowcase extends LitElement {
  @state() private activeId = "button";
  @state() private theme: "light" | "dark" = "light";
  @state() private viewport: "desktop" | "mobile" = "desktop";
  @state() private simLoading = false;
  @state() private cooldownDemo = 42;
  @state() private segPeriod = "24h";
  @state() private segTextGate = "allow";
  @state() private segImageGate = "block";
  @state() private tableSortKey = "turns";
  @state() private tableSortDir: NhTableSortDirection = "desc";
  @state() private interactiveRows: DemoInteractiveRow[] = INITIAL_INTERACTIVE_ROWS.map((r) => ({ ...r }));
  @state() private interactiveSortKey = "name";
  @state() private interactiveSortDir: NhTableSortDirection = "asc";
  @state() private eventLog = "Chưa có sự kiện nào — bấm nút bất kỳ để kiểm tra.";

  protected createRenderRoot() {
    return this;
  }

  private setTheme(next: "light" | "dark") {
    this.theme = next;
    document.documentElement.setAttribute("data-theme", next);
  }

  private logClick(name: string) {
    const time = new Date().toLocaleTimeString("vi-VN");
    this.eventLog = `[${time}] nh-click từ "${name}"`;
  }

  private renderButtonStage() {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">BIẾN THỂ — trạng thái mặc định</h3>
        <div class="sc-row">
          <div class="sc-item">
            <nh-button variant="primary" .icon=${checkIcon} label="Commit" @nh-click=${() => this.logClick("Primary")}></nh-button>
            <span class="sc-caption">Primary</span>
          </div>
          <div class="sc-item">
            <nh-button variant="secondary" label="Hủy bỏ" @nh-click=${() => this.logClick("Secondary")}></nh-button>
            <span class="sc-caption">Secondary</span>
          </div>
          <div class="sc-item">
            <nh-button variant="ghost" label="Xem diff" @nh-click=${() => this.logClick("Ghost")}></nh-button>
            <span class="sc-caption">Ghost</span>
          </div>
          <div class="sc-item">
            <nh-button variant="danger" .icon=${trashIcon} label="Xóa template" @nh-click=${() => this.logClick("Danger")}></nh-button>
            <span class="sc-caption">Danger</span>
          </div>
          <div class="sc-item">
            <nh-button variant="secondary-danger" .icon=${undoIcon} label="Hoàn tác" @nh-click=${() => this.logClick("Secondary-danger")}></nh-button>
            <span class="sc-caption">Secondary-danger</span>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">TRẠNG THÁI — lấy Primary làm mẫu</h3>
        <div class="sc-row">
          <div class="sc-item">
            <nh-button variant="primary" .icon=${checkIcon} label="Commit" @nh-click=${() => this.logClick("Default")}></nh-button>
            <span class="sc-caption">Default</span>
          </div>
          <div class="sc-item sc-sim-hover">
            <nh-button variant="primary" .icon=${checkIcon} label="Commit" @nh-click=${() => this.logClick("Hover")}></nh-button>
            <span class="sc-caption">Hover — đậm 1 nấc</span>
          </div>
          <div class="sc-item sc-sim-active">
            <nh-button variant="primary" .icon=${checkIcon} label="Commit" @nh-click=${() => this.logClick("Active")}></nh-button>
            <span class="sc-caption">Active — nhấn</span>
          </div>
          <div class="sc-item sc-sim-focus">
            <nh-button variant="primary" .icon=${checkIcon} label="Commit" @nh-click=${() => this.logClick("Focus")}></nh-button>
            <span class="sc-caption">Focus (vòng 3px, mờ 25%)</span>
          </div>
          <div class="sc-item">
            <nh-button variant="primary" .icon=${checkIcon} label="Commit" disabled @nh-click=${() => this.logClick("Disabled")}></nh-button>
            <span class="sc-caption">Disabled</span>
          </div>
          <div class="sc-item">
            <nh-button variant="primary" label="Đang lưu..." loading @nh-click=${() => this.logClick("Loading static")}></nh-button>
            <span class="sc-caption">Loading</span>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">BẢN NHỎ — 28px, chữ 12/600 & Icon-only</h3>
        <div class="sc-row">
          <nh-button variant="primary" size="sm" label="Lưu" @nh-click=${() => this.logClick("Lưu sm")}></nh-button>
          <nh-button variant="secondary" size="sm" label="Hủy" @nh-click=${() => this.logClick("Hủy sm")}></nh-button>
          <nh-button variant="ghost" size="sm" label="Chi tiết" @nh-click=${() => this.logClick("Chi tiết sm")}></nh-button>
          <nh-button variant="secondary" .icon=${plusIcon} icon-only aria-label="Thêm nhanh" @nh-click=${() => this.logClick("Icon-only md")}></nh-button>
          <nh-button variant="ghost" size="sm" .icon=${trashIcon} icon-only aria-label="Xóa nhanh" @nh-click=${() => this.logClick("Icon-only sm")}></nh-button>
          <nh-button
            variant="primary"
            size="sm"
            label=${this.simLoading ? "Đang lưu..." : "Thử Loading tương tác"}
            ?loading=${this.simLoading}
            @nh-click=${() => {
              this.simLoading = true;
              this.logClick("Loading start");
              setTimeout(() => {
                this.simLoading = false;
              }, 1200);
            }}
          ></nh-button>
        </div>
        <div class="sc-log">${this.eventLog}</div>
      </div>


      <div class="sc-section">
        <h3 class="sc-section-title">QUY TẮC</h3>
        <ul class="sc-rules">
          <li>Mỗi màn hình chỉ có MỘT nút Primary.</li>
          <li>Hành động phá hủy (Danger) phải qua dialog xác nhận (mục H) — nút Danger không tự thực thi ngay.</li>
          <li>Secondary-danger dành cho hành động rút lại/nặng ký nhưng không phá hủy (vd Hoàn tác commit).</li>
          <li>Không dùng emoji làm icon trong bản thật — icon Lucide 16px, nét 2px (aria-hidden="true").</li>
          <li>Disabled: nền --border (#e2e8f0), chữ mờ (--muted), con trỏ mặc định, không phát event. Loading: dùng aria-disabled="true" giữ focus.</li>
        </ul>
      </div>
    `;
  }

  private renderBadgeStage() {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">HỌ MÀU NGỮ NGHĨA — chấm/icon + chữ (pill 22px)</h3>
        <div class="sc-row">
          <div class="sc-item">
            <nh-badge variant="success" dot label="Active"></nh-badge>
            <span class="sc-caption">Success</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="error" .icon=${xCircleIcon} label="Lỗi 5xx"></nh-badge>
            <span class="sc-caption">Error</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="warning" .icon=${alertIcon} label="Ví sắp cạn"></nh-badge>
            <span class="sc-caption">Warning</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="cache" .icon=${databaseIcon} label="Cache 48%"></nh-badge>
            <span class="sc-caption">Cache</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="info" .icon=${botIcon} label="Agent commit"></nh-badge>
            <span class="sc-caption">Info</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="neutral" dot label="Đã tắt"></nh-badge>
            <span class="sc-caption">Neutral</span>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">LOẠI DÂY (UI-SPEC §4) &amp; KÍCH THƯỚC</h3>
        <div class="sc-row">
          <div class="sc-item">
            <nh-badge variant="chain-text" label="TEXT + TOOL"></nh-badge>
            <span class="sc-caption">chain-text</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="chain-vision" label="VISION"></nh-badge>
            <span class="sc-caption">chain-vision</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="chain-image" label="SINH ẢNH"></nh-badge>
            <span class="sc-caption">chain-image</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="chain-video" label="SINH VIDEO"></nh-badge>
            <span class="sc-caption">chain-video</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="success" size="sm" dot label="Active (sm 20px)"></nh-badge>
            <span class="sc-caption">Bảng (sm)</span>
          </div>
          <div class="sc-item">
            <nh-badge variant="error" size="xs" label="bắt buộc"></nh-badge>
            <span class="sc-caption">Pill bắt buộc (xs)</span>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">ĐẾM NGƯỢC COOLDOWN — tự cập nhật theo giây, hết giờ về Active</h3>
        <div class="sc-row">
          <nh-badge
            cooldown-seconds=${this.cooldownDemo}
            @nh-cooldown-end=${(e: CustomEvent<{ previousSeconds: number }>) => {
              const time = new Date().toLocaleTimeString("vi-VN");
              this.eventLog = `[${time}] nh-cooldown-end (từ ${e.detail.previousSeconds}s -> Active)`;
            }}
          ></nh-badge>
          <nh-button
            variant="secondary"
            size="sm"
            label="Thử đếm ngược 4s"
            @nh-click=${() => {
              this.cooldownDemo = 0;
              queueMicrotask(() => {
                this.cooldownDemo = 4;
              });
            }}
          ></nh-button>
          <nh-button
            variant="ghost"
            size="sm"
            label="Đặt lại 42s"
            @nh-click=${() => {
              this.cooldownDemo = 0;
              queueMicrotask(() => {
                this.cooldownDemo = 42;
              });
            }}
          ></nh-button>
        </div>
        <div class="sc-log">${this.eventLog}</div>
      </div>


      <div class="sc-section">
        <h3 class="sc-section-title">QUY TẮC</h3>
        <ul class="sc-rules">
          <li>Trạng thái luôn là chấm/icon (aria-hidden="true") + chữ — không bao giờ chỉ dùng màu.</li>
          <li>Mọi cặp màu nền/chữ đạt tương phản ≥ 4,5:1 ở cả Light &amp; Dark; Forced Colors Mode có viền CanvasText.</li>
          <li>Badge đếm ngược dùng font-variant-numeric: tabular-nums để tránh giật chiều rộng khi đổi số giây.</li>
        </ul>
      </div>
    `;
  }

  private renderFormFieldStage() {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">Ô NHẬP DỮ LIỆU — cao 36px (touch 44px), nhãn 12/600 trên, gợi ý 11px dưới</h3>
        <div class="sc-grid-2">
          <nh-form-field
            label="Tên leg"
            value="A-1"
            monospace
            hint="Mã ngắn hiển thị trên canvas"
            @nh-input=${(e: CustomEvent<{ value: string }>) => {
              this.eventLog = `[nh-input] Tên leg = "${e.detail.value}"`;
            }}
          ></nh-form-field>
          <nh-form-field
            label="Max context (token)"
            type="number"
            value="200000"
            hint="Ngưỡng lọc cổng max_context"
          ></nh-form-field>
          <nh-form-field
            label="Base URL (lỗi từ server)"
            type="url"
            monospace
            value="api.provider-a"
            error="Thiếu https:// — URL phải bắt đầu bằng https://"
          ></nh-form-field>
          <nh-form-field
            label="Template cho TEXT_TOOL"
            required
            required-badge
            placeholder="Nhập tên template..."
            hint="Thử bấm vào ô rồi rời ra (blur) khi để trống để xem :user-invalid"
          ></nh-form-field>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">TEXTAREA, SWITCH &amp; CHECKBOX</h3>
        <div class="sc-grid-2">
          <nh-form-field
            kind="textarea"
            label="Mô tả chuỗi"
            rows="3"
            placeholder="Nhập ghi chú vận hành..."
          ></nh-form-field>
          <div style="display:flex;flex-direction:column;gap:8px">
            <nh-form-field
              kind="switch"
              label="Bật leg này"
              checked
              @nh-change=${(e: CustomEvent<{ checked: boolean }>) => {
                this.eventLog = `[nh-change] Bật leg = ${e.detail.checked}`;
              }}
            ></nh-form-field>
            <nh-form-field
              kind="switch"
              label="Tạm dừng tự động khi 429"
            ></nh-form-field>
            <nh-form-field
              kind="checkbox"
              label="Ghi log payload tóm tắt"
              checked
              @nh-change=${(e: CustomEvent<{ checked: boolean }>) => {
                this.eventLog = `[nh-change] Ghi log = ${e.detail.checked}`;
              }}
            ></nh-form-field>
          </div>
        </div>
        <div class="sc-log">${this.eventLog}</div>
      </div>


      <div class="sc-section">
        <h3 class="sc-section-title">QUY TẮC</h3>
        <ul class="sc-rules">
          <li>Khởi tạo aria-invalid="false"; chỉ bật aria-invalid="true" và gắn errorId vào aria-describedby khi :user-invalid hoặc có lỗi server.</li>
          <li>Ô nhập slug/URL/Model ID tự tắt autocorrect, autocapitalize, spellcheck.</li>
          <li>Mobile (≤640px): font-size ≥ 16px chống iOS zoom; pointer: coarse: min-block-size 44px.</li>
        </ul>
      </div>
    `;
  }

  private renderSegmentedStage() {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">CỔNG THUỘC TÍNH — Allow / Block (đối lập có/không hint cùng hàng)</h3>
        <div class="sc-grid-2">
          <div class="sc-item">
            <nh-segmented
              variant="allow-block"
              label="Cổng TEXT"
              .value=${this.segTextGate}
              hint="mặc định từ catalog"
              @nh-change=${(e: CustomEvent<{ value: string }>) => {
                this.segTextGate = e.detail.value;
                this.logClick(`Segmented TEXT -> ${e.detail.value}`);
              }}
            ></nh-segmented>
            <span class="sc-caption">Allow (nền đặc #047857 + ✓) + hint</span>
          </div>
          <div class="sc-item">
            <nh-segmented
              variant="allow-block"
              label="Cổng IMAGE"
              .value=${this.segImageGate}
              @nh-change=${(e: CustomEvent<{ value: string }>) => {
                this.segImageGate = e.detail.value;
                this.logClick(`Segmented IMAGE -> ${e.detail.value}`);
              }}
            ></nh-segmented>
            <span class="sc-caption">Block (nền đặc #dc2626 + ✕) không hint</span>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">KHOẢNG THỜI GIAN — Default &amp; Size / Disabled</h3>
        <div class="sc-grid-2">
          <div class="sc-item">
            <nh-segmented
              label="Khoảng thời gian thống kê"
              .options=${PERIOD_OPTIONS}
              .value=${this.segPeriod}
              @nh-change=${(e: CustomEvent<{ value: string }>) => {
                this.segPeriod = e.detail.value;
                this.logClick(`Segmented Period -> ${e.detail.value}`);
              }}
            ></nh-segmented>
            <span class="sc-caption">Default (md: 30px) — đang chọn: ${this.segPeriod}</span>
          </div>
          <div class="sc-item">
            <nh-segmented
              size="sm"
              label="Khoảng thời gian nhỏ"
              .options=${PERIOD_OPTIONS}
              value="7d"
              disabled
            ></nh-segmented>
            <span class="sc-caption">Size sm (26px) + disabled</span>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">SỰ KIỆN TƯƠNG TÁC</h3>
        <div class="sc-event-log">${this.eventLog}</div>
      </div>


      <div class="sc-section">
        <h3 class="sc-section-title">QUY TẮC</h3>
        <ul class="sc-rules">
          <li>role="radiogroup" + role="radio" với aria-checked, roving tabindex và điều hướng phím mũi tên / Home / End.</li>
          <li>Allow/Block luôn dùng nền đặc + ký hiệu ✓ / ✕ (aria-hidden="true") thay vì chỉ dựa vào màu.</li>
          <li>pointer: coarse nâng vùng chạm lên 44px; flex-wrap: wrap tránh tràn ngang trên 390px.</li>
        </ul>
      </div>
    `;
  }

  private renderTableStage() {
    const fullColumns: NhTableColumn<DemoTemplateRow>[] = [
      { key: "template", label: "Template", emphasis: true, rowHeader: true, sortable: true },
      { key: "client", label: "Client" },
      {
        key: "type",
        label: "Loại",
        render: (row) => html`<nh-badge size="xs" variant="neutral" label=${row.type}></nh-badge>`,
      },
      {
        key: "status",
        label: "Trạng thái",
        render: (row) => html`<nh-badge size="xs" variant=${row.statusVariant} dot label=${row.status}></nh-badge>`,
      },
      {
        key: "turns",
        label: "Lượt",
        numeric: true,
        sortable: true,
        render: (row) => row.turns.toLocaleString("vi-VN"),
      },
      { key: "cost", label: "Chi phí", align: "right" },
    ];

    const compactColumns: NhTableColumn<DemoTemplateRow>[] = [
      { key: "template", label: "Template", emphasis: true, rowHeader: true },
      {
        key: "status",
        label: "Trạng thái",
        render: (row) => html`<nh-badge size="xs" variant=${row.statusVariant} dot label=${row.status}></nh-badge>`,
      },
      { key: "cost", label: "Chi phí", align: "right" },
    ];

    const sortedRows = [...DEMO_TABLE_ROWS].sort((a, b) => {
      if (this.tableSortDir === "none") return 0;
      const dir = this.tableSortDir === "asc" ? 1 : -1;
      if (this.tableSortKey === "turns") return (a.turns - b.turns) * dir;
      if (this.tableSortKey === "template") return a.template.localeCompare(b.template, "vi") * dir;
      return 0;
    });

    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">BẢNG CHUẨN — hàng 40px, clickable, sortable, badge xs</h3>
        <nh-table
          caption="Danh sách template định tuyến"
          clickable
          sort-key=${this.tableSortKey}
          sort-direction=${this.tableSortDir}
          .columns=${fullColumns}
          .rows=${sortedRows}
          @nh-row-click=${(e: CustomEvent) => {
            const row = e.detail.row as DemoTemplateRow;
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-row-click: "${row.template}" (${row.client})`;
          }}
          @nh-sort-change=${(e: CustomEvent) => {
            this.tableSortKey = e.detail.key;
            this.tableSortDir = e.detail.direction;
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-sort-change: ${e.detail.key} (${e.detail.direction})`;
          }}
        ></nh-table>
        <div class="sc-log" aria-live="polite">${this.eventLog}</div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">CẶP SO SÁNH NGANG — bản gọn (34px) vs trạng thái rỗng</h3>
        <div class="sc-grid-2">
          <div class="sc-col">
            <nh-table
              caption="Bảng phụ gọn"
              compact
              .columns=${compactColumns}
              .rows=${DEMO_COMPACT_ROWS}
            ></nh-table>
          </div>
          <div class="sc-col">
            <nh-table
              caption="Bảng rỗng"
              compact
              empty-text="Chưa có dữ liệu định tuyến."
              .columns=${compactColumns}
              .rows=${[]}
            ></nh-table>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">TỔ HỢP TƯƠNG TÁC — nh-table chứa đầy đủ component đã APPROVED (§A–§D)</h3>
        <div class="sc-row" style="justify-content: space-between; margin-bottom: 0.75rem;">
          <span class="sc-caption">
            Đã chọn: <strong>${this.interactiveRows.filter((r) => r.selected).length}</strong>/${this.interactiveRows.length} ·
            Đang bật: <strong>${this.interactiveRows.filter((r) => r.enabled).length}</strong>
          </span>
          <nh-button
            size="sm"
            variant="secondary"
            .icon=${undoIcon}
            label="Khôi phục dữ liệu mẫu"
            @nh-click=${() => {
              this.interactiveRows = INITIAL_INTERACTIVE_ROWS.map((r) => ({ ...r }));
              this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Đã khôi phục 4 hàng mẫu.`;
            }}
          ></nh-button>
        </div>
        <nh-table
          caption="Bảng tổ hợp tương tác các component đã APPROVED"
          clickable
          sort-key=${this.interactiveSortKey}
          sort-direction=${this.interactiveSortDir}
          .columns=${[
            {
              key: "selected",
              label: "Chọn",
              width: "52px",
              align: "center",
              render: (row: DemoInteractiveRow) => html`
                <nh-form-field
                  kind="checkbox"
                  label=""
                  .checked=${row.selected}
                  @nh-change=${(e: CustomEvent) => {
                    const checked = Boolean(e.detail.checked);
                    this.interactiveRows = this.interactiveRows.map((r) =>
                      r.id === row.id ? { ...r, selected: checked } : r
                    );
                    this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Checkbox "${row.name}": ${checked ? "đã chọn" : "bỏ chọn"}`;
                  }}
                ></nh-form-field>
              `,
            },
            { key: "name", label: "Route / Leg", emphasis: true, rowHeader: true, sortable: true },
            {
              key: "status",
              label: "Loại & Trạng thái",
              render: (row: DemoInteractiveRow) => html`
                <span style="display: inline-flex; flex-wrap: wrap; gap: 0.375rem; align-items: center;">
                  <nh-badge size="xs" variant=${row.chainVariant} label=${row.chainLabel}></nh-badge>
                  ${row.cooldownSeconds > 0
                    ? html`<nh-badge
                        size="xs"
                        variant="warning"
                        dot
                        cooldown-seconds=${row.cooldownSeconds}
                        label="Cooldown"
                        @nh-cooldown-end=${() => {
                          this.interactiveRows = this.interactiveRows.map((r) =>
                            r.id === row.id
                              ? { ...r, cooldownSeconds: 0, statusVariant: "success", statusLabel: "Đang chạy" }
                              : r
                          );
                        }}
                      ></nh-badge>`
                    : html`<nh-badge
                        size="xs"
                        variant=${row.enabled ? row.statusVariant : "neutral"}
                        dot
                        label=${row.enabled ? row.statusLabel : "Đã tắt"}
                      ></nh-badge>`}
                </span>
              `,
            },
            {
              key: "gate",
              label: "Cổng (Segmented)",
              render: (row: DemoInteractiveRow) => html`
                <nh-segmented
                  variant="allow-block"
                  size="sm"
                  label=${`Cổng ${row.name}`}
                  value=${row.gate}
                  @nh-change=${(e: CustomEvent) => {
                    const nextGate = e.detail.value as "allow" | "block";
                    this.interactiveRows = this.interactiveRows.map((r) =>
                      r.id === row.id ? { ...r, gate: nextGate } : r
                    );
                    this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Segmented "${row.name}": ${nextGate.toUpperCase()}`;
                  }}
                ></nh-segmented>
              `,
            },
            {
              key: "enabled",
              label: "Bật/Tắt (Switch)",
              render: (row: DemoInteractiveRow) => html`
                <nh-form-field
                  kind="switch"
                  label=${row.enabled ? "Bật" : "Tắt"}
                  .checked=${row.enabled}
                  @nh-change=${(e: CustomEvent) => {
                    const nextEnabled = Boolean(e.detail.checked);
                    this.interactiveRows = this.interactiveRows.map((r) =>
                      r.id === row.id ? { ...r, enabled: nextEnabled } : r
                    );
                    this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Switch "${row.name}": ${nextEnabled ? "Bật" : "Tắt"}`;
                  }}
                ></nh-form-field>
              `,
            },
            {
              key: "weight",
              label: "Trọng số (%)",
              width: "100px",
              numeric: true,
              sortable: true,
              render: (row: DemoInteractiveRow) => html`
                <div style="width: 76px;">
                  <nh-form-field
                    kind="input"
                    type="number"
                    monospace
                    value=${row.weight}
                    @nh-input=${(e: CustomEvent) => {
                      const val = String(e.detail.value ?? "");
                      this.interactiveRows = this.interactiveRows.map((r) =>
                        r.id === row.id ? { ...r, weight: val } : r
                      );
                      this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Input trọng số "${row.name}": ${val}%`;
                    }}
                  ></nh-form-field>
                </div>
              `,
            },
            {
              key: "actions",
              label: "Hành động",
              align: "right",
              render: (row: DemoInteractiveRow) => html`
                <span style="display: inline-flex; gap: 0.375rem; align-items: center;">
                  <nh-button
                    size="sm"
                    variant="secondary"
                    ?loading=${row.testing}
                    label=${row.testing ? "Đang test…" : "Test"}
                    @nh-click=${() => {
                      this.interactiveRows = this.interactiveRows.map((r) =>
                        r.id === row.id ? { ...r, testing: true } : r
                      );
                      this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Đang probe "${row.name}"...`;
                      window.setTimeout(() => {
                        this.interactiveRows = this.interactiveRows.map((r) =>
                          r.id === row.id ? { ...r, testing: false } : r
                        );
                        this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Probe "${row.name}" xong (OK).`;
                        this._pushToast({
                          variant: row.statusVariant === "error" || !row.enabled ? "error" : "success",
                          title: row.statusVariant === "error" || !row.enabled ? `Probe "${row.name}" lỗi` : `Probe "${row.name}" thành công`,
                          description: row.statusVariant === "error" || !row.enabled ? "Leg đang tắt hoặc trả lỗi 5xx — toast lỗi không tự tắt." : "Độ trễ ổn định, sẵn sàng định tuyến.",
                        });
                      }, 800);
                    }}
                  ></nh-button>
                  <nh-button
                    size="sm"
                    variant="ghost"
                    icon-only
                    .icon=${trashIcon}
                    aria-label=${`Xóa ${row.name}`}
                    @nh-click=${() => {
                      this.interactiveRows = this.interactiveRows.filter((r) => r.id !== row.id);
                      this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] Đã xóa "${row.name}" khỏi bảng demo.`;
                      this._pushToast({
                        variant: "info",
                        title: `Đã xóa "${row.name}"`,
                        description: "Có thể bấm Khôi phục dữ liệu mẫu để hoàn tác.",
                      });
                    }}
                  ></nh-button>
                </span>
              `,
            },
          ] as NhTableColumn<DemoInteractiveRow>[]}
          .rows=${[...this.interactiveRows].sort((a, b) => {
            if (this.interactiveSortDir === "none") return 0;
            const dir = this.interactiveSortDir === "asc" ? 1 : -1;
            if (this.interactiveSortKey === "weight") return (Number(a.weight) - Number(b.weight)) * dir;
            if (this.interactiveSortKey === "name") return a.name.localeCompare(b.name, "vi") * dir;
            return 0;
          })}
          @nh-row-click=${(e: CustomEvent) => {
            const row = e.detail.row as DemoInteractiveRow;
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-row-click (vùng trống hàng): "${row.name}"`;
          }}
          @nh-sort-change=${(e: CustomEvent) => {
            this.interactiveSortKey = e.detail.key;
            this.interactiveSortDir = e.detail.direction;
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-sort-change (bảng tổ hợp): ${e.detail.key} (${e.detail.direction})`;
          }}
        ></nh-table>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">TRẠNG THÁI RỖNG TRONG Ô BẢNG (§G) — nút hành động không bắn nhầm nh-row-click</h3>
        <nh-table
          caption="Bảng với ô chứa nh-empty-state"
          clickable
          .columns=${[
            { key: "name", label: "Route / Leg", emphasis: true, rowHeader: true },
            {
              key: "sub",
              label: "Gán mẫu con",
              render: () => html`
                <nh-empty-state
                  heading="Chưa có gán mẫu"
                  description="Chọn template cho leg này."
                  action-label="Gán mẫu"
                  @nh-empty-state-action=${() => {
                    this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-empty-state-action (ô bảng): Gán mẫu — không kèm nh-row-click`;
                  }}
                ></nh-empty-state>
              `,
            },
          ] as NhTableColumn<DemoEmptyRow>[]}
          .rows=${[{ id: "es1", name: "Leg phụ A", sub: "" }]}
          @nh-row-click=${(e: CustomEvent) => {
            const row = e.detail.row as DemoEmptyRow;
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-row-click (ô empty-state): "${row.name}"`;
          }}
        ></nh-table>
        <div class="sc-log" aria-live="polite">${this.eventLog}</div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">QUY TẮC</h3>
        <ul class="sc-rules">
          <li>Semantic HTML: &lt;table&gt;, &lt;caption&gt;, &lt;thead&gt;, &lt;th scope="col|row"&gt;, không dùng div giả bảng.</li>
          <li>Cột số căn phải + tabular-nums; cột tên 12px/600; badge trong bảng dùng size="xs" (20px).</li>
          <li>Wrapper .nh-table__scroll (role="region") hỗ trợ cuộn ngang trên mobile 390px không vỡ layout.</li>
        </ul>
      </div>
    `;
  }

  private _pushToast(input: NhToastInput) {
    const toastEl = this.querySelector("#sc-toast") as NhToast | null;
    toastEl?.push(input);
  }

  private renderToastStage() {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">CÁC HỌ TOAST (POPOVER="MANUAL" · TOP LAYER)</h3>
        <div class="sc-row">
          <nh-button
            variant="primary"
            size="sm"
            label="Success (8s)"
            @nh-click=${(e: Event) =>
              this._pushToast({
                variant: "success",
                title: "Đã lưu bản nháp",
                description: "Template Chuẩn áp dụng cho 3 client.",
                triggerEl: e.currentTarget as HTMLElement,
              })}
          ></nh-button>
          <nh-button
            variant="secondary"
            size="sm"
            label="Info (8s)"
            @nh-click=${(e: Event) =>
              this._pushToast({
                variant: "info",
                title: "Đang mô phỏng",
                description: "Mô phỏng chạy trên bản nháp hiện tại.",
                triggerEl: e.currentTarget as HTMLElement,
              })}
          ></nh-button>
          <nh-button
            variant="secondary"
            size="sm"
            label="Warning (8s)"
            @nh-click=${(e: Event) =>
              this._pushToast({
                variant: "warning",
                title: "Quota sắp hết",
                description: "Key FAN đạt 85% hạn mức tháng.",
                triggerEl: e.currentTarget as HTMLElement,
              })}
          ></nh-button>
          <nh-button
            variant="danger"
            size="sm"
            label="Error (không tự tắt)"
            @nh-click=${(e: Event) =>
              this._pushToast({
                variant: "error",
                title: "Không gửi được request",
                description: "Provider FAN trả 502 — chỉ mất khi bấm ✕ hoặc Tắt hết.",
                triggerEl: e.currentTarget as HTMLElement,
              })}
          ></nh-button>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">SO SÁNH ĐỐI LẬP & CHỒNG KHÔNG GIỚI HẠN + MODAL QUEUE</h3>
        <div class="sc-grid-2">
          <div class="sc-card">
            <div class="sc-row">
              <nh-button
                variant="secondary"
                size="sm"
                label="Toast ngắn (chỉ tiêu đề)"
                @nh-click=${(e: Event) =>
                  this._pushToast({
                    variant: "success",
                    title: "Đã sao chép token",
                    triggerEl: e.currentTarget as HTMLElement,
                  })}
              ></nh-button>
              <nh-button
                variant="secondary"
                size="sm"
                label="Toast có nút hành động"
                @nh-click=${(e: Event) =>
                  this._pushToast({
                    variant: "info",
                    title: "Đã xóa rule tạm",
                    description: "Thay đổi chỉ nằm trên bản nháp.",
                    actionLabel: "Hoàn tác",
                    triggerEl: e.currentTarget as HTMLElement,
                  })}
              ></nh-button>
            </div>
          </div>
          <div class="sc-card">
            <div class="sc-row">
              <nh-button
                variant="secondary"
                size="sm"
                label="Bắn 4 toast (không giới hạn)"
                @nh-click=${() => {
                  this._pushToast({ variant: "info", title: "Bước 1: Kiểm tra schema" });
                  this._pushToast({ variant: "warning", title: "Bước 2: Key sắp chạm ngưỡng" });
                  this._pushToast({ variant: "error", title: "Bước 3: Leg 2 trả 502" });
                  this._pushToast({ variant: "success", title: "Bước 4: Đã chuyển sang Leg 3" });
                }}
              ></nh-button>
              <nh-button
                variant="ghost"
                size="sm"
                label="Thử modal <dialog> hoãn toast"
                @nh-click=${() => {
                  const dlg = this.querySelector("#sc-toast-modal") as HTMLDialogElement | null;
                  if (dlg && typeof dlg.showModal === "function") {
                    dlg.showModal();
                    this._pushToast({
                      variant: "success",
                      title: "Toast được hoãn khi modal mở",
                      description: "Vừa xả ra ngay sau khi đóng <dialog>.",
                    });
                  }
                }}
              ></nh-button>
            </div>
          </div>
        </div>
        <dialog id="sc-toast-modal" style="padding: 1.25rem; border-radius: 14px; border: 1px solid var(--border); background: var(--surface); color: var(--text); max-width: 420px;">
          <h4 style="margin: 0 0 0.5rem; font-size: 0.875rem;">Modal đang mở</h4>
          <p style="margin: 0 0 1rem; font-size: 0.75rem; color: var(--muted);">
            Một toast đã được đẩy vào hàng đợi. Đóng dialog này để thấy toast tự động xuất hiện.
          </p>
          <nh-button
            variant="primary"
            size="sm"
            label="Đóng modal"
            @nh-click=${() => {
              const dlg = this.querySelector("#sc-toast-modal") as HTMLDialogElement | null;
              dlg?.close();
            }}
          ></nh-button>
        </dialog>
        <div class="sc-log" aria-live="polite">${this.eventLog}</div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">QUY TẮC</h3>
        <ul class="sc-rules">
          <li>Container dùng <code>popover="manual"</code> trong <code>&lt;div role="region" aria-label="Thông báo"&gt;</code> ở góc phải dưới.</li>
          <li>Toast thành công/thông tin/cảnh báo tự tắt sau 8 giây (tạm dừng khi focus hoặc hover); toast lỗi KHÔNG BAO GIỜ tự tắt.</li>
          <li>Không giới hạn trần toast mặc định (cuộn dọc bên trong nếu vượt chiều cao màn hình); từ 2 toast trở lên hiện nút "Tắt hết". Hoãn toast nền khi đang có modal <code>&lt;dialog&gt;</code> mở.</li>
        </ul>
      </div>
    `;
  }

  private renderEmptyStateStage() {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">CẶP ĐỐI LẬP — có/không ICON (cùng 1 hàng desktop)</h3>
        <div class="sc-grid-2">
          <div class="sc-card">
            <nh-empty-state
              .icon=${circlePlusIcon}
              heading="Chưa có template nào"
              description="Tạo template đầu tiên để bắt đầu định tuyến request cho client."
              action-label="Tạo template"
              @nh-empty-state-action=${() => {
                this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-empty-state-action: Tạo template`;
              }}
            ></nh-empty-state>
          </div>
          <div class="sc-card">
            <nh-empty-state
              heading="Chưa có template nào"
              description="Cùng văn án, không icon — khối thấp hơn, vẫn căn giữa trong card."
            ></nh-empty-state>
          </div>
        </div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">CẶP ĐỐI LẬP — có/không NÚT HÀNH ĐỘNG (mockup Logs)</h3>
        <div class="sc-grid-2">
          <div class="sc-card">
            <nh-empty-state
              .icon=${searchIcon}
              heading="Chưa có log nào trong khoảng này"
              description="Thử nới khoảng thời gian hoặc xóa bộ lọc để xem thêm."
              action-label="Xóa bộ lọc"
              @nh-empty-state-action=${() => {
                this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-empty-state-action: Xóa bộ lọc`;
              }}
            ></nh-empty-state>
          </div>
          <div class="sc-card">
            <nh-empty-state
              heading="Chưa có dữ liệu định tuyến"
              description="Bộ lọc hiện tại không trả kết quả — văn án nêu rõ cách khắc phục, không kèm nút."
            ></nh-empty-state>
          </div>
        </div>
        <div class="sc-log" aria-live="polite">${this.eventLog}</div>
      </div>

      <div class="sc-section">
        <h3 class="sc-section-title">QUY TẮC</h3>
        <ul class="sc-rules">
          <li>Mọi danh sách / bảng rỗng đều có empty state ở giữa ô — icon, tiêu đề, mô tả và nút hành động.</li>
          <li>Văn bản phải nói rõ "chưa có gì + cách tạo"; nút Primary bản nhỏ dẫn thẳng tới thao tác tạo / khắc phục.</li>
          <li><code>role="status"</code>: khi khối xuất hiện sau khi lọc/nạp dữ liệu, screen reader đọc trọn nội dung; icon 32px chỉ trang trí (<code>aria-hidden</code>).</li>
        </ul>
      </div>
    `;
  }

  render() {
    const active = REGISTRY.find((item) => item.id === this.activeId) ?? REGISTRY[0];

    return html`
      <div class="sc-shell">
        <header class="sc-topbar">
          <div class="sc-brand">
            <span>NH Router</span>
            <span class="sc-status-pill sc-status-pill--tested">Component Showcase</span>
          </div>
          <div class="sc-controls">
            <button
              type="button"
              class="sc-ctrl-btn"
              aria-pressed=${String(this.theme === "light")}
              @click=${() => this.setTheme("light")}
            >
              Light
            </button>
            <button
              type="button"
              class="sc-ctrl-btn"
              aria-pressed=${String(this.theme === "dark")}
              @click=${() => this.setTheme("dark")}
            >
              Dark
            </button>
            <button
              type="button"
              class="sc-ctrl-btn"
              aria-pressed=${String(this.viewport === "desktop")}
              @click=${() => (this.viewport = "desktop")}
            >
              Desktop
            </button>
            <button
              type="button"
              class="sc-ctrl-btn"
              aria-pressed=${String(this.viewport === "mobile")}
              @click=${() => (this.viewport = "mobile")}
            >
              Mobile (390px)
            </button>
          </div>
        </header>

        <div class="sc-body">
          <aside class="sc-sidebar" aria-label="Danh sách component">
            <div class="sc-nav-group">
              <div class="sc-nav-title">Common Atoms</div>
              ${REGISTRY.map(
                (item) => html`
                  <button
                    type="button"
                    class="sc-nav-item"
                    aria-current=${item.id === this.activeId ? "page" : "false"}
                    @click=${() => (this.activeId = item.id)}
                  >
                    <span>${item.section} · ${item.name}</span>
                    <span class="sc-status-pill sc-status-pill--${item.status.toLowerCase()}">
                      ${item.status}
                    </span>
                  </button>
                `
              )}
            </div>
          </aside>

          <main class="sc-main">
            <section class="sc-stage sc-stage--${this.viewport}">
              <div class="sc-stage-header">
                <h1 class="sc-stage-title">${active.section} · ${active.name} (${active.tag})</h1>
                <span class="sc-stage-meta">Trạng thái: ${active.status}</span>
              </div>
              ${this.activeId === "button"
                ? this.renderButtonStage()
                : this.activeId === "badge"
                  ? this.renderBadgeStage()
                  : this.activeId === "form-field"
                    ? this.renderFormFieldStage()
                    : this.activeId === "segmented"
                      ? this.renderSegmentedStage()
                      : this.activeId === "table"
                        ? this.renderTableStage()
                        : this.activeId === "toast"
                        ? this.renderToastStage()
                        : this.activeId === "empty-state"
                          ? this.renderEmptyStateStage()
                          : html`<p>Chưa có preview.</p>`}
            </section>
          </main>
        </div>
        <nh-toast
          id="sc-toast"
          @nh-toast-action=${(e: CustomEvent) => {
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-toast-action: ${e.detail.id}`;
          }}
          @nh-toast-dismiss=${(e: CustomEvent) => {
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-toast-dismiss: ${e.detail.id} (${e.detail.reason})`;
          }}
          @nh-toast-clear=${(e: CustomEvent) => {
            this.eventLog = `[${new Date().toLocaleTimeString("vi-VN")}] nh-toast-clear: đã tắt ${e.detail.count} toast`;
          }}
        ></nh-toast>
      </div>
    `;
  }
}
