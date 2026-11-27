import { LitElement, html, nothing } from "lit";
import { customElement, property, state } from "lit/decorators.js";
import { icons } from "../../../lib/icons";
import "../../common/button";
import "../../common/popover";

export function hashTagColorIndex(tag: string): number {
  let h = 2166136261;
  for (let i = 0; i < tag.length; i += 1) {
    h ^= tag.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h) % 8;
}

@customElement("nh-tag-chip")
export class NhTagChip extends LitElement {
  @property({ type: String }) mode: "chip" | "bar" = "chip";
  @property({ type: String }) label = "";
  @property({ type: Boolean }) removable = false;
  @property({ type: Boolean }) clickable = false;
  @property({ attribute: false }) tags: string[] = [];
  @property({ attribute: false }) availableTags: string[] = [];
  @property({ type: Boolean }) readonly = false;

  @state() private _newTag = "";

  protected createRenderRoot() {
    return this;
  }

  private _emitAdd(tag: string): void {
    const clean = tag.trim();
    if (!clean) return;
    this.dispatchEvent(new CustomEvent("nh-tag-add", { bubbles: true, detail: { tag: clean } }));
    this._newTag = "";
  }

  private _emitRemove(tag: string): void {
    this.dispatchEvent(new CustomEvent("nh-tag-remove", { bubbles: true, detail: { tag } }));
  }

  private _emitClick(e: Event, tag: string): void {
    e.stopPropagation();
    this.dispatchEvent(new CustomEvent("nh-tag-click", { bubbles: true, detail: { tag } }));
  }

  private _renderChip(tag: string, canRemove: boolean, allowClick = false) {
    const idx = hashTagColorIndex(tag);
    if (allowClick && !canRemove) {
      return html`<button
        type="button"
        class=${`nh-tag-chip nh-tag-chip--clickable`}
        title=${`Lọc theo tag "${tag}"`}
        @click=${(e: Event) => this._emitClick(e, tag)}
      >
        <span class=${`nh-tag-chip__dot nh-tag-chip__dot--${idx}`} aria-hidden="true"></span>
        <span>${tag}</span>
      </button>`;
    }
    return html`<span
      class=${`nh-tag-chip${allowClick ? " nh-tag-chip--clickable" : ""}`}
      @click=${allowClick ? (e: Event) => this._emitClick(e, tag) : nothing}
    >
      <span class=${`nh-tag-chip__dot nh-tag-chip__dot--${idx}`} aria-hidden="true"></span>
      <span>${tag}</span>
      ${canRemove
        ? html`<button
            type="button"
            class="nh-tag-chip__remove"
            aria-label=${`Gỡ tag ${tag}`}
            @click=${(e: Event) => {
              e.stopPropagation();
              this._emitRemove(tag);
            }}
          >
            ${icons.x(11)}
          </button>`
        : nothing}
    </span>`;
  }

  render() {
    if (this.mode === "chip") {
      if (!this.label) return nothing;
      return this._renderChip(this.label, this.removable && !this.readonly, true);
    }

    const mergedOptions = Array.from(new Set([...this.availableTags, ...this.tags])).sort((a, b) =>
      a.localeCompare(b, "vi"),
    );

    const pickerBody = html`<div class="nh-tag-chip__picker">
      <div class="nh-tag-chip__pick-list">
        ${mergedOptions.length === 0
          ? html`<span style="font-size: var(--text-2xs); color: var(--muted); padding: 0.25rem 0.5rem;">Chưa có tag nào</span>`
          : mergedOptions.map((opt) => {
              const active = this.tags.includes(opt);
              const idx = hashTagColorIndex(opt);
              return html`<button
                type="button"
                class="nh-tag-chip__pick-item"
                role="menuitemcheckbox"
                aria-checked=${String(active)}
                @click=${() => (active ? this._emitRemove(opt) : this._emitAdd(opt))}
              >
                <span class="nh-tag-chip__pick-left">
                  <span class=${`nh-tag-chip__dot nh-tag-chip__dot--${idx}`} aria-hidden="true"></span>
                  <span>${opt}</span>
                </span>
                ${active ? html`<span aria-hidden="true">${icons.check(13)}</span>` : nothing}
              </button>`;
            })}
      </div>
      <div class="nh-tag-chip__create">
        <input
          type="text"
          class="nh-tag-chip__create-input"
          placeholder="Tên tag mới..."
          aria-label="Tên tag mới"
          .value=${this._newTag}
          @input=${(e: Event) => { this._newTag = (e.target as HTMLInputElement).value; }}
          @keydown=${(e: KeyboardEvent) => {
            if (e.key === "Enter" && !e.isComposing) {
              e.preventDefault();
              this._emitAdd(this._newTag);
            }
          }}
        />
        <nh-button
          size="sm"
          variant="secondary"
          label="Thêm"
          ?disabled=${!this._newTag.trim()}
          @nh-click=${() => this._emitAdd(this._newTag)}
        ></nh-button>
      </div>
    </div>`;

    return html`<div class="nh-tag-chip__bar">
      ${this.tags.map((t) => this._renderChip(t, !this.readonly))}
      ${!this.readonly
        ? html`<nh-popover
            mode="dropdown"
            trigger-label="+ Tag"
            trigger-size="sm"
            placement="bottom-start"
            .body=${pickerBody}
          ></nh-popover>`
        : nothing}
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-tag-chip": NhTagChip;
  }
}
