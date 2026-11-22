import { html, nothing } from "lit";
import "../components/common/badge";
import "../components/common/button";
import "../components/common/dialog";
import "../components/common/form-field";
import "../components/common/note-box";
import "../components/common/select";
import type { ActiveDraftSession } from "../lib/draft-store";

export function renderStudioDialogs(opts: {
  createName: string;
  cloneSourceId: string;
  renameName: string;
  draft: ActiveDraftSession | null;
  clients: Array<{ id: string; name: string }>;
  simClient: string;
  simType: string;
  simResult: Record<string, unknown> | null;
  busy: boolean;
  onCreateName: (v: string) => void;
  onCreateSubmit: () => void;
  onCreateClose: () => void;
  onRenameInput: (v: string) => void;
  onRenameSubmit: () => void;
  onRenameClose: () => void;
  onDiffClose: () => void;
  onCommitFromDiff: () => void;
  onSimClient: (v: string) => void;
  onSimType: (v: string) => void;
  onSimRun: () => void;
  onSimClose: () => void;
}) {
  return html`
    <nh-dialog
      id="studio-create-tpl-dlg"
      heading=${opts.cloneSourceId ? "Nhân bản Template" : "Tạo Template mới"}
      closedby="closerequest"
      .body=${html`<nh-form-field label="Tên Template" required placeholder="vd: Siêu tiết kiệm" .value=${opts.createName} @nh-input=${(e: CustomEvent) => opts.onCreateName(e.detail.value)}></nh-form-field>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onCreateClose}></nh-button>
        <nh-button variant="primary" label=${opts.cloneSourceId ? "Nhân bản vào nháp" : "Tạo vào nháp"} ?disabled=${!opts.createName.trim()} ?loading=${opts.busy} @nh-click=${opts.onCreateSubmit}></nh-button>
      `}
      @nh-dialog-close=${opts.onCreateClose}
    ></nh-dialog>

    <nh-dialog
      id="studio-rename-tpl-dlg"
      heading="Đổi tên Template"
      closedby="closerequest"
      .body=${html`<nh-form-field label="Tên mới" required .value=${opts.renameName} @nh-input=${(e: CustomEvent) => opts.onRenameInput(e.detail.value)}></nh-form-field>`}
      .footer=${html`
        <nh-button variant="secondary" label="Hủy" @nh-click=${opts.onRenameClose}></nh-button>
        <nh-button variant="primary" label="Lưu vào nháp" ?disabled=${!opts.renameName.trim()} @nh-click=${opts.onRenameSubmit}></nh-button>
      `}
      @nh-dialog-close=${opts.onRenameClose}
    ></nh-dialog>

    <nh-dialog
      id="studio-diff-dlg"
      size="wide"
      closedby="any"
      heading="Thay đổi trên bản nháp (Diff)"
      .body=${opts.draft
        ? html`<div class="nh-stack">
            <div class="nh-row-wrap">
              <nh-badge variant="info" label=${`Draft ${opts.draft.draft_id}`}></nh-badge>
              <nh-badge variant=${opts.draft.is_destructive ? "warning" : "success"} label=${`${opts.draft.changes_count} thay đổi`}></nh-badge>
            </div>
            ${opts.draft.summary_lines.length === 0
              ? html`<p class="nh-kpi-sub">Chưa có thay đổi nào.</p>`
              : html`<ol style="margin:0;padding-left:1.25rem;font-size:0.8125rem;display:flex;flex-direction:column;gap:0.25rem;">
                  ${opts.draft.summary_lines.map((line) => html`<li>${line}</li>`)}
                </ol>`}
          </div>`
        : nothing}
      .footer=${html`
        <nh-button variant="secondary" label="Đóng" @nh-click=${opts.onDiffClose}></nh-button>
        <nh-button variant="primary" label="Commit ngay" ?disabled=${!opts.draft || opts.draft.changes_count === 0} ?loading=${opts.busy} @nh-click=${opts.onCommitFromDiff}></nh-button>
      `}
    ></nh-dialog>

    <nh-dialog
      id="studio-sim-dlg"
      size="wide"
      closedby="any"
      heading="Mô phỏng định tuyến trên bản nháp"
      .body=${html`<div class="nh-stack">
        <div class="nh-grid-2">
          <nh-select label="Client giả lập" .options=${opts.clients.map((c) => ({ value: c.name, label: c.name }))} .value=${opts.simClient} @nh-change=${(e: CustomEvent) => opts.onSimClient(e.detail.value)}></nh-select>
          <nh-select label="Loại request" .options=${["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"].map((x) => ({ value: x, label: x }))} .value=${opts.simType} @nh-change=${(e: CustomEvent) => opts.onSimType(e.detail.value)}></nh-select>
        </div>
        ${(() => {
          if (!opts.simResult) return nothing;
          const steps = Array.isArray(opts.simResult.steps) ? (opts.simResult.steps as Array<{ leg_id?: string; result?: string; reason?: string }>) : [];
          const chosenLeg = steps.find((s) => s.result === "200")?.leg_id ?? (opts.simResult.leg_id ? String(opts.simResult.leg_id) : "");
          const ok = opts.simResult.final_status === 200 || (Boolean(chosenLeg) && !opts.simResult.gate_blocked);
          return html`<nh-note-box
            variant=${ok ? "info" : "warning"}
            heading=${chosenLeg ? `Leg được chọn: ${chosenLeg}` : `Không chọn được leg (${String(opts.simResult.outcome_category ?? opts.simResult.final_status ?? "bị chặn")})`}
            message=${String(opts.simResult.path_full || opts.simResult.path_summary || opts.simResult.route_reason || opts.simResult.error_reason || opts.simResult.outcome_category || "")}
          ></nh-note-box>`;
        })()}
      </div>`}
      .footer=${html`
        <nh-button variant="secondary" label="Đóng" @nh-click=${opts.onSimClose}></nh-button>
        <nh-button variant="primary" label="Chạy mô phỏng" ?loading=${opts.busy} @nh-click=${opts.onSimRun}></nh-button>
      `}
    ></nh-dialog>
  `;
}
