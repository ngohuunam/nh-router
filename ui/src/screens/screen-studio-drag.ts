export function handleChainPointerDown(
  downEv: PointerEvent,
  chainEl: HTMLElement,
  onReorder: (legId: string, targetIndex: number) => void,
): void {
  const handle = (downEv.target as HTMLElement | null)?.closest(".nh-leg-card__handle");
  if (!handle) return;
  const draggedItem = handle.closest<HTMLElement>(".nh-studio-chain-item");
  const card = draggedItem?.querySelector<HTMLElement & { legId?: string }>("nh-leg-card");
  const legId = card?.getAttribute("leg-id") || card?.legId || "";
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
    let slot = items.length;
    for (let i = 0; i < rects.length; i += 1) {
      if (upEv.clientX < rects[i].left + rects[i].width / 2) {
        slot = i;
        break;
      }
    }
    if (oldIdx < 0 || slot === oldIdx || slot === oldIdx + 1) return;

    const finalIdx = slot > oldIdx ? slot - 1 : slot;
    onReorder(legId, finalIdx);
  };

  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  window.addEventListener("pointercancel", onUp);
}
