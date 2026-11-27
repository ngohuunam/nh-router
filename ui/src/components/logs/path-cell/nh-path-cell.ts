import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { ifDefined } from "lit/directives/if-defined.js";

export interface NhPathHop {
  legId: string;
  status?: "ok" | "error" | "cooldown" | "gate-blocked";
  note?: string;
}

@customElement("nh-path-cell")
export class NhPathCell extends LitElement {
  @property({ attribute: false }) hops: NhPathHop[] = [];
  @property({ type: Boolean, attribute: "gate-blocked" }) gateBlocked = false;
  @property({ type: String, attribute: "gate-reason" }) gateReason = "";
  @property({ type: Boolean, attribute: "final-error" }) finalError = false;
  @property({ type: String, attribute: "error-snippet" }) errorSnippet = "";

  protected createRenderRoot() {
    return this;
  }

  private _compactHops(): Array<NhPathHop | { ellipsisCount: number }> {
    if (this.hops.length <= 3) return this.hops;
    return [this.hops[0], { ellipsisCount: this.hops.length - 2 }, this.hops[this.hops.length - 1]];
  }

  private _onHopClick(e: Event, entry: NhPathHop): void {
    e.stopPropagation();
    const legId = entry.legId.replace(/\s*\([^)]*\)\s*$/, "").trim();
    if (!legId) return;
    this.dispatchEvent(
      new CustomEvent("nh-hop-click", {
        bubbles: true,
        detail: { legId, rawLegId: entry.legId, status: entry.status },
      }),
    );
  }

  render() {
    const fullChain = this.hops.map((h) => h.legId).join(" → ");
    if (this.hops.length === 0 && this.gateBlocked) {
      return html`<div class="nh-path-cell" title=${ifDefined(this.gateReason || undefined)}>
        <span class="nh-path-cell__gate">bị cổng chặn${this.gateReason ? ` (${this.gateReason})` : ""}</span>
      </div>`;
    }

    const compact = this._compactHops();
    return html`<div class=${`nh-path-cell ${this.finalError ? "nh-path-cell--final-error" : ""}`} title=${ifDefined(fullChain || undefined)}>
      <div class="nh-path-cell__chain">
        ${compact.length === 0
          ? html`<span class="nh-path-cell__gate">—</span>`
          : compact.map((entry, idx) => {
              const sep = idx > 0 ? html`<span class="nh-path-cell__arrow" aria-hidden="true">→</span>` : nothing;
              if ("ellipsisCount" in entry) {
                return html`${sep}<span class="nh-path-cell__ellipsis" title=${fullChain}>… (+${entry.ellipsisCount})</span>`;
              }
              const mod =
                entry.status === "error"
                  ? "nh-path-cell__hop--error"
                  : entry.status === "cooldown"
                    ? "nh-path-cell__hop--cooldown"
                    : entry.status === "gate-blocked"
                      ? "nh-path-cell__hop--gate"
                      : "";
              const cleanLeg = entry.legId.replace(/\s*\([^)]*\)\s*$/, "").trim();
              return html`${sep}<button
                type="button"
                class=${`nh-path-cell__hop ${mod}`}
                title=${cleanLeg ? `Lọc theo leg ${cleanLeg}` : entry.legId}
                @click=${(e: Event) => this._onHopClick(e, entry)}
              >${entry.legId}</button>`;
            })}
      </div>
      ${this.finalError && this.errorSnippet
        ? html`<div class="nh-path-cell__snippet" title=${this.errorSnippet}>${this.errorSnippet}</div>`
        : nothing}
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-path-cell": NhPathCell;
  }
}
