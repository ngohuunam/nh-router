import { LitElement, html, nothing } from "lit";
import { customElement, query, state } from "lit/decorators.js";
import { applyBackup, exportUiBackup, readBrowserBackup, type BackupPreflight } from "../../../api/backup";
import { ApiError } from "../../../api/client";
import { BrowserStorageError, restoreBrowserStorage } from "../../../lib/backup-storage";
import { backupError, inspectBackup } from "./backup-preflight";
import "../../../app/backup-nav.css";
import "./nh-backup-panel.styles";

const RESTORE_UNVERIFIED = "nh_backup_restore_unverified";
let unverifiedInDocument = false;
const ENTITY_LABELS: Record<string, string> = {
  providers: "Providers", legs: "Legs", leg_credentials: "Thông tin xác thực", wallet_snapshots: "Số dư",
  templates: "Dây định tuyến", template_legs: "Leg trong dây", template_items: "Mục trong dây",
  clients: "Clients", client_assignments: "Phân công client", routing_state_meta: "Trạng thái định tuyến",
  routing_drafts: "Bản nháp định tuyến", routing_versions: "Lịch sử định tuyến", antigravity_settings: "Cấu hình Antigravity",
};
const COVERAGE_LABELS: Record<string, string> = {
  complete: "Đầy đủ", partial: "Một phần", absent: "Không có trong bản sao lưu", not_available: "Không có trong bản sao lưu",
};
const WARNINGS: Record<string, string> = {
  requires_same_key: "Server đích cần cùng khóa mã hóa với nguồn; khóa không có trong tệp.",
  plaintext_credentials: "ZIP không có mật khẩu và chứa API key/token đầy đủ; không bao gồm mật khẩu đăng nhập. Bất kỳ ai có tệp đều có thể đọc các giá trị này, hãy giữ tệp kín và xóa sau khi chuyển.",
  destination_logs_preserved: "Nhật ký đích được giữ nguyên nhưng mục cũ có thể không khớp catalog mới.",
};
const textFor = (labels: Record<string, string>, key: string, fallback: string) =>
  typeof key === "string" && Object.hasOwn(labels, key) ? labels[key] : fallback;

function hasUnverifiedRestore(): boolean {
  try { return unverifiedInDocument || sessionStorage.getItem(RESTORE_UNVERIFIED) === "1"; }
  catch { return unverifiedInDocument; }
}

function setUnverifiedRestore(value: boolean): void {
  unverifiedInDocument = value;
  try {
    if (value) sessionStorage.setItem(RESTORE_UNVERIFIED, "1");
    else sessionStorage.removeItem(RESTORE_UNVERIFIED);
  } catch { /* Keep the warning for the lifetime of the document if storage is unavailable. */ }
}

@customElement("nh-backup-panel")
export class NhBackupPanel extends LitElement {
  @state() private busy = false;
  @state() private error = "";
  @state() private status = "Chưa có thao tác. Tải bản sao lưu hoặc chọn tệp ZIP để kiểm tra.";
  @state() private preview: BackupPreflight | null = null;
  @state() private fileName = "";
  @state() private browserRetryFile: File | null = null;
  @state() private unverified = hasUnverifiedRestore();
  private archive: File | null = null;
  @query("#backup-file") private input!: HTMLInputElement;
  @query("#backup-confirm") private dialog!: HTMLDialogElement;

  protected createRenderRoot() { return this; }

  private async focusAfterUpdate(selector: string) {
    await this.updateComplete;
    if (this.isConnected) this.querySelector<HTMLElement>(selector)?.focus();
  }

  private async exportBackup() {
    if (this.busy) return;
    this.busy = true;
    this.error = "";
    this.status = "Đang tạo bản sao lưu…";
    try {
      const result = await exportUiBackup();
      const url = URL.createObjectURL(result.archive);
      const link = document.createElement("a");
      link.href = url;
      link.download = `nh-router-backup-${new Date().toISOString().slice(0, 10)}.zip`;
      try { link.click(); } finally { window.setTimeout(() => URL.revokeObjectURL(url), 1000); }
      this.status = `Đã gửi ${link.download} tới mục tải xuống của trình duyệt. Server: đầy đủ; trình duyệt: ${result.coverage === "complete" ? "đầy đủ trong phạm vi hỗ trợ" : "chỉ một phần"}.`;
    } catch (cause) {
      this.error = backupError(cause, "export");
      this.status = "Tạo bản sao lưu thất bại; dữ liệu hiện tại không thay đổi.";
    } finally { this.busy = false; }
  }

  private async inspect(file?: File) {
    if (!file || this.busy || this.unverified) return;
    this.busy = true;
    this.error = "";
    this.clearPreview();
    this.browserRetryFile = null;
    this.status = "Đang kiểm tra tệp và lập bản xem trước…";
    try {
      const result = await inspectBackup(file);
      this.archive = file;
      this.fileName = file.name;
      this.preview = result;
      this.status = "Có thể khôi phục. Xem lại thay đổi; chưa có dữ liệu nào được ghi.";
    } catch (cause) {
      this.error = backupError(cause, "inspect");
      this.status = "Kiểm tra thất bại; dữ liệu hiện tại không thay đổi.";
    } finally {
      this.busy = false;
      this.input.value = "";
    }
    await this.focusAfterUpdate(this.preview ? "#backup-preview-title" : ".nh-backup__error");
  }

  private clearPreview() {
    this.preview = null;
    this.archive = null;
  }

  private cancelPreview() {
    this.clearPreview();
    this.status = "Đã hủy xem trước; dữ liệu hiện tại không đổi.";
    void this.focusAfterUpdate("#backup-file");
  }

  private freshPreview(): boolean {
    if (!this.preview || !this.archive || this.busy || this.unverified) return false;
    if (this.preview.expires_at > Date.now() / 1000) return true;
    this.clearPreview();
    this.error = "Bản xem trước đã hết hạn. Chọn lại tệp ZIP để kiểm tra trước khi khôi phục.";
    this.status = "Chưa thực hiện khôi phục.";
    void this.focusAfterUpdate(".nh-backup__error");
    return false;
  }

  private openConfirm() {
    if (this.freshPreview() && !this.dialog.open) this.dialog.showModal();
  }

  private async restore(event: Event) {
    event.preventDefault();
    if (!this.dialog.open) return;
    this.dialog.close();
    if (!this.freshPreview() || !this.preview || !this.archive) return;
    this.busy = true;
    this.error = "";
    this.status = "Đang khôi phục dữ liệu trên server…";
    setUnverifiedRestore(true);
    try {
      const receipt = await applyBackup(this.preview, this.archive);
      const server = receipt.server;
      if (server.persisted) {
        const runtime = server.runtime_synced ? "đã đồng bộ" : "chưa đồng bộ; cần kiểm tra server";
        const browser = server.browser_failed ? "khôi phục thất bại"
          : receipt.browser ? `đã khôi phục${receipt.coverage === "partial" ? " một phần" : ""}`
          : receipt.coverage === "absent" ? "không có trong tệp" : "chưa áp dụng";
        const logs = server.log_preserved ? "Nhật ký đích được giữ nguyên." : "Chưa xác nhận trạng thái nhật ký đích.";
        this.status = `Server đã lưu. Runtime ${runtime}; browser ${browser}. ${logs}`;
        if (server.browser_failed && !server.recovery_required) this.browserRetryFile = this.archive;
      } else {
        this.status = server.recovery_required ? "Server cần phục hồi. Không khôi phục lại trước khi quản trị viên xử lý."
          : "Server chưa ghi dữ liệu. Kiểm tra lại bản sao lưu trước khi thử lại.";
      }
      this.unverified = server.recovery_required;
      if (server.recovery_required && server.persisted) this.error = "Server đã ghi nhưng cần phục hồi. Liên hệ quản trị viên trước khi tiếp tục.";
    } catch (cause) {
      const rejected = (cause instanceof ApiError && cause.status >= 400 && cause.status < 500)
        || cause instanceof BrowserStorageError;
      this.unverified = !rejected;
      this.error = cause instanceof BrowserStorageError
        ? "Cấu hình trình duyệt trong tệp không hợp lệ. Tạo lại bản sao lưu từ trình duyệt nguồn."
        : backupError(cause, "apply");
      this.status = rejected ? "Khôi phục bị từ chối." : "Mất xác nhận kết quả; không gửi lại thao tác khôi phục.";
    } finally {
      setUnverifiedRestore(this.unverified);
      this.clearPreview();
      this.busy = false;
    }
    await this.focusAfterUpdate(this.error ? ".nh-backup__error" : "#backup-status");
  }

  private async retryLocal() {
    if (!this.browserRetryFile || this.busy || this.unverified) return;
    this.busy = true;
    this.error = "";
    try {
      const data = await readBrowserBackup(new Uint8Array(await this.browserRetryFile.arrayBuffer()));
      if (!data) throw new Error("missing browser payload");
      await restoreBrowserStorage(data);
      this.browserRetryFile = null;
      this.status = `Đã thử lại phần trình duyệt và khôi phục ${data.coverage.status === "partial" ? "một phần" : "thành công"}. Không gửi lại hoặc sửa dữ liệu server; kiểm tra runtime riêng nếu chưa đồng bộ.`;
    } catch { this.error = "Vẫn chưa khôi phục được cấu hình trình duyệt. Kiểm tra dung lượng lưu trữ rồi thử lại phần này."; }
    finally { this.busy = false; }
    await this.focusAfterUpdate(this.error ? ".nh-backup__error" : "#backup-status");
  }

  render() {
    return html`<section class="nh-backup" aria-labelledby="backup-title">
      <header class="nh-backup__header"><div><h1 id="backup-title">Sao lưu và khôi phục</h1>
        <p>Tải bản sao lưu hoặc xem trước thay đổi. Chỉ xác nhận riêng mới thay dữ liệu ở đích.</p></div></header>
      <p id="backup-status" class="nh-backup__status" role="status" tabindex="-1">${this.status}</p>
      ${this.busy ? html`<progress aria-label="Đang xử lý bản sao lưu"></progress>` : nothing}
      ${this.error ? html`<p class="nh-backup__error" role="alert" tabindex="-1">${this.error}</p>` : nothing}
      ${this.unverified ? html`<div class="nh-backup__preview">
        <p>Chưa xác minh trạng thái khôi phục. Nhờ quản trị viên đối soát nhật ký quản trị và cấu hình đích trước khi tiếp tục.</p>
        <button type="button" @click=${() => { setUnverifiedRestore(false); this.unverified = false; void this.focusAfterUpdate("#backup-file"); }}>Tôi đã đối soát, cho phép kiểm tra tệp mới</button>
      </div>` : nothing}
      ${this.browserRetryFile ? html`<div class="nh-backup__preview"><p>Thử lại phần trình duyệt trước khi chọn tệp khác. Thao tác này không thay đổi server.</p>
        <button type="button" ?disabled=${this.busy} @click=${this.retryLocal}>Thử lại chỉ phần trình duyệt</button></div>` : nothing}
      <div class="nh-backup__grid">
        <article class="nh-backup__card"><h2>Tạo bản sao lưu</h2>
          <p>Gồm cấu hình định tuyến, clients, thông tin xác thực đã mã hóa, người dùng và cấu hình Tray nếu có. Trình duyệt hiện tại đóng góp tùy chọn giao diện, kịch bản lỗi và bộ lọc đã lưu.</p>
           <p><strong>Không gồm:</strong> nhật ký yêu cầu (request logs), chẩn đoán/hệ thống, mật khẩu đăng nhập, phiên đăng nhập, master key, token xác thực trình duyệt hoặc cấu hình ngoài phạm vi.</p>
           <p>ZIP portable không có mật khẩu có thể chứa API key/token đầy đủ để chuyển máy; ai có tệp đều đọc được chúng. Giữ tệp kín, chuyển qua kênh an toàn và xóa sau khi dùng. Bản legacy chỉ có ciphertext cần cùng master key (khóa mã hóa) ở đích; không nhập khóa tại đây.</p>
          <button type="button" ?disabled=${this.busy} @click=${this.exportBackup}>Tải bản sao lưu</button></article>
        <article class="nh-backup__card"><h2>Kiểm tra tệp sao lưu</h2>
          <p id="backup-file-hint">Chọn ZIP để gửi đến máy chủ này kiểm tra định dạng, tính toàn vẹn và thay đổi dự kiến. Bước này không ghi dữ liệu.</p>
          <div class="nh-backup__file"><label for="backup-file">Archive ZIP</label>
            <input id="backup-file" type="file" accept=".zip,application/zip" aria-describedby="backup-file-hint"
              ?disabled=${this.busy || this.unverified} @change=${() => this.inspect(this.input.files?.[0])}></div></article>
      </div>
      ${this.preview ? this.renderPreview(this.preview) : nothing}
      <dialog id="backup-confirm" aria-labelledby="backup-confirm-title" aria-describedby="backup-confirm-summary"
        @close=${() => { this.dialog.returnValue = ""; }}>
        <h1 id="backup-confirm-title">Xác nhận thay dữ liệu?</h1>
        <p id="backup-confirm-summary">Dữ liệu được quản lý trên server hiện tại sẽ bị thay thế, không gộp. Nhật ký đích được giữ nguyên.
          ${this.preview && ["complete", "partial"].includes(this.preview.coverage.browser)
            ? "Thiết lập trình duyệt trong bản sao lưu sẽ ghi đè thiết lập tương ứng trên máy này." : nothing}</p>
        <form method="dialog"><button value="cancel" autofocus>Hủy</button>
          <button type="button" class="nh-backup__danger" @click=${this.restore}>Xác nhận khôi phục và thay dữ liệu</button></form>
      </dialog></section>`;
  }

  private renderPreview(p: BackupPreflight) {
    const warnings = new Set(p.warnings.map(w => textFor(WARNINGS, w, "Có cảnh báo khác từ server; kiểm tra trước khi tiếp tục.")));
    if (p.requires_same_key === false && !p.warnings.includes("plaintext_credentials")) {
      warnings.add(WARNINGS.plaintext_credentials);
    }
    warnings.add(WARNINGS.destination_logs_preserved);
    return html`<section class="nh-backup__preview" aria-labelledby="backup-preview-title">
      <h2 id="backup-preview-title" tabindex="-1">Xem trước: ${this.fileName}</h2>
      ${/^sha256:[a-f0-9]{64}$/.test(p.target_revision) ? html`<p>Phiên bản dữ liệu đích: <code>${p.target_revision.slice(7, 19)}</code></p>` : nothing}
      <p>Server: ${textFor(COVERAGE_LABELS, p.coverage.server, "Chưa rõ")}.
        Tray: ${textFor(COVERAGE_LABELS, p.coverage.tray_config, "Chưa rõ")}.
        Người dùng UI: ${textFor(COVERAGE_LABELS, p.coverage.ui_users, "Chưa rõ")}.
        Trình duyệt: ${textFor(COVERAGE_LABELS, p.coverage.browser ?? p.browser, "Chưa rõ")}.
        Cùng key: ${p.requires_same_key ? "bắt buộc" : "không yêu cầu"}.
        Nhật ký đích: ${p.log_preserved ? "được giữ nguyên" : "chưa xác nhận"}.</p>
      <dl>${Object.entries(ENTITY_LABELS).filter(([key]) => Object.hasOwn(p.diff, key)).map(([key, label]) => {
        const n = p.diff[key];
        return html`<div><dt>${label}</dt><dd>Thêm ${n.added} · Thay ${n.replaced} · Xóa ${n.removed} · Giữ ${n.unchanged}</dd></div>`;
      })}</dl>
      <h3>Cảnh báo</h3><ul>${[...warnings].map(w => html`<li>${w}</li>`)}</ul>
      <p>Khôi phục sẽ thay dữ liệu quản lý, không gộp. Nếu có, thiết lập trình duyệt được áp dụng sau khi máy chủ ghi xong và có thể thất bại riêng.
        Kiểm tra cấu hình Tray và tích hợp ngoài; áp dụng lại hoặc khởi động lại thủ công nếu cần.</p>
      <div class="nh-backup__actions"><button type="button" class="nh-backup__danger" ?disabled=${this.busy} @click=${this.openConfirm}>Khôi phục dữ liệu…</button>
        <button type="button" ?disabled=${this.busy} @click=${this.cancelPreview}>Hủy xem trước</button></div></section>`;
  }
}

declare global { interface HTMLElementTagNameMap { "nh-backup-panel": NhBackupPanel } }
