import { NhCollapsible as CoreCollapsible } from "@nh/ui/collapsible";
import { getUserStorageKey } from "./ui-state";

/** Persistence decorates connected instances; all consumers share the core tag constructor. */
export const NhCollapsible = CoreCollapsible;
export type NhCollapsible = CoreCollapsible & { storageKey: string };
export type { NhCollapsibleTone, NhCollapsibleVariant } from "@nh/ui/collapsible/class";
const defaults = new WeakMap<CoreCollapsible, boolean>();
function keyFor(el: NhCollapsible): string {
  return el.storageKey || el.getAttribute("storage-key") || "";
}
function restore(el: NhCollapsible): void {
  if (!defaults.has(el)) defaults.set(el, el.open);
  const key = keyFor(el);
  if (!key) return;
  try {
    const saved = localStorage.getItem(getUserStorageKey(`nh_col_${key}`));
    el.open = saved === "1" ? true : saved === "0" ? false : defaults.get(el)!;
  } catch { /* Browser storage can be disabled. */ }
}
function hydrate(root: Node): void {
  if (root instanceof CoreCollapsible) restore(root as NhCollapsible);
  if (root instanceof Element || root instanceof Document) {
    root.querySelectorAll<NhCollapsible>("nh-collapsible").forEach(restore);
  }
}
hydrate(document);
const observer = new MutationObserver((records) => {
  for (const record of records) for (const node of record.addedNodes) hydrate(node);
});
observer.observe(document.documentElement, { childList: true, subtree: true });
window.addEventListener("nh-user-changed", () => document.querySelectorAll<NhCollapsible>("nh-collapsible").forEach(restore));
document.addEventListener("nh-toggle", (event) => {
  if (!(event.target instanceof CoreCollapsible)) return;
  const el = event.target as NhCollapsible;
  const key = keyFor(el);
  if (!key) return;
  try { localStorage.setItem(getUserStorageKey(`nh_col_${key}`), el.open ? "1" : "0"); }
  catch { /* Preserve interaction if storage is unavailable. */ }
}, true);
