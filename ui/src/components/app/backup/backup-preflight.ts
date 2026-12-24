import type { BackupPreflight } from "../../../api/backup";
import { ApiError } from "../../../api/client";

function validDiff(diff: BackupPreflight["diff"]): boolean {
  if (!diff || typeof diff !== "object" || Array.isArray(diff)) return false;
  return Object.values(diff).every(counts => counts &&
    ["added", "replaced", "removed", "unchanged"].every(key =>
      Number.isSafeInteger(counts[key]) && counts[key] >= 0));
}

// Retain the HTTP error category for presentation; never render the raw response.
export async function inspectBackup(file: File): Promise<BackupPreflight> {
  if (file.size > 256 * 1024 * 1024) throw new ApiError(413, "");
  const response = await fetch("/api/backup/preflight", {
    method: "POST", headers: { "Content-Type": "application/zip" },
    credentials: "same-origin", cache: "no-store", body: file,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new ApiError(response.status, "", body?.detail);
  }
  const result = await response.json() as BackupPreflight;
  if (result?.log_preserved !== true) throw new ApiError(422, "", "logs_unverified");
  if (!result.preflight_token || !result.archive_sha256 || !result.target_revision || !Number.isFinite(result.expires_at)
    || typeof result.requires_same_key !== "boolean" || !validDiff(result.diff)
    || !Array.isArray(result.warnings) || !result.warnings.every(w => typeof w === "string")
    || result.coverage?.server !== "complete"
    || !["complete", "partial", "absent", "not_available"].includes(result.coverage.browser ?? result.browser)) {
    throw new ApiError(422, "", "preview_incomplete");
  }
  if (result.expires_at <= Date.now() / 1000) throw new ApiError(422, "", "preview_expired");
  return result;
}

export function backupError(cause: unknown, action: "export" | "inspect" | "apply"): string {
  if (cause instanceof ApiError) {
    const message = typeof cause.detail === "string" ? cause.detail.toLowerCase() : "";
    if (cause.status === 401 || cause.status === 403) return "Cần quyền quản trị. Kiểm tra phiên đăng nhập rồi thử lại.";
    if (cause.status === 413) return "Tệp vượt giới hạn 256 MiB. Chọn một bản sao lưu nhỏ hơn.";
    if (cause.status === 409 || cause.status === 429) {
      if (/offline|exclusive|quiesc/.test(message)) return "Server cần thao tác ngoại tuyến. Nhờ quản trị viên kiểm tra và thực hiện qua CLI.";
      return action === "apply"
        ? "Bản xem trước đã hết hạn, đã dùng hoặc dữ liệu đích đã đổi. Chọn tệp để kiểm tra lại."
        : "Server đang giữ một lượt kiểm tra hoặc khôi phục khác. Đợi lượt đó kết thúc hoặc hết hạn rồi chọn lại tệp.";
    }
    if (action === "inspect" && cause.status < 500) {
      if (message === "preview_expired") return "Bản xem trước đã hết hạn. Chọn lại tệp ZIP để kiểm tra trước khi khôi phục.";
      if (message === "logs_unverified") return "Không thể xác minh việc giữ nhật ký đích. Dừng khôi phục và kiểm tra lại máy chủ.";
      if (message === "preview_incomplete") return "Thông tin xem trước chưa đầy đủ. Kiểm tra phiên bản máy chủ rồi chọn lại tệp.";
      if (/key_mismatch|key_required|encrypted field|ciphertext|a key is required/.test(message)) {
        return "Server đích phải dùng cùng khóa mã hóa với nguồn. Cấu hình khóa ngoài luồng này, rồi chọn lại tệp.";
      }
      if (/schema|unsupported|version/.test(message)) return "Định dạng hoặc schema không được hỗ trợ. Dùng bản sao lưu tương thích với phiên bản đích.";
      if (/checksum|digest|integrity/.test(message)) return "Checksum không khớp. Tải lại hoặc tạo bản sao lưu mới.";
      return "Tệp sao lưu không hợp lệ. Kiểm tra bạn đã chọn đúng tệp ZIP do NH Router tạo.";
    }
  }
  if (action === "export") return "Không tải được bản sao lưu. Kiểm tra kết nối và quyền quản trị rồi thử lại.";
  if (action === "inspect") return "Không kiểm tra được bản sao lưu. Kiểm tra kết nối tới server rồi chọn lại tệp.";
  return "Không xác định được server đã ghi hay chưa. Đối soát nhật ký quản trị và cấu hình đích trước khi thử lại.";
}
