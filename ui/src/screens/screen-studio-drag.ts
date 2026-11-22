export function handleChainPointerDown(
  downEv: PointerEvent,
  chainEl: HTMLElement,
  onReorder: (legId: string, targetIndex: number) => void,
): void {
  const handle = (downEv.target as HTMLElement | null)?.closest(".nh-leg-card__drag");
  if (!handle) return;
  const draggedItem = handle.closest<HTMLElement>(".nh-studio-chain-item");
  const legId = draggedItem?.querySelector("nh-leg-card")?.getAttribute("leg-id") ?? "";
  if (!draggedItem || !legId) return;

  downEv.preventDefault();
  const startX = downEv.clientX;
  const items = Array.from(chainEl.querySelectorAll<HTMLElement>(".nh-studio-chain-item"));
  const rects = items.map((el) => el.getBoundingClientRect());
  draggedItem.style.position = "relative";
  draggedItem.style.zIndex = "5";

  const onMove = (moveEv: PointerEvent) => {
    const dx = moveEv.clientX - startX;
    draggedItem.style.transform = `translateX(${Math.round(dx)}px)`;
  };

  const onUp = (upEv: PointerEvent) => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    draggedItem.style.transform = "";
    draggedItem.style.position = "";
    draggedItem.style.zIndex = "";

    const oldIdx = items.indexOf(draggedItem);
    let targetIdx = items.length - 1;
    for (let i = 0; i < rects.length; i += 1) {
      if (upEv.clientX < rects[i].left + rects[i].width / 2) {
        targetIdx = i;
        break;
      }
    }
    if (targetIdx === oldIdx) return;

    const refNode = items[targetIdx > oldIdx ? targetIdx + 1 : targetIdx] ?? null;
    const parentAny = chainEl as HTMLElement & { moveBefore?: (node: Node, child: Node | null) => void };
    try {
      if (typeof parentAny.moveBefore === "function") parentAny.moveBefore(draggedItem, refNode);
      else chainEl.insertBefore(draggedItem, refNode);
    } catch {
      // ignore if DOM moved concurrently
    }
    onReorder(legId, targetIdx > oldIdx ? targetIdx - 1 : targetIdx);
  };

  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  window.addEventListener("pointercancel", onUp);
}
