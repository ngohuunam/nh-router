import { html } from "lit";
import "../components/common/button";
import "../components/common/badge";
import "../components/common/form-field";
import "../components/common/segmented";
import type { NhSegmentedOption } from "../components/common/segmented";
import "../components/common/table";
import type { NhTableColumn } from "../components/common/table";
import "../components/common/toast";
import "../components/common/empty-state";
import "../components/common/dialog";
import "../components/common/popover";
import "../components/common/collapsible";
import "../components/common/loading";
import "../components/common/process-bar";
import "../components/common/note-box";
import "../components/common/select";
import "../components/common/quick-filter";
import "../components/clients/assign-cell";
import "../components/logs/tag-chip";
import "../components/providers/masked-secret";
import "../components/providers/external-link";
import { icons } from "../lib/icons";
import {
  DEMO_COMPACT_ROWS,
  DEMO_TABLE_ROWS,
  INITIAL_INTERACTIVE_ROWS,
  type DemoInteractiveRow,
  type DemoTemplateRow,
  type ShowcaseCtx,
} from "./showcase-data";

const PERIOD_OPTIONS: NhSegmentedOption[] = [
  { value: "1h", label: "1H" },
  { value: "24h", label: "24H" },
  { value: "7d", label: "7D" },
  { value: "30d", label: "30D" },
];

export function renderCommonStage(activeId: string, ctx: ShowcaseCtx) {
  if (activeId === "button") return renderButton(ctx);
  if (activeId === "badge") return renderBadge(ctx);
  if (activeId === "form-field") return renderFormField(ctx);
  if (activeId === "segmented") return renderSegmented(ctx);
  if (activeId === "table") return renderTable(ctx);
  if (activeId === "toast") return renderToast(ctx);
  if (activeId === "empty-state") return renderEmptyState(ctx);
  if (activeId === "dialog") return renderDialog(ctx);
  if (activeId === "popover") return renderPopover(ctx);
  if (activeId === "collapsible") return renderCollapsible(ctx);
  if (activeId === "loading") return renderLoading(ctx);
  if (activeId === "process-bar") return renderProcessBar(ctx);
  if (activeId === "note-box") return renderNoteBox();
  if (activeId === "select") return renderSelect(ctx);
  return renderQuickFilter(ctx);
}

function renderButton(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">BIẾN THỂ — trạng thái mặc định</h3>
      <div class="sc-row">
        <div class="sc-item"><nh-button variant="primary" .icon=${icons.check(16)} label="Commit" @nh-click=${() => ctx.setLog('nh-click từ "Primary"')}></nh-button><span class="sc-caption">Primary</span></div>
        <div class="sc-item"><nh-button variant="secondary" label="Hủy bỏ" @nh-click=${() => ctx.setLog('nh-click từ "Secondary"')}></nh-button><span class="sc-caption">Secondary</span></div>
        <div class="sc-item"><nh-button variant="ghost" label="Xem diff" @nh-click=${() => ctx.setLog('nh-click từ "Ghost"')}></nh-button><span class="sc-caption">Ghost</span></div>
        <div class="sc-item"><nh-button variant="danger" .icon=${icons.trash(16)} label="Xóa template" @nh-click=${() => ctx.setLog('nh-click từ "Danger"')}></nh-button><span class="sc-caption">Danger</span></div>
        <div class="sc-item"><nh-button variant="secondary-danger" .icon=${icons.undo(16)} label="Hoàn tác" @nh-click=${() => ctx.setLog('nh-click từ "Secondary-danger"')}></nh-button><span class="sc-caption">Secondary-danger</span></div>
      </div>
    </div>
    <div class="sc-section">
      <h3 class="sc-section-title">BẢN NHỎ &amp; LOADING</h3>
      <div class="sc-row">
        <nh-button variant="primary" size="sm" label="Lưu"></nh-button>
        <nh-button variant="secondary" size="sm" label="Hủy"></nh-button>
        <nh-button variant="secondary" .icon=${icons.plus(16)} icon-only aria-label="Thêm nhanh"></nh-button>
        <nh-button variant="primary" size="sm" label=${ctx.simLoading ? "Đang lưu..." : "Thử Loading"} ?loading=${ctx.simLoading} @nh-click=${() => {
          ctx.updateState({ simLoading: true });
          window.setTimeout(() => ctx.updateState({ simLoading: false }), 1200);
        }}></nh-button>
      </div>
      <div class="sc-log">${ctx.eventLog}</div>
    </div>`;
}

function renderBadge(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">HỌ MÀU NGỮ NGHĨA &amp; LOẠI DÂY</h3>
      <div class="sc-row">
        <nh-badge variant="success" dot label="Active"></nh-badge>
        <nh-badge variant="error" .icon=${icons.xCircle(14)} label="Lỗi 5xx"></nh-badge>
        <nh-badge variant="warning" .icon=${icons.alertTriangle(14)} label="Ví sắp cạn"></nh-badge>
        <nh-badge variant="cache" .icon=${icons.database(14)} label="Cache 48%"></nh-badge>
        <nh-badge variant="info" .icon=${icons.info(14)} label="Agent commit"></nh-badge>
        <nh-badge variant="neutral" dot label="Đã tắt"></nh-badge>
        <nh-badge variant="chain-text" label="TEXT + TOOL"></nh-badge>
        <nh-badge variant="chain-vision" label="VISION"></nh-badge>
        <nh-badge variant="chain-image" label="SINH ẢNH"></nh-badge>
        <nh-badge variant="chain-video" label="SINH VIDEO"></nh-badge>
      </div>
    </div>
    <div class="sc-section">
      <h3 class="sc-section-title">ĐẾM NGƯỢC COOLDOWN</h3>
      <div class="sc-row">
        <nh-badge cooldown-seconds=${ctx.cooldownDemo} @nh-cooldown-end=${() => ctx.setLog("nh-cooldown-end -> Active")}></nh-badge>
        <nh-button variant="secondary" size="sm" label="Đặt 4s" @nh-click=${() => ctx.updateState({ cooldownDemo: 4 })}></nh-button>
      </div>
      <div class="sc-log">${ctx.eventLog}</div>
    </div>`;
}

function renderFormField(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">Ô NHẬP DỮ LIỆU, SWITCH &amp; CHECKBOX</h3>
      <div class="sc-grid-2">
        <nh-form-field label="Tên leg" value="A-1" monospace hint="Mã ngắn trên canvas" @nh-input=${(e: CustomEvent) => ctx.setLog(`nh-input: ${e.detail.value}`)}></nh-form-field>
        <nh-form-field label="Base URL (lỗi)" type="url" monospace value="api.a" error="Thiếu https://"></nh-form-field>
        <nh-form-field kind="textarea" label="Mô tả chuỗi" rows="3" placeholder="Nhập ghi chú..."></nh-form-field>
        <div style="display:flex;flex-direction:column;gap:8px">
          <nh-form-field kind="switch" label="Bật leg này" checked></nh-form-field>
          <nh-form-field kind="checkbox" label="Ghi log tóm tắt" checked></nh-form-field>
        </div>
      </div>
      <div class="sc-log">${ctx.eventLog}</div>
    </div>`;
}

function renderSegmented(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">ALLOW / BLOCK &amp; KHOẢNG THỜI GIAN</h3>
      <div class="sc-grid-2">
        <nh-segmented variant="allow-block" label="Cổng TEXT" .value=${ctx.segTextGate} hint="mặc định catalog" @nh-change=${(e: CustomEvent) => ctx.updateState({ segTextGate: e.detail.value })}></nh-segmented>
        <nh-segmented label="Khoảng thời gian" .options=${PERIOD_OPTIONS} .value=${ctx.segPeriod} @nh-change=${(e: CustomEvent) => ctx.updateState({ segPeriod: e.detail.value })}></nh-segmented>
      </div>
    </div>`;
}

function renderTable(ctx: ShowcaseCtx) {
  const fullColumns: NhTableColumn<DemoTemplateRow>[] = [
    { key: "template", label: "Template", emphasis: true, rowHeader: true, sortable: true },
    { key: "client", label: "Client" },
    { key: "type", label: "Loại", render: (r) => html`<nh-badge size="xs" variant="neutral" label=${r.type}></nh-badge>` },
    { key: "status", label: "Trạng thái", render: (r) => html`<nh-badge size="xs" variant=${r.statusVariant} dot label=${r.status}></nh-badge>` },
    { key: "turns", label: "Lượt", numeric: true, sortable: true, render: (r) => r.turns.toLocaleString("vi-VN") },
    { key: "cost", label: "Chi phí", align: "right" },
  ];
  const compactColumns: NhTableColumn<DemoTemplateRow>[] = [
    { key: "template", label: "Template", emphasis: true, rowHeader: true },
    { key: "status", label: "Trạng thái", render: (r) => html`<nh-badge size="xs" variant=${r.statusVariant} dot label=${r.status}></nh-badge>` },
    { key: "cost", label: "Chi phí", align: "right" },
  ];
  const tplOpts = [{ value: "tpl-std", label: "Chuẩn" }, { value: "tpl-fast", label: "Tiết kiệm" }];

  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">BẢNG CHUẨN &amp; CẶP SO SÁNH RỖNG</h3>
      <nh-table caption="Danh sách template" clickable sort-key=${ctx.tableSortKey} sort-direction=${ctx.tableSortDir} .columns=${fullColumns} .rows=${DEMO_TABLE_ROWS} @nh-row-click=${(e: CustomEvent) => ctx.setLog(`nh-row-click: "${(e.detail.row as DemoTemplateRow).template}"`)}></nh-table>
      <div class="sc-grid-2" style="margin-top:0.75rem;">
        <nh-table caption="Bảng phụ gọn" compact .columns=${compactColumns} .rows=${DEMO_COMPACT_ROWS}></nh-table>
        <nh-table caption="Bảng rỗng" compact empty-text="Chưa có dữ liệu định tuyến." .columns=${compactColumns} .rows=${[]}></nh-table>
      </div>
    </div>
    <div class="sc-section">
      <h3 class="sc-section-title">TỔ HỢP TƯƠNG TÁC — kiểm tra nh-table + nh-popover / nh-assign-cell / nh-tag-chip / nh-masked-secret / nh-external-link</h3>
      <div class="sc-row" style="justify-content:space-between;margin-bottom:0.5rem;">
        <span class="sc-caption">Bấm các control trong ô KHÔNG được bắn nhầm <code>nh-row-click</code>; chỉ bấm vùng trống hàng mới bắn.</span>
        <nh-button size="sm" variant="secondary" label="Khôi phục" @nh-click=${() => ctx.updateState({ interactiveRows: INITIAL_INTERACTIVE_ROWS.map((r) => ({ ...r })) })}></nh-button>
      </div>
      <nh-table
        caption="Bảng tổ hợp tương tác đầy đủ"
        clickable
        .columns=${[
          { key: "name", label: "Client / Leg", emphasis: true, rowHeader: true },
          { key: "assign", label: "Gán (§Z)", render: (r: DemoInteractiveRow) => html`<nh-assign-cell client-id=${r.id} client-name=${r.name} request-type="TEXT_TOOL" .value=${r.assignedTpl} .options=${tplOpts} @nh-assign-change=${(e: CustomEvent) => ctx.setLog(`assign ${r.name} -> ${e.detail.templateId}`)}></nh-assign-cell>` },
          { key: "token", label: "Token (§R)", render: (r: DemoInteractiveRow) => html`<nh-masked-secret kind="token" label=${r.name} value=${r.token}></nh-masked-secret>` },
          { key: "tags", label: "Tags (§Y)", render: (r: DemoInteractiveRow) => html`${r.tags.map((t) => html`<nh-tag-chip mode="chip" label=${t} removable @nh-tag-remove=${() => ctx.setLog(`remove tag ${t}`)}></nh-tag-chip>`)}` },
          { key: "docs", label: "Liên kết (§Q)", render: (r: DemoInteractiveRow) => html`<nh-external-link href=${r.docsUrl} label="Docs"></nh-external-link>` },
          { key: "menu", label: "Menu (§J)", align: "right", render: (r: DemoInteractiveRow) => html`<nh-popover mode="menu" icon-only .triggerIcon=${icons.moreVertical(14)} aria-label=${`Tùy chọn ${r.name}`} .items=${[{ id: "probe", label: "Kiểm tra nhanh" }, { id: "del", label: "Gỡ dòng", danger: true }]} @nh-popover-select=${(e: CustomEvent) => ctx.setLog(`menu ${r.name}: ${e.detail.id}`)}></nh-popover>` },
        ] as NhTableColumn<DemoInteractiveRow>[]}
        .rows=${ctx.interactiveRows}
        @nh-row-click=${(e: CustomEvent) => ctx.setLog(`nh-row-click (vùng trống): ${(e.detail.row as DemoInteractiveRow).name}`)}
      ></nh-table>
      <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
    </div>`;
}

function renderToast(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">CÁC HỌ TOAST</h3>
      <div class="sc-row">
        <nh-button variant="primary" size="sm" label="Success (8s)" @nh-click=${() => ctx.pushToast({ variant: "success", title: "Đã lưu bản nháp" })}></nh-button>
        <nh-button variant="secondary" size="sm" label="Info" @nh-click=${() => ctx.pushToast({ variant: "info", title: "Đang mô phỏng" })}></nh-button>
        <nh-button variant="secondary" size="sm" label="Warning" @nh-click=${() => ctx.pushToast({ variant: "warning", title: "Quota đạt 85%" })}></nh-button>
        <nh-button variant="danger" size="sm" label="Error (ghim)" @nh-click=${() => ctx.pushToast({ variant: "error", title: "Provider trả 502" })}></nh-button>
      </div>
    </div>`;
}

function renderEmptyState(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">ĐỐI LẬP — CÓ ICON VS KHÔNG ICON</h3>
      <div class="sc-grid-2">
        <div class="sc-card"><nh-empty-state .icon=${icons.plus(28)} heading="Chưa có template nào" description="Tạo template đầu tiên để bắt đầu." action-label="Tạo template" @nh-empty-state-action=${() => ctx.setLog("nh-empty-state-action")}></nh-empty-state></div>
        <div class="sc-card"><nh-empty-state heading="Chưa có dữ liệu" description="Bộ lọc hiện tại không trả kết quả."></nh-empty-state></div>
      </div>
      <div class="sc-log">${ctx.eventLog}</div>
    </div>`;
}

function renderDialog(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">DIALOG NGUYÊN BẢN</h3>
      <div class="sc-row">
        <nh-button variant="danger" size="sm" label="Dialog xác nhận" @nh-click=${() => ctx.showDialog("sc-dialog-confirm")}></nh-button>
        <nh-button variant="secondary" size="sm" label="Dialog rộng (closedby=any)" @nh-click=${() => ctx.showDialog("sc-dialog-preview")}></nh-button>
      </div>
      <nh-dialog id="sc-dialog-confirm" heading="Xóa client Cursor khỏi bản nháp?" .body=${html`<p style="margin:0">Hành động sẽ gỡ gán dây của Cursor.</p>`} .footer=${html`<nh-button variant="secondary" label="Hủy" @nh-click=${() => ctx.closeDialog("sc-dialog-confirm")}></nh-button><nh-button variant="danger" label="Xóa" @nh-click=${() => ctx.closeDialog("sc-dialog-confirm", "delete")}></nh-button>`}></nh-dialog>
      <nh-dialog id="sc-dialog-preview" size="wide" closedby="any" heading="Xem trước bản nháp" .body=${html`<p style="margin:0">Esc hoặc click ngoài đều đóng.</p>`} .footer=${html`<nh-button variant="secondary" label="Đóng" @nh-click=${() => ctx.closeDialog("sc-dialog-preview")}></nh-button>`}></nh-dialog>
    </div>`;
}

function renderPopover(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">MENU VS TOOLTIP VS DROPDOWN TÌM KIẾM (§J)</h3>
      <div class="sc-grid-2">
        <div class="sc-card sc-row">
          <nh-popover mode="menu" trigger-label="Thao tác leg ▾" .items=${[{ id: "edit", label: "Sửa leg" }, { id: "disable", label: "Tạm dừng" }, { id: "s", label: "", separator: true }, { id: "del", label: "Gỡ khỏi dây", danger: true }]} @nh-popover-select=${(e: CustomEvent) => ctx.setLog(`popover menu: ${e.detail.id}`)}></nh-popover>
          <nh-popover mode="tooltip" trigger-label="?" trigger-variant="ghost" aria-label="Giải thích" tooltip-text="Cổng kiểm tra năng lực leg trước khi gọi upstream."></nh-popover>
        </div>
        <div class="sc-card">
          <nh-popover mode="dropdown" trigger-label="Chọn model API ▾" searchable .items=${Array.from({ length: 10 }, (_, i) => ({ id: `m-${i}`, label: `claude-model-${i + 1}`, description: "Anthropic" }))} @nh-popover-select=${(e: CustomEvent) => ctx.setLog(`popover dropdown: ${e.detail.id}`)}></nh-popover>
        </div>
      </div>
      <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
    </div>`;
}

function renderCollapsible(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">DETAILS ACCORDION VS LANE STUDIO (§K)</h3>
      <div class="sc-grid-2">
        <nh-collapsible variant="details" open heading="Cấu hình nâng cao (Details)" summary-meta="2 tùy chọn" .body=${html`<p style="margin:0;font-size:0.75rem;">Nội dung bung mượt qua interpolate-size + hidden=until-found.</p>`}></nh-collapsible>
        <nh-collapsible variant="lane" open heading="Lane: Chuẩn (TEXT + TOOL)" badge-text="Mặc định" badge-variant="info" summary-meta="2 leg · p95 310ms" draggable .body=${html`<p style="margin:0;font-size:0.75rem;">Chứa chuỗi thẻ nh-leg-card theo hàng ngang.</p>`} @nh-toggle=${(e: CustomEvent) => ctx.setLog(`collapsible open=${e.detail.open}`)}></nh-collapsible>
      </div>
      <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
    </div>`;
}

function renderLoading(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">SKELETON VS PROGRESS VS ERROR VS LIVE-LOST (§L)</h3>
      <div class="sc-grid-2">
        <div class="sc-card"><nh-loading variant="skeleton" preset="text" rows="3" delay-ms="0"></nh-loading></div>
        <div class="sc-card" style="display:flex;flex-direction:column;gap:0.75rem;">
          <nh-loading variant="progress" value="65" max="100" label="Đang tải dữ liệu..."></nh-loading>
          <nh-loading variant="error" error-message="Không thể kết nối máy chủ." @nh-retry=${() => ctx.setLog("nh-retry clicked")}></nh-loading>
          <nh-loading variant="live-lost" last-updated="10:14:02" @nh-retry=${() => ctx.setLog("reconnect clicked")}></nh-loading>
        </div>
      </div>
      <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
    </div>`;
}

function renderProcessBar(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">CÁC BIẾN THỂ PROCESS BAR (§N)</h3>
      <div style="display:flex;flex-direction:column;gap:0.625rem;">
        <nh-process-bar variant="draft" label="Có 3 thay đổi chưa Commit" summary="Sửa trọng số A-1, thêm leg B-1" timestamp="2 phút trước" .actions=${html`<nh-button size="sm" variant="secondary" label="Xem diff" @nh-click=${() => ctx.setLog("diff")}></nh-button><nh-button size="sm" variant="primary" label="Commit" @nh-click=${() => ctx.setLog("commit")}></nh-button>`}></nh-process-bar>
        <nh-process-bar variant="simulation" label="Kết quả mô phỏng" summary="Khớp leg A-1 (trọng số 70%)"></nh-process-bar>
        <nh-process-bar variant="warning" label="Cảnh báo cổng" summary="Không leg nào bật IMAGE"></nh-process-bar>
        <nh-process-bar variant="error" label="Bản nháp có lỗi" summary="Leg B-1 thiếu bước kết thúc"></nh-process-bar>
      </div>
    </div>`;
}

function renderNoteBox() {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">4 TÔNG MÀU NOTE BOX (§AA)</h3>
      <div class="sc-grid-2">
        <nh-note-box variant="info" heading="Gợi ý cấu hình" message="Router chỉ chuyển tiếp request, không sửa context prompt."></nh-note-box>
        <nh-note-box variant="warning" heading="Lưu ý hạn mức" message="Key chính chạm 85% ngân sách tháng."></nh-note-box>
        <nh-note-box variant="error" heading="Xung đột cổng" message="Thiếu leg hỗ trợ TOOL trong dây Chuẩn."></nh-note-box>
        <nh-note-box variant="cache" heading="Tiết kiệm Cache" message="Tỷ lệ hit cache 54% trong 24H qua."></nh-note-box>
      </div>
    </div>`;
}

function renderSelect(ctx: ShowcaseCtx) {
  const opts = [{ value: "round_robin", label: "Chia đều (Round Robin)" }, { value: "weighted", label: "Theo trọng số (%)" }, { value: "failover", label: "Ưu tiên chính - phụ" }];
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">ĐỐI LẬP — BÌNH THƯỜNG VS BẮT BUỘC / LỖI / DISABLED (§AC)</h3>
      <div class="sc-grid-2">
        <nh-select label="Chiến lược định tuyến" empty-label="— mặc định —" .options=${opts} .value=${ctx.selectVal} @nh-change=${(e: CustomEvent) => ctx.updateState({ selectVal: e.detail.value })}></nh-select>
        <nh-select label="Chiến lược bắt buộc" required required-badge error="Vui lòng chọn chiến lược" .options=${opts}></nh-select>
      </div>
    </div>`;
}

function renderQuickFilter(ctx: ShowcaseCtx) {
  return html`
    <div class="sc-section">
      <h3 class="sc-section-title">TÌM NHANH + CHIP LỌC + ĐẶT LẠI (§AE)</h3>
      <nh-quick-filter
        placeholder="Lọc nhanh provider hoặc model..."
        .query=${ctx.filterQuery}
        .activeChip=${ctx.filterChip}
        .chips=${[{ value: "all", label: "Tất cả", count: 8 }, { value: "active", label: "Đang chạy", count: 5 }, { value: "error", label: "Có lỗi", count: 2 }, { value: "warn", label: "Cooldown", count: 1 }]}
        shown-count="5"
        total-count="8"
        unit="leg"
        @nh-filter-change=${(e: CustomEvent) => ctx.updateState({ filterQuery: e.detail.query, filterChip: e.detail.chip })}
        @nh-filter-reset=${() => ctx.updateState({ filterQuery: "", filterChip: "all" })}
      ></nh-quick-filter>
    </div>`;
}
