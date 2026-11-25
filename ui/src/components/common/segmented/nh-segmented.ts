import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";

export type NhSegmentedVariant = "default" | "allow-block";
export type NhSegmentedSize = "md" | "sm";
export type NhSegmentedTone = "accent" | "allow" | "block";

export interface NhSegmentedOption {
  value: string;
  label: string;
  disabled?: boolean;
  tone?: NhSegmentedTone;
}

const DEFAULT_ALLOW_BLOCK_OPTIONS: NhSegmentedOption[] = [
  { value: "allow", label: "Allow", tone: "allow" },
  { value: "block", label: "Block", tone: "block" },
];

@customElement("nh-segmented")
export class NhSegmented extends LitElement {
  @property({ type: String }) variant: NhSegmentedVariant = "default";
  @property({ attribute: false }) options: NhSegmentedOption[] = [];
  @property({ type: String }) value = "";
  @property({ type: String }) label = "";
  @property({ type: String }) hint = "";
  @property({ type: Boolean }) disabled = false;
  @property({ type: String }) size: NhSegmentedSize = "md";
  @property({ type: Boolean, attribute: "allow-unmatched" }) allowUnmatched = false;

  protected createRenderRoot() {
    return this;
  }

  private get _resolvedOptions(): NhSegmentedOption[] {
    if (this.options.length > 0) return this.options;
    return this.variant === "allow-block" ? DEFAULT_ALLOW_BLOCK_OPTIONS : [];
  }

  private get _selectedIndex(): number {
    const opts = this._resolvedOptions;
    if (opts.length === 0) return -1;
    const idx = opts.findIndex((o) => o.value === this.value);
    if (idx >= 0) return idx;
    return this.allowUnmatched ? -1 : 0;
  }

  private _selectOption(option: NhSegmentedOption, previousValue: string) {
    if (this.disabled || option.disabled) return;
    if (option.value === previousValue) return;
    this.value = option.value;
    this.dispatchEvent(
      new CustomEvent("nh-change", {
        bubbles: true,
        detail: {
          value: option.value,
          previousValue,
          option,
        },
      })
    );
  }

  private _handleKeydown(e: KeyboardEvent, currentIndex: number) {
    if (this.disabled) return;
    const opts = this._resolvedOptions;
    if (opts.length === 0) return;

    let step = 0;
    let targetIndex = -1;

    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      step = 1;
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      step = -1;
    } else if (e.key === "Home") {
      targetIndex = opts.findIndex((o) => !o.disabled);
    } else if (e.key === "End") {
      for (let i = opts.length - 1; i >= 0; i -= 1) {
        if (!opts[i]?.disabled) {
          targetIndex = i;
          break;
        }
      }
    } else {
      return;
    }

    e.preventDefault();

    if (step !== 0) {
      for (let offset = 1; offset <= opts.length; offset += 1) {
        const idx = (currentIndex + step * offset + opts.length) % opts.length;
        if (!opts[idx]?.disabled) {
          targetIndex = idx;
          break;
        }
      }
    }

    if (targetIndex < 0) return;
    const nextOpt = opts[targetIndex];
    if (!nextOpt) return;

    const selectedIdx = this._selectedIndex;
    const prevValue = selectedIdx >= 0
      ? (opts[selectedIdx]?.value ?? "")
      : (this.allowUnmatched ? this.value : "");
    this._selectOption(nextOpt, prevValue);

    const buttons = this.querySelectorAll<HTMLButtonElement>('[role="radio"]');
    buttons[targetIndex]?.focus();
  }

  private _itemClasses(opt: NhSegmentedOption, selected: boolean): string {
    const classes = ["nh-segmented__item"];
    if (!selected) return classes.join(" ");

    if (this.variant === "allow-block") {
      const tone = opt.tone ?? (opt.value === "block" ? "block" : "allow");
      classes.push(tone === "block" ? "nh-segmented__item--block" : "nh-segmented__item--allow");
    } else {
      classes.push("nh-segmented__item--selected");
    }
    return classes.join(" ");
  }

  private _renderCue(opt: NhSegmentedOption, selected: boolean) {
    if (!selected || this.variant !== "allow-block") return nothing;
    const tone = opt.tone ?? (opt.value === "block" ? "block" : "allow");
    const symbol = tone === "block" ? "✕" : "✓";
    return html`<span class="nh-segmented__cue" aria-hidden="true">${symbol}</span>`;
  }

  render() {
    const opts = this._resolvedOptions;
    const selectedIdx = this._selectedIndex;
    const selectedValue = selectedIdx >= 0
      ? (opts[selectedIdx]?.value ?? "")
      : (this.allowUnmatched ? this.value : "");
    const firstEnabledIdx = opts.findIndex((o) => !o.disabled);
    const fallbackToFirst = selectedIdx < 0 || Boolean(opts[selectedIdx]?.disabled);

    const rootClasses = [
      "nh-segmented",
      this.variant === "allow-block" ? "nh-segmented--allow-block" : "",
      this.size === "sm" ? "nh-segmented--sm" : "",
    ]
      .filter(Boolean)
      .join(" ");

    return html`
      <div class=${rootClasses}>
        <div
          class="nh-segmented__group"
          role="radiogroup"
          aria-label=${this.label || "Lựa chọn"}
          aria-disabled=${this.disabled ? "true" : nothing}
        >
          ${opts.map((opt, idx) => {
            const selected = idx === selectedIdx;
            const isDisabled = this.disabled || Boolean(opt.disabled);
            const tabIdx =
              isDisabled
                ? -1
                : selected || (fallbackToFirst && idx === firstEnabledIdx)
                  ? 0
                  : -1;

            return html`
              <button
                type="button"
                role="radio"
                class=${this._itemClasses(opt, selected)}
                aria-checked=${selected ? "true" : "false"}
                tabindex=${tabIdx}
                ?disabled=${isDisabled}
                @click=${() => this._selectOption(opt, selectedValue)}
                @keydown=${(e: KeyboardEvent) => this._handleKeydown(e, idx)}
              >
                ${this._renderCue(opt, selected)}
                <span>${opt.label}</span>
              </button>
            `;
          })}
        </div>
        ${this.hint ? html`<span class="nh-segmented__hint">${this.hint}</span>` : nothing}
      </div>
    `;
  }
}
