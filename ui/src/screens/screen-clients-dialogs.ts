import { html, nothing } from "lit";
import "../components/common/button";
import "../components/common/dialog";
import "../components/common/form-field";
import "../components/common/select";
import "../components/providers/danger-zone";
import "../components/providers/masked-secret";

export interface ClientRow {
  id: string;
  name: string;
  token: string;
  token_masked: string;
  enabled: boolean;
  is_internal: boolean;
  assignments: Record<string, string | null>;
}

export function renderClientDialogs(opts: {
  addOpen: boolean;
  newName: string;
  newTpl: string;
  templateOptions: Array<{ value: string; label: string }>;
  editingClient: ClientRow | null;
  editName: string;
  busy: boolean;
  onAddInput: (name: string) => void;
  onAddTpl: (tpl: string) => void;
  onAddSubmit: () => void;
  onAddClose: () => void;
  onEditInput: (name: string) => void;
  onEditSave: () => void;
  onEditClose: () => void;
  onRotateConfirm: () => void;
  onDeleteConfirm: () => void;
}) {
  const ed = opts.editingClient;
  return html`
    <nh-dialog
      id="cli-add-dlg"
      heading="Thêm Client mới"
      closedby="closerequest"
      .body=${html`<div class="nh-stack">
        <nh-form-field label="Tên client" required placeholder="vd: Windsurf, Continue..." .value=${opts.newName} @nh-input=${(e: CustomEvent) => opts.onAddInput(e.detail.value)}></nh-form-field>
        <nh-select label="Template cho TEXT_TOOL (bắt buộc)" required required-badge .options=${opts.templateOptions} .value=${opts.newTpl} @nh-change=${(e: CustomEvent) => opts.onAddTpl(e.detail.value)}></nh-select>
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onAddClose}></nh-button>
        <nh-button variant="primary" label="Tạo Client" ?loading=${opts.busy} ?disabled=${!opts.newName.trim() || !opts.newTpl} @nh-click=${opts.onAddSubmit}></nh-button>
      `}
      @nh-dialog-close=${opts.onAddClose}
    ></nh-dialog>

    <nh-dialog
      id="cli-edit-dlg"
      heading=${ed ? `Chi tiết Client: ${ed.name}` : "Chi tiết Client"}
      closedby="closerequest"
      .body=${ed ? html`<div class="nh-stack">
        <nh-form-field label="Tên client" .value=${opts.editName} ?disabled=${ed.is_internal} @nh-input=${(e: CustomEvent) => opts.onEditInput(e.detail.value)}></nh-form-field>
        <div>
          <div class="nh-kpi-sub" style="margin-bottom:0.25rem;">Token truy cập Gateway</div>
          <div class="nh-row-wrap">
            <nh-masked-secret kind="token" label=${`Token ${ed.name}`} .value=${ed.token}></nh-masked-secret>
            <nh-button size="sm" variant="secondary-danger" label="Xoay vòng Token" ?loading=${opts.busy} @nh-click=${opts.onRotateConfirm}></nh-button>
          </div>
        </div>
        <nh-danger-zone
          heading="Xóa Client"
          description="Xóa vĩnh viễn client và vô hiệu hóa token hiện tại."
          action-label="Xóa Client"
          confirm-heading=${`Xóa client "${ed.name}"?`}
          confirm-body="Token và mọi gán dây của client này sẽ bị xóa vĩnh viễn."
          ?locked=${ed.enabled || ed.is_internal}
          lock-reason=${ed.is_internal ? "Không thể xóa client nội bộ Assistant." : ed.enabled ? "Phải tắt công tắc hoạt động của client trước khi xóa." : ""}
          @nh-danger-confirm=${opts.onDeleteConfirm}
        ></nh-danger-zone>
      </div>` : nothing}
      .footer=${html`
        <nh-button variant="secondary" label="Đóng" @nh-click=${opts.onEditClose}></nh-button>
        ${ed && !ed.is_internal
          ? html`<nh-button variant="primary" label="Lưu tên" ?loading=${opts.busy} @nh-click=${opts.onEditSave}></nh-button>`
          : nothing}
      `}
      @nh-dialog-close=${opts.onEditClose}
    ></nh-dialog>
  `;
}
