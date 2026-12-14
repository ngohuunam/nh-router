import { html, nothing } from "lit";
import { ApiError, apiGet, apiDelete, apiPost, apiPut } from "../api/client";
import type { NhDialog } from "../components/common/dialog";
import { pushToast } from "../lib/toast-bus";
import { ContinuityForm, type Profile, type Summary } from "./client-continuity-form";
import { renderPolicy, renderPreview } from "./client-continuity-view";
import "./client-continuity.css";

// Own only the dialog body/footer. Changes to the list (SSE, workspace, drafts)
// never hydrate the editor, and typing never rerenders every row in the table.
export class ContinuityEditor {
  private dialog!: NhDialog;
  private name = "";
  private id = "";
  private url = "";
  private form?: ContinuityForm;
  private preview?: Profile;
  private error = "";
  private conflict = false;
  private saving = false;
  private loading = false;
  private timer?: ReturnType<typeof setTimeout>;
  private sequence = 0;
  private request?: AbortController;

  constructor(private host: HTMLElement, private saved: (id: string, summary: Summary) => void) {}

  dispose() {
    this.sequence++;
    clearTimeout(this.timer);
    this.request?.abort();
  }

  onClose = () => {
    if (!this.dialog.querySelector("dialog[open]")) this.dispose();
  };

  open(id: string, name: string) {
    if (this.saving) return;
    this.dialog = this.host.querySelector<NhDialog>("nh-dialog.nh-continuity")!;
    this.id = id;
    this.url = `/api/clients/${encodeURIComponent(id)}/session-continuity`;
    this.name = name;
    this.form = undefined;
    this.preview = undefined;
    this.conflict = false;
    void this.load();
  }

  private async load() {
    this.dispose();
    const seq = this.sequence;
    this.request = new AbortController();
    this.loading = true;
    this.error = "";
    if (this.dialog.querySelector("dialog[open]")) this.render();
    else this.timer = setTimeout(() => this.show(seq), 300);
    try {
      const data = await apiGet<Profile>(this.url, { signal: this.request.signal });
      if (seq !== this.sequence) return;
      this.hydrate(data);
    } catch (error) {
      if (seq !== this.sequence) return;
      this.fail(error, "Không tải được cấu hình");
    }
    clearTimeout(this.timer);
    this.loading = false;
    await this.show(seq);
  }

  private hydrate(data: Profile) {
    if (data.client_id !== this.id || !data.revision) throw new Error();
    this.form = new ContinuityForm(data);
    this.preview = data;
    this.conflict = false;
  }

  private async show(seq: number) {
    this.render();
    await this.dialog.updateComplete;
    if (seq !== this.sequence) return;
    this.dialog.show();
    if (!this.loading) {
      this.dialog.querySelector<HTMLElement>('[aria-checked="true"][role="radio"], [role="alert"]')?.focus();
    }
  }

  private fail(error: unknown, message: string) {
    const http = error instanceof ApiError ? error : null;
    if (http?.status === 409) {
      this.conflict = true;
      this.error = "Cấu hình đã thay đổi. Tải lại sẽ thay bản nháp bằng cấu hình mới nhất.";
      return;
    }
    const detail = typeof http?.detail === "string" && /[À-ỹ]/u.test(http.detail) ? http.detail : "";
    const fallback: Record<number, string> = {
      400: "Kiểm tra lại thời hạn, thời gian dự phòng và chu kỳ heartbeat.",
      401: "Vui lòng đăng nhập lại.", 403: "Bạn không có quyền thực hiện thao tác này.",
      404: "Không tìm thấy client hoặc Router chưa hỗ trợ tính năng này.",
      422: "Kiểm tra lại thông số cấu hình.",
    };
    this.error = `${message}. ${detail || fallback[http?.status ?? 0] || "Vui lòng thử lại."}`;
  }

  private edit = (update: (form: ContinuityForm) => void) => {
    const form = this.form;
    if (!form || this.saving || this.loading || this.conflict) return;
    update(form);
    clearTimeout(this.timer);
    const seq = ++this.sequence;
    this.error = "";
    this.preview = form.dirty ? undefined : form.saved;
    if (!this.preview && !form.scopeMissing && !Object.keys(form.errors).length) {
      this.timer = setTimeout(() => this.check(form, seq), 250);
    }
    this.render();
  };

  private async check(form: ContinuityForm, seq: number) {
    try {
      const result = await apiPost<Profile>(`${this.url}/preview`, form.proposal);
      if (seq !== this.sequence) return;
      if (result.client_id !== this.id || result.revision !== form.saved.revision) throw new Error();
      this.preview = result;
    } catch (error) {
      if (seq !== this.sequence) return;
      this.fail(error, "Không thể xem trước");
    }
    this.render();
  }

  private get canSave() {
    const f = this.form;
    if (!f || this.loading || this.saving || this.conflict || !this.preview) return false;
    if (f.action && "migrate_stream" in f.action) {
      return this.preview.decision === "convert" && Number.isInteger(this.preview.catalog_revision);
    }
    return f.dirty || f.saved.runtime_synced === false;
  }

  private save = async () => {
    if (!this.canSave || !this.form) return;
    const seq = ++this.sequence;
    this.saving = true;
    this.error = "";
    this.render();
    try {
      const body = this.form.proposal;
      const result = "mode" in body && body.mode === "inherit"
        ? await apiDelete<Profile>(`${this.url}?revision=${encodeURIComponent(body.revision)}`)
        : await apiPut<Profile>(this.url, "migrate_stream" in body ? { ...body, catalog_revision: this.preview?.catalog_revision } : body);
      if (seq !== this.sequence) return;
      this.hydrate(result);
      const { mode, effective_enabled, runtime_synced } = result;
      this.saved(this.id, { mode, effective_enabled, runtime_synced });
      if (result.persisted === false) {
        this.error = "Router giữ nguyên cấu hình. Kiểm tra lại danh mục và quy tắc quản trị.";
      } else if (runtime_synced === true) {
        this.dialog.close();
        pushToast({ variant: "success", title: `Đã lưu bảo vệ phiên cho ${this.name}`,
          description: result.rollback ? "Mở lại Bảo vệ phiên trong thẻ này để hoàn tác." : undefined });
        return;
      }
    } catch (error) {
      if (seq !== this.sequence) return;
      this.fail(error, "Không lưu được cấu hình");
    } finally {
      this.saving = false;
    }
    this.render();
    await this.dialog.updateComplete;
    this.dialog.querySelector<HTMLElement>('[role="alert"]')?.focus();
  };

  private cancel = () => {
    if (this.saving) return;
    this.dispose();
    this.dialog.close();
  };

  private render = () => {
    const f = this.form;
    const locked = this.saving || this.loading || this.conflict;
    const invalid = f && (f.scopeMissing || Object.keys(f.errors).length > 0);
    this.dialog.closedby = this.saving ? "none" : "closerequest";
    this.dialog.body = html`<section class="nh-sc">
      <div class="nh-sc-row">
        <strong>${this.name}</strong>
        ${f?.dirty ? html`<nh-badge size="xs" variant="warning" label="Chưa lưu"></nh-badge>` : nothing}
      </div>
      ${this.loading ? html`<span role="status">Đang tải cấu hình…</span>` : nothing}
      ${f?.saved.runtime_synced === false ? html`<div role="alert" tabindex="-1">
        <nh-note-box variant="warning" message="Đã lưu nhưng Router chưa đồng bộ. Nhấn Lưu để thử áp dụng lại."></nh-note-box>
      </div>` : nothing}
      ${f?.action ? html`<div class="nh-sc-row">
        <strong>${"restore" in f.action ? "Hoàn tác lần lưu trước" : "Chuyển đổi cấu hình cũ"}</strong>
        <nh-button variant="secondary" label="Quay lại chỉnh sửa" ?disabled=${locked}
          @nh-click=${() => this.edit(form => { form.action = undefined; })}></nh-button>
      </div>` : f ? renderPolicy(f, locked, this.edit, this.render) : nothing}
      ${this.error ? html`<div role="alert" tabindex="-1" class="nh-sc-error">
        <nh-note-box variant="error" .message=${this.error}></nh-note-box>
        ${this.conflict || !f || !this.preview ? html`<nh-button variant="secondary" size="sm"
          label=${this.conflict ? "Tải lại" : "Thử lại"}
          @nh-click=${() => this.conflict || !f ? this.load() : this.edit(() => {})}></nh-button>` : nothing}
      </div>` : nothing}
      ${f ? html`<div aria-live="polite" class="nh-sc-preview">
        ${this.preview ? renderPreview(this.preview, f.dirty)
          : invalid ? "Kiểm tra lại các thông số để xem trước." : this.error ? nothing : "Đang kiểm tra cấu hình…"}
      </div>` : nothing}
    </section>`;
    this.dialog.footer = html`
      ${f ? html`<nh-button class="nh-sc-reset" size="sm" variant="ghost" label="Khôi phục kế thừa"
        ?disabled=${locked || !!f.action || f.mode === "inherit"} @nh-click=${() => this.edit(form => { form.mode = "inherit"; })}></nh-button>` : nothing}
      <nh-button variant="secondary" label="Hủy" ?disabled=${this.saving} @nh-click=${this.cancel}></nh-button>
      <nh-button variant="primary" label="Lưu" ?disabled=${!this.canSave} ?loading=${this.saving} @nh-click=${this.save}></nh-button>`;
  };
}
