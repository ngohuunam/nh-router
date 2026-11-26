function attachChainDrag(
  downEv: PointerEvent,
  chainEl: HTMLElement,
  handleSelector: string,
  onSlotResolved: (draggedItem: HTMLElement, oldIdx: number, finalIdx: number) => void,
): () => void {
  const handle = (downEv.target as HTMLElement | null)?.closest(handleSelector);
  if (!handle) return () => {};
  const draggedItem = handle.closest<HTMLElement>(".nh-studio-chain-item");
  if (!draggedItem) return () => {};

  downEv.preventDefault();
  const startX = downEv.clientX;
  const startY = downEv.clientY;
  const items = Array.from(chainEl.querySelectorAll<HTMLElement>(".nh-studio-chain-item"));
  const rects = items.map((el) => el.getBoundingClientRect());
  draggedItem.style.position = "relative";
  draggedItem.style.zIndex = "5";

  const onMove = (moveEv: PointerEvent) => {
    const dx = moveEv.clientX - startX;
    const dy = moveEv.clientY - startY;
    draggedItem.style.transform = `translate(${Math.round(dx)}px, ${Math.round(dy)}px)`;
  };

  const cleanup = () => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    draggedItem.style.transform = "";
    draggedItem.style.position = "";
    draggedItem.style.zIndex = "";
  };

  const onUp = (upEv: PointerEvent) => {
    cleanup();

    const oldIdx = items.indexOf(draggedItem);
    let slot = items.length;
    const bandMatch = rects.some((r) => upEv.clientY >= r.top && upEv.clientY <= r.bottom);
    for (let i = 0; i < rects.length; i += 1) {
      const r = rects[i];
      if (bandMatch && upEv.clientY < r.top) {
        slot = i;
        break;
      }
      if (bandMatch && upEv.clientY > r.bottom) continue;
      if (upEv.clientX < r.left + r.width / 2) {
        slot = i;
        break;
      }
    }
    if (oldIdx < 0 || slot === oldIdx || slot === oldIdx + 1) return;

    const finalIdx = slot > oldIdx ? slot - 1 : slot;
    onSlotResolved(draggedItem, oldIdx, finalIdx);
  };

  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  window.addEventListener("pointercancel", onUp);
  return cleanup;
}

export function handleChainPointerDown(
  downEv: PointerEvent,
  chainEl: HTMLElement,
  onReorder: (legId: string, targetIndex: number) => void,
): () => void {
  const draggedItem = (downEv.target as HTMLElement | null)?.closest(".nh-leg-card__handle")?.closest<HTMLElement>(".nh-studio-chain-item");
  const card = draggedItem?.querySelector<HTMLElement & { legId?: string }>("nh-leg-card");
  const legId = card?.getAttribute("leg-id") || card?.legId || "";
  if (!legId) return () => {};
  return attachChainDrag(downEv, chainEl, ".nh-leg-card__handle", (_item, _oldIdx, finalIdx) => {
    onReorder(legId, finalIdx);
  });
}

export function handleChainItemPointerDown(
  downEv: PointerEvent,
  chainEl: HTMLElement,
  onReorderIndex: (fromIndex: number, toIndex: number) => void,
): () => void {
  return attachChainDrag(downEv, chainEl, ".nh-leg-card__handle, .nh-chain-node__handle", (_item, oldIdx, finalIdx) => {
    onReorderIndex(oldIdx, finalIdx);
  });
}
