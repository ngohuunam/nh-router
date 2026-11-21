import "../styles/tokens.css";
import "./showcase.css";
import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import "../components/common/button";
import "../components/common/badge";
import "../components/common/form-field";
import "../components/common/segmented";
import type { NhSegmentedOption } from "../components/common/segmented";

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
                      : html`<p>Chưa có preview.</p>`}
            </section>
          </main>
        </div>
      </div>
    `;
  }
}
