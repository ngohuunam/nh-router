import { html, nothing } from "lit";
import "../components/common/segmented";
import type { ContinuityForm, Field, Limits, Mode, Profile } from "./client-continuity-form";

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

const labels = { direct: "Trực tiếp", buffered: "Giữ đến khi hoàn tất", legacy: "Cấu hình cũ" };
const deliveryOptions = [{ value: "direct", label: labels.direct }, { value: "buffered", label: labels.buffered }];
const scopeOptions = [{ value: "all", label: "Tất cả Provider" }, { value: "selected", label: "Chọn Provider" }];
type Edit = (update: (form: ContinuityForm) => void) => void;

function renderDelivery(f: ContinuityForm, locked: boolean, edit: Edit) {
  const legacy = f.saved.mode === "enabled" && !f.saved.configured_policy.stream;
  const catalog = new Set(f.saved.effective_streams?.map(row => row.provider_id));
  const providers = new Set([...catalog, ...(f.saved.configured_policy.stream?.provider_ids ?? [])]);
  return html`<div class="nh-sc-row">
    <strong>Cách trả kết quả stream</strong>
    <nh-segmented label="Cách trả kết quả stream" .value=${f.delivery} ?disabled=${locked}
      .options=${legacy ? [{ value: "legacy", label: labels.legacy }, ...deliveryOptions] : deliveryOptions}
      @nh-change=${(e: CustomEvent<{ value: ContinuityForm["delivery"] }>) => edit(form => { form.delivery = e.detail.value; })}>
    </nh-segmented>
  </div>
  ${f.delivery === "legacy" ? html`<p>Giữ cờ đệm của từng Provider khi sửa thời gian. Chọn cách trả mới để thay cờ cũ cho client này.</p>`
    : f.delivery === "direct" ? html`<p>Phát dần nội dung. Khi đã phát, Router không thử lại nếu luồng bị ngắt.</p>` : html`
    <p>Chờ kết quả hoàn chỉnh, kể cả nội dung suy luận và lệnh gọi công cụ. Ngoài phạm vi đã chọn, Router phát trực tiếp nếu không có quy tắc quản trị khớp.</p>
    <nh-segmented label="Phạm vi giữ kết quả" .options=${scopeOptions} .value=${f.scoped ? "selected" : "all"}
      ?disabled=${locked} @nh-change=${(e: CustomEvent<{ value: string }>) => edit(form => { form.scoped = e.detail.value === "selected"; })}>
    </nh-segmented>
    ${f.scoped ? html`<fieldset class="nh-sc-providers">
      <legend>Chọn ít nhất một Provider</legend>
      <div>${[...providers].map(id => html`<nh-form-field kind="checkbox" name="provider_ids" data-provider=${id}
        .label=${catalog.has(id) ? id : `${id} (ngoài danh mục)`} .checked=${f.providers.has(id)} ?disabled=${locked}
        @nh-change=${(e: CustomEvent<{ checked: boolean }>) => edit(form => {
          if (e.detail.checked) form.providers.add(id);
          else form.providers.delete(id);
        })}></nh-form-field>`)}</div>
      ${!providers.size ? html`<p>Chưa có Provider trong danh mục.</p>` : nothing}
    </fieldset>` : nothing}`}`;
}

export function renderPolicy(
  f: ContinuityForm, locked: boolean,
  edit: Edit, render: () => void,
) {
  const errors = f.errors;
  const input = (key: Field, label: string, hint = "") => html`
    <nh-form-field data-field=${key} name=${key} .label=${label} .hint=${hint}
      ?disabled=${locked} .value=${f.values[key]} .error=${f.touched.has(key) ? errors[key] ?? "" : ""}
      @nh-input=${(e: CustomEvent<{ value: string }>) => edit(form => { form.values[key] = e.detail.value; })}
      @focusout=${() => { f.touched.add(key); render(); }}></nh-form-field>`;
  const current = f.saved;
  const canMigrate = current.mode === "enabled" && !current.configured_policy.stream && current.effective_streams?.some(r => r.source === "provider_toggle");
  const oldDisabled = current.mode === "disabled" && !current.configured_policy.stream && !f.retireLegacy;
  const state = current.effective_enabled === null ? "Chưa rõ" : current.effective_enabled ? "Bật" : "Tắt";
  return html`
    <div class="nh-sc-current">Hiện tại: <strong>${state}</strong>
      ${current.policy_source ? ` · ${sources[current.policy_source]}` : nothing}
    </div>
    ${!f.dirty && (canMigrate || f.undo) ? html`<div class="nh-sc-row">
      ${canMigrate
        ? html`<nh-button variant="secondary" size="sm" label="Xem trước chuyển đổi" ?disabled=${locked}
          @nh-click=${() => edit(form => { form.action = { migrate_stream: true }; })}></nh-button>` : nothing}
      ${f.undo ? html`<nh-button variant="secondary" size="sm" label="Hoàn tác lần lưu trước" ?disabled=${locked}
        @nh-click=${() => edit(form => { form.action = { restore: f.undo! }; })}></nh-button>` : nothing}
    </div>` : nothing}
    <div class="nh-sc-row">
      <nh-segmented label="Chế độ bảo vệ phiên" .options=${modes} .value=${f.mode} ?disabled=${locked}
        @nh-change=${(e: CustomEvent<{ value: Mode }>) => edit(form => { form.mode = e.detail.value; })}></nh-segmented>
      <nh-button variant="secondary" size="sm" label="Preset 300 giây" ?disabled=${locked}
        @nh-click=${() => edit(form => form.applyPreset())}></nh-button>
    </div>
    ${f.mode === "inherit" ? html`<p>Dùng cấu hình môi trường hoặc mặc định hệ thống. Lưu sẽ xóa cấu hình riêng.</p>`
      : f.mode === "disabled" ? oldDisabled ? html`<p>Hồ sơ cũ đã tắt bảo vệ phiên nhưng vẫn cho phép dùng cờ đệm của Provider.</p>
        <nh-button variant="secondary" label="Tắt đệm cũ cho client này" ?disabled=${locked}
          @nh-click=${() => edit(form => { form.retireLegacy = true; })}></nh-button>`
        : html`<p>Tắt bảo vệ phiên, heartbeat và cờ đệm cũ cho client này. Quy tắc quản trị khớp vẫn áp dụng.</p>` : html`
      ${renderDelivery(f, locked, edit)}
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

function limits(row: Limits) {
  const source = row.source === "provider_toggle" ? "Cấu hình cũ của Provider" : row.source === "profile" ? "Hồ sơ"
    : row.source === "default" ? "Mặc định" : `Quản trị (${row.source})`;
  return html`${labels[row.mode]} · ${source} · ${row.first_s == null ? "Không đặt hạn đầu" : `Hạn đầu ${seconds(row.first_s)} giây`}
    · Tối đa ${row.max_dispatches} lượt${row.max_bytes == null ? nothing : ` · ${row.max_bytes.toLocaleString("vi-VN")} byte`}
    · USER_INACTIVE → ${row.user_inactive === "stop" ? "Dừng" : "Error Script"}
    ${row.attempt_cap_s == null ? nothing : html`<br>Trần mỗi lần thử ${seconds(row.attempt_cap_s)} giây
      ${row.provider_cap_s == null ? nothing : ` · Provider ${seconds(row.provider_cap_s)} giây`}
      ${row.leg_cap_s == null ? nothing : ` · Leg ${seconds(row.leg_cap_s)} giây`}`}`;
}

function renderStreams(profile: Profile) {
  const rows = profile.effective_streams ?? [];
  const stream = profile.effective_policy?.stream;
  const decisions = {
    convert: "Chỉ chuyển các Provider đã bật đệm. Kiểm tra các giới hạn mới trước khi lưu.",
    keep_admin: `Giữ quy tắc quản trị ${profile.retained_rules?.join(", ")}. Không chuyển đổi tự động.`,
    keep_legacy: "Giữ cấu hình cũ. Không có Provider phù hợp để chuyển đổi.",
    already_migrated: "Hồ sơ đã chuyển đổi.",
  };
  return html`
    ${profile.decision ? html`<strong>${decisions[profile.decision]}</strong>` : nothing}
    ${stream && profile.effective_enabled ? html`<strong>Stream · ${labels[stream.mode]}
      ${stream.mode === "buffered" ? ` · ${stream.provider_ids?.join(", ") ?? "Tất cả Provider"}` : nothing}</strong>` : nothing}
    ${rows.some(r => r.source === "provider_toggle") ? html`<nh-note-box variant="warning"
      message="Cấu hình cũ của Provider vẫn bật đệm trên một số tuyến, kể cả khi bảo vệ phiên tắt."></nh-note-box>` : nothing}
    ${rows.some(r => r.max_dispatches < 3) || (profile.effective_enabled && (profile.effective_policy?.max_dispatches ?? 3) < 3)
      ? html`<nh-note-box variant="warning" message="Có thể thiếu lượt dự phòng. Cần ít nhất 3 lượt để gửi lần đầu, thử lại cùng cặp và chuyển tuyến. Với 2 lượt, lỗi tạm thời ưu tiên thử lại cùng cặp."></nh-note-box>` : nothing}
    ${rows.length ? html`<details>
      <summary>Giới hạn từng tuyến (${rows.length}) · Danh mục r${profile.catalog_revision}</summary>
      <p>Giả sử tuyến này đủ điều kiện đầu tiên. Hạn đầu là hạn nhận nội dung, có thể ngắn hơn mốc của hồ sơ.</p>
      <ul class="nh-sc-routes">${profile.stream_preview ? profile.stream_preview.map(r => html`<li>
        <strong>${r.provider_id} / ${r.leg_id ?? "Chưa có leg"}</strong>
        <p>Trước · ${limits(r.before)}</p><p>Sau · ${limits(r.after)}</p></li>`)
        : rows.map(r => html`<li><strong>${r.provider_id} / ${r.leg_id ?? "Chưa có leg"}</strong><p>${limits(r)}</p></li>`)}</ul>
    </details>` : nothing}
    <p>Giữ kết quả làm tăng thời gian chờ. Mỗi lần gửi lại có thể phát sinh chi phí, kể cả khi không nhận được nội dung.</p>`;
}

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
      <p>Hạn đầu của hồ sơ ${seconds(d.first_s)} giây · Dự phòng ${seconds(d.reserve_s)} giây khi có Provider độc lập đủ điều kiện.
        Giới hạn từng tuyến có thể rút ngắn các mốc này.</p>
      <p>Tiêu đề HTTP ${seconds(d.header_s)} giây · Chờ ${seconds(d.idle_s)} giây · Trần ${seconds(d.hard_s)} giây
        · Tối đa ${p.max_dispatches} lần gửi · Heartbeat ${p.heartbeat_s ? `${seconds(p.heartbeat_s)} giây` : "tắt"}</p>`}
    ${renderStreams(profile)}
    ${profile.validation_warnings.map(w => html`<nh-note-box variant="warning" .message=${w}></nh-note-box>`)}
  `;
}
