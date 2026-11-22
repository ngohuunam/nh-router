export function positionPopoverFallback(trigger: HTMLElement, panel: HTMLElement, placement: "bottom-start" | "bottom-end"): void {
  if (typeof CSS !== "undefined" && typeof CSS.supports === "function" && CSS.supports("position-area", "block-end")) {
    return;
  }
  const tr = trigger.getBoundingClientRect();
  const pr = panel.getBoundingClientRect();
  const vw = window.innerWidth || 1024;
  const vh = window.innerHeight || 768;
  const width = pr.width || 220;
  const height = pr.height || 160;

  let top = tr.bottom + 6;
  if (top + height > vh - 8 && tr.top - height - 6 >= 8) {
    top = tr.top - height - 6;
  }
  top = Math.max(8, Math.min(top, vh - height - 8));

  let left = placement === "bottom-end" ? tr.right - width : tr.left;
  left = Math.max(8, Math.min(left, vw - width - 8));

  panel.style.left = `${Math.round(left)}px`;
  panel.style.top = `${Math.round(top)}px`;
}

export function supportsFocusGroup(): boolean {
  return typeof HTMLElement !== "undefined" && "focusGroup" in HTMLElement.prototype;
}

export function supportsInvokerCommands(): boolean {
  return typeof HTMLButtonElement !== "undefined" && "commandForElement" in HTMLButtonElement.prototype;
}

export function supportsInterestFor(): boolean {
  return typeof HTMLButtonElement !== "undefined" && "interestForElement" in HTMLButtonElement.prototype;
}

export function supportsPopoverHint(): boolean {
  if (typeof document === "undefined") return false;
  const probe = document.createElement("div") as HTMLElement & { popover?: string };
  if (!("popover" in probe)) return false;
  probe.popover = "hint";
  return probe.popover === "hint";
}
