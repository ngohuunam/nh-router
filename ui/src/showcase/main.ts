import "../styles/tokens.css";
import "./showcase.css";
import { LitElement, html } from "lit";
import { customElement, state } from "lit/decorators.js";
import "../components/common/button";

interface ShowcaseItem {
  id: string;
  section: string;
  name: string;
  tag: string;
  status: "DESIGNED" | "SPECIFIED" | "IMPLEMENTED" | "TESTED" | "APPROVED";
}

const REGISTRY: ShowcaseItem[] = [
  { id: "button", section: "§A", name: "Button", tag: "<nh-button>", status: "APPROVED" },
];

const checkIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>`;
const trashIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`;
const undoIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11"/></svg>`;
const plusIcon = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/><path d="M12 5v14"/></svg>`;

@customElement("nh-showcase")
export class NhShowcase extends LitElement {
  @state() private activeId = "button";
  @state() private theme: "light" | "dark" = "light";
  @state() private viewport: "desktop" | "mobile" = "desktop";
  @state() private simLoading = false;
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
              ${this.activeId === "button" ? this.renderButtonStage() : html`<p>Chưa có preview.</p>`}
            </section>
          </main>
        </div>
      </div>
    `;
  }
}
