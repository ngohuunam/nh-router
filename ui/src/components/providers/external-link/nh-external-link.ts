import { LitElement, html, nothing } from "lit";
import { customElement, property } from "lit/decorators.js";
import { icons } from "../../../lib/icons";

export function normalizeSafeExternalUrl(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

@customElement("nh-external-link")
export class NhExternalLink extends LitElement {
  @property({ type: String }) href = "";
  @property({ type: String }) label = "";
  @property({ type: String }) size: "sm" | "md" = "sm";

  protected createRenderRoot() {
    return this;
  }

  render() {
    const safeUrl = normalizeSafeExternalUrl(this.href);
    if (!safeUrl) return nothing;
    const text = this.label || safeUrl;

    return html`<a
      class=${`nh-external-link ${this.size === "md" ? "nh-external-link--md" : ""}`}
      href=${safeUrl}
      target="_blank"
      rel="noopener noreferrer"
    >
      <span>${text}</span>
      <span class="nh-external-link__icon" aria-hidden="true">${icons.externalLink(13)}</span>
      <span class="sr-only"> (mở tab mới)</span>
    </a>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-external-link": NhExternalLink;
  }
}
