import { html, nothing } from "lit";
import "../components/common/segmented";
import type { ContinuityForm, Field, Mode, Profile } from "./client-continuity-form";

const modes = [
  { value: "inherit", label: "Kế thừa" },
  { value: "enabled", label: "Bật riêng" },
  { value: "disabled", label: "Tắt riêng" },
];
const sources = {
  client: "Cấu hình riêng của client",
  env_client: "Biến môi trường cho client",
  env_default: "Biến môi trường mặc định",
  system: "Mặc định hệ thống",
};

export function renderPolicy(
  f: ContinuityForm, locked: boolean,
  edit: (update: (form: ContinuityForm) => void) => void, render: () => void,
) {
  const errors = f.errors;
  const input = (key: Field, label: string, hint = "") => html`
    <nh-form-field data-field=${key} name=${key} .label=${label} .hint=${hint}
      ?disabled=${locked} .value=${f.values[key]} .error=${f.touched.has(key) ? errors[key] ?? "" : ""}
      @nh-input=${(e: CustomEvent<{ value: string }>) => edit(form => { form.values[key] = e.detail.value; })}
      @focusout=${() => { f.touched.add(key); render(); }}></nh-form-field>`;
  const current = f.saved;
  const state = current.effective_enabled === null ? "Chưa rõ" : current.effective_enabled ? "Bật" : "Tắt";
  return html`
    <div class="nh-sc-current">Hiện tại: <strong>${state}</strong>
      ${current.policy_source ? ` · ${sources[current.policy_source]}` : nothing}
    </div>
    <div class="nh-sc-row">
      <nh-segmented label="Chế độ bảo vệ phiên" .options=${modes} .value=${f.mode} ?disabled=${locked}
        @nh-change=${(e: CustomEvent<{ value: Mode }>) => edit(form => { form.mode = e.detail.value; })}></nh-segmented>
      <nh-button variant="secondary" size="sm" label="Preset 300 giây" ?disabled=${locked}
        @nh-click=${() => edit(form => form.applyPreset())}></nh-button>
    </div>
    ${f.mode !== "enabled" ? html`<p>${f.mode === "inherit"
      ? "Dùng cấu hình môi trường hoặc mặc định hệ thống. Lưu sẽ xóa cấu hình riêng."
      : "Tắt bảo vệ phiên và heartbeat cho client này, kể cả khi môi trường đã bật."}</p>` : html`
      <div class="nh-sc-grid">
        ${input("client_idle_timeout_s", "Thời gian chờ của client (giây)", "Để trống nếu chưa biết.")}
        ${input("first_content_deadline_s", "Hạn nhận nội dung đầu tiên (giây)")}
        ${input("transport_margin_s", "Đệm truyền tải (giây)", "Chỉ áp dụng khi biết thời gian chờ của client.")}
        ${input("independent_provider_reserve_s", "Dự phòng cho provider độc lập (giây)", "Nhập 0 để không dành thời gian dự phòng.")}
      </div>
      <div class="nh-sc-heartbeat">
        <nh-form-field kind="switch" data-field="heartbeat" label="Heartbeat SSE" .checked=${f.heartbeat}
          ?disabled=${locked} @nh-change=${(e: CustomEvent<{ checked: boolean }>) => edit(form => {
            form.heartbeat = e.detail.checked;
            if (form.heartbeat && form.values.heartbeat_s === "0") form.values.heartbeat_s = "15";
          })}></nh-form-field>
        ${f.heartbeat ? input("heartbeat_s", "Chu kỳ heartbeat (giây)") : nothing}
        <p>Chỉ bật nếu client hỗ trợ chú thích SSE <code>: keepalive</code>. Heartbeat không gia hạn deadline
          và không rút ngắn thời gian chờ ở chế độ buffered.</p>
      </div>
      <details>
        <summary>Nâng cao</summary>
        <div class="nh-sc-grid">
          ${input("header_deadline_s", "Hạn nhận tiêu đề HTTP (giây)")}
          ${input("hard_deadline_s", "Hạn tối đa toàn yêu cầu (giây)")}
          ${input("idle_s", "Thời gian chờ giữa các lần nhận (giây)")}
          ${input("max_dispatches", "Số lần gửi tối đa (1–24)")}
        </div>
      </details>
      ${Object.values(errors).length ? html`<p class="nh-sc-invalid">${Object.values(errors)[0]}</p>` : nothing}
    `}`;
}

const seconds = (value: number) => Number(value.toPrecision(12)).toLocaleString("vi-VN", { maximumSignificantDigits: 12 });

export function renderPreview(profile: Profile, dirty: boolean) {
  const { effective_policy: p, derived_deadlines: d } = profile;
  const spans = d ? [
    { title: "Tuyến chính", start: 0, end: d.primary_s, color: "var(--accent)" },
    { title: "Dự phòng", start: d.primary_s, end: d.first_s, color: "var(--cache)" },
    { title: "Đệm", start: d.first_s, end: d.first_s + d.margin_s, color: "var(--warning)" },
  ].filter(s => s.end > s.start) : [];
  return html`
    <div class="nh-sc-row">
      <strong>${dirty ? "Dự kiến sau khi lưu" : "Đang áp dụng"}</strong>
      ${profile.policy_source ? html`<span>${sources[profile.policy_source]}</span>` : nothing}
    </div>
    ${!p || !d ? "Chưa có thông tin từ Router." : !profile.effective_enabled ? "Bảo vệ phiên đang tắt." : html`
      <div class="nh-sc-track" aria-hidden="true">
        ${spans.map(s => html`<span style=${`flex:${s.end - s.start};background:${s.color}`}></span>`)}
      </div>
      <div class="nh-sc-ranges">
        ${spans.map(s => html`<span style=${`--sc-color:${s.color}`}>${s.title}
          <strong>${seconds(s.start)}–${seconds(s.end)} giây</strong></span>`)}
      </div>
      <p>Đây là các mốc dự kiến. Chỉ có thể chuyển tuyến khi có provider dự phòng độc lập đủ điều kiện.</p>
      <p>Tiêu đề HTTP ${seconds(d.header_s)} giây · Chờ ${seconds(d.idle_s)} giây · Trần ${seconds(d.hard_s)} giây
        · Tối đa ${p.max_dispatches} lần gửi · Heartbeat ${p.heartbeat_s ? `${seconds(p.heartbeat_s)} giây` : "tắt"}</p>`}
    ${profile.validation_warnings.map(w => html`<nh-note-box variant="warning" .message=${w}></nh-note-box>`)}
  `;
}
