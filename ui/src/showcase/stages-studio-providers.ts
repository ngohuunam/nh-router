import { html } from "lit";
import "../components/studio/leg-card";
import "../components/studio/error-script-dialog";
import "../components/providers/external-link";
import "../components/providers/masked-secret";
import "../components/providers/danger-zone";
import "../components/providers/quota-bar";
import "../components/providers/oauth-row";
import { icons } from "../lib/icons";
import type { ShowcaseCtx } from "./showcase-data";

export function renderStudioProviderStage(activeId: string, ctx: ShowcaseCtx) {
  if (activeId === "leg-card") {
    const caps = [
      { key: "TEXT" as const, allowed: true },
      { key: "TOOL" as const, allowed: true },
      { key: "VISION" as const, allowed: true },
      { key: "IMAGE" as const, allowed: false },
      { key: "VIDEO" as const, allowed: false },
    ];
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">TRẠNG THÁI LEG CARD — Active vs Cooldown vs Paused vs Error vs Gate-blocked</h3>
        <div class="sc-grid-2">
          <nh-leg-card leg-id="A-1" name="Anthropic Primary" provider-name="Anthropic Direct" model-id="claude-sonnet-4" key-count="2" .capabilities=${caps} status="active" selected draft-new draggable can-move-next stats-text="142 req · 0,8% lỗi · p95 420ms" @nh-leg-select=${() => ctx.setLog("nh-leg-select: A-1")} @nh-leg-toggle=${(e: CustomEvent) => ctx.setLog(`nh-leg-toggle A-1 -> ${e.detail.enabled}`)}></nh-leg-card>
          <nh-leg-card leg-id="B-2" name="OpenAI Cooldown" provider-name="OpenAI" model-id="gpt-4o" key-count="1" .capabilities=${caps} status="cooldown" cooldown-seconds="38" can-move-prev can-move-next shared highlighted @nh-leg-move=${(e: CustomEvent) => ctx.setLog(`nh-leg-move B-2 -> ${e.detail.direction}`)} @nh-leg-toggle=${(e: CustomEvent) => ctx.setLog(`nh-leg-toggle B-2 -> ${e.detail.enabled}`)}></nh-leg-card>
          <nh-leg-card leg-id="C-1" name="Chain Disabled" provider-name="OpenRouter" model-id="claude-3.7" chain-disabled @nh-leg-toggle=${(e: CustomEvent) => ctx.setLog(`nh-leg-toggle C-1 -> ${e.detail.enabled}`)}></nh-leg-card>
          <nh-leg-card leg-id="D-1" name="Gate Blocked" provider-name="DeepSeek" model-id="deepseek-chat" .capabilities=${[{ key: "TEXT", allowed: true }, { key: "TOOL", allowed: false }]} status="gate-blocked" gate-reason="thiếu TOOL"></nh-leg-card>
        </div>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
      <div class="sc-section">
        <h3 class="sc-section-title">TRONG CATALOG PICKER VS LOADING SKELETON</h3>
        <div class="sc-grid-2">
          <nh-leg-card variant="catalog" leg-id="E-1" name="Google Gemini" provider-name="Google AI" model-id="gemini-2.5-pro" already-in-chain @nh-leg-add=${() => ctx.setLog("nh-leg-add: E-1")}></nh-leg-card>
          <nh-leg-card leg-id="L-0" loading></nh-leg-card>
        </div>
      </div>
    `;
  }

  if (activeId === "error-script-dialog") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">KỊCH BẢN XỬ LÝ LỖI 6 LỚP (§P)</h3>
        <div class="sc-row">
          <nh-button variant="primary" label="Mở cấu hình kịch bản lỗi Leg A-1" @nh-click=${() => ctx.updateState({ scriptDlgOpen: true })}></nh-button>
          <span class="sc-caption">Preset hiện tại: <strong>${ctx.scriptPreset}</strong></span>
        </div>
        <nh-error-script-dialog
          ?open=${ctx.scriptDlgOpen}
          leg-id="A-1"
          provider-label="Anthropic Direct"
          model-id="claude-sonnet-4"
          .preset=${ctx.scriptPreset}
          .script=${ctx.scriptMap}
          .otherLegs=${[{ legId: "B-1", label: "OpenAI GPT-4o (Kiên trì)", preset: "persistent", script: {} }]}
          @nh-close=${() => ctx.updateState({ scriptDlgOpen: false })}
          @nh-save-script=${(e: CustomEvent) => {
            ctx.updateState({ scriptPreset: e.detail.preset, scriptMap: e.detail.script, scriptDlgOpen: false });
            ctx.setLog(`nh-save-script: leg=${e.detail.legId}, preset=${e.detail.preset}`);
            ctx.pushToast({ variant: "success", title: "Đã lưu kịch bản lỗi (bản nháp)" });
          }}
        ></nh-error-script-dialog>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "external-link") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">ĐỐI LẬP — URL HỢP LỆ VS URL RỖNG / KHÔNG AN TOÀN (ĐỒNG BỘ ẨN)</h3>
        <div class="sc-grid-2">
          <div class="sc-card">
            <nh-external-link href="https://console.anthropic.com/settings/billing" label="Mở trang nạp tiền Anthropic"></nh-external-link>
            <div style="margin-top:0.5rem;"><nh-external-link size="md" href="https://platform.openai.com/usage" label="Kiểm tra usage (md)"></nh-external-link></div>
          </div>
          <div class="sc-card">
            <span class="sc-caption">Bên dưới có 2 thẻ link với href="javascript:alert(1)" và href="" — cả hai đều tự ẩn hoàn toàn:</span>
            <nh-external-link href="javascript:alert(1)" label="Nguy hiểm"></nh-external-link>
            <nh-external-link href="" label="Rỗng"></nh-external-link>
          </div>
        </div>
      </div>
    `;
  }

  if (activeId === "masked-secret") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">SECRET (XÁC NHẬN 30S) VS TOKEN (BẬT/TẮT NGAY) VS INPUT</h3>
        <div class="sc-grid-2">
          <div class="sc-card">
            <div class="sc-caption" style="margin-bottom:0.375rem;">API Key (kind="secret" — mở dialog xác nhận)</div>
            <nh-masked-secret kind="secret" label="API Key A-1" value="sk-ant-api03-demo-9876543210abcd" @nh-secret-copy=${() => ctx.setLog("nh-secret-copy: API Key A-1")}></nh-masked-secret>
          </div>
          <div class="sc-card">
            <div class="sc-caption" style="margin-bottom:0.375rem;">Client Token (kind="token" — hiện tức thì)</div>
            <nh-masked-secret kind="token" label="Token Cursor" value="nhc_cursor_token_demo_4321"></nh-masked-secret>
          </div>
        </div>
        <div class="sc-section" style="margin-top:0.75rem;">
          <nh-masked-secret kind="input" label="Nhập API Key mới" value="sk-live-input-test" placeholder="Dán key mới..."></nh-masked-secret>
        </div>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "danger-zone") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">ĐỐI LẬP — ĐANG MỞ KHÓA VS ĐANG BỊ KHÓA RÀNG BUỘC</h3>
        <div class="sc-grid-2">
          <nh-danger-zone
            heading="Xóa provider dự phòng"
            description="Gỡ provider và tất cả key liên kết khỏi catalog."
            action-label="Xóa provider"
            confirm-heading="Xóa vĩnh viễn provider?"
            confirm-body="Provider này không còn phục vụ route nào. Thao tác không thể hoàn tác."
            @nh-danger-confirm=${() => {
              ctx.setLog("nh-danger-confirm: Đã xác nhận xóa!");
              ctx.pushToast({ variant: "info", title: "Demo: đã nhận nh-danger-confirm" });
            }}
          ></nh-danger-zone>
          <nh-danger-zone
            heading="Xóa provider chính"
            description="Thao tác bị khóa khi vẫn còn leg đang phục vụ route đang chạy."
            action-label="Xóa provider"
            locked
            lock-reason="Còn 2 leg (A-1, A-2) đang nằm trong template Chuẩn."
          ></nh-danger-zone>
        </div>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  if (activeId === "quota-bar") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">ĐỐI LẬP — ĐÃ BIẾT HẠN MỨC (<85%, ≥85%, 100%) VS KHÔNG RÕ</h3>
        <div class="sc-grid-2">
          <div class="sc-card" style="display:flex;flex-direction:column;gap:0.75rem;">
            <nh-quota-bar label="Ngân sách tháng (bình thường)" used="42" limit="100" unit="USD" reset-text="Còn 14 ngày đến chu kỳ mới"></nh-quota-bar>
            <nh-quota-bar label="Sắp chạm ngưỡng (90%)" used="90" limit="100" unit="USD" reset-text="Cảnh báo ≥ 85%"></nh-quota-bar>
            <nh-quota-bar label="Vượt hạn mức (100%)" used="105" limit="100" unit="USD"></nh-quota-bar>
          </div>
          <div class="sc-card">
            <nh-quota-bar label="Gói Claude Max (Subscription)" unknown reset-text="Theo dõi thủ công trên trang tài khoản"></nh-quota-bar>
          </div>
        </div>
      </div>
    `;
  }

  if (activeId === "oauth-row") {
    return html`
      <div class="sc-section">
        <h3 class="sc-section-title">CÁC TRẠNG THÁI OAUTH (KHÔNG CÓ TRƯỜNG SECRET)</h3>
        <div style="display:flex;flex-direction:column;gap:0.5rem;">
          <nh-oauth-row provider-name="Anthropic OAuth" account-email="team-ops@nhrouter.dev" status="connected" expires-text="Còn 18 ngày" @nh-oauth-action=${(e: CustomEvent) => ctx.setLog(`nh-oauth-action: ${e.detail.action}`)}></nh-oauth-row>
          <nh-oauth-row provider-name="Google Gemini" account-email="dev@nhrouter.dev" status="expiring" expires-text="Sắp hết hạn sau 2 giờ" @nh-oauth-action=${(e: CustomEvent) => ctx.setLog(`nh-oauth-action: ${e.detail.action}`)}></nh-oauth-row>
          <nh-oauth-row provider-name="OpenAI Codex" account-email="expired@nhrouter.dev" status="expired" @nh-oauth-action=${(e: CustomEvent) => ctx.setLog(`nh-oauth-action: ${e.detail.action}`)}></nh-oauth-row>
          <nh-oauth-row provider-name="Claude Code OAuth" status="disconnected" @nh-oauth-action=${(e: CustomEvent) => ctx.setLog(`nh-oauth-action: ${e.detail.action}`)}></nh-oauth-row>
        </div>
        <div class="sc-log" aria-live="polite">${ctx.eventLog}</div>
      </div>
    `;
  }

  return html`<p>${icons.info(14)} Không tìm thấy preview cho ${activeId}</p>`;
}
