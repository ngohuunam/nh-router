type ReorderCallback = (fromIndex: number, toIndex: number) => void;
type DragAxis = "grid" | "horizontal" | "vertical";

function resolveDropIndex(
  point: { x: number; y: number },
  rects: DOMRect[],
  axis: DragAxis,
  draggedIndex: number,
): number {
  const candidates = rects
    .map((rect, index) => ({ rect, index }))
    .filter(({ index }) => index !== draggedIndex);
  if (!candidates.length) return draggedIndex;
  let target = candidates[0]!;
  let best = Number.POSITIVE_INFINITY;
  for (const candidate of candidates) {
    const { rect } = candidate;
    const centerX = rect.left + rect.width / 2;
    const centerY = rect.top + rect.height / 2;
    const sameRowPenalty = axis === "grid" && Math.abs(point.y - centerY) > rect.height / 2 ? rect.height : 0;
    const distance = axis === "vertical" ? Math.abs(point.y - centerY)
      : axis === "horizontal" ? Math.abs(point.x - centerX)
      : Math.abs(point.x - centerX) + Math.abs(point.y - centerY) + sameRowPenalty;
    if (distance < best) { best = distance; target = candidate; }
  }
  const before = axis === "vertical"
    ? point.y < target.rect.top + target.rect.height / 2
    : axis === "horizontal"
      ? point.x < target.rect.left + target.rect.width / 2
    : (Math.abs(point.y - (target.rect.top + target.rect.height / 2)) < target.rect.height / 2
      ? point.x < target.rect.left + target.rect.width / 2
      : point.y < target.rect.top + target.rect.height / 2);
  const targetIndex = target.index;
  if (before) return targetIndex > draggedIndex ? targetIndex - 1 : targetIndex;
  return targetIndex < draggedIndex ? targetIndex + 1 : targetIndex;
}

function attachDrag(
  down: PointerEvent,
  container: HTMLElement,
  options: {
    handleSelector: string;
    itemSelector: string;
    axis: DragAxis;
    onReorder: ReorderCallback;
  },
): () => void {
  if ((down.button ?? 0) !== 0 || down.isPrimary === false) return () => {};
  const handle = (down.target as HTMLElement | null)?.closest<HTMLElement>(options.handleSelector);
  const dragged = handle?.closest<HTMLElement>(options.itemSelector);
  if (!handle || !dragged || !container.contains(dragged)) return () => {};

  const items = Array.from(container.querySelectorAll<HTMLElement>(options.itemSelector));
  const fromIndex = items.indexOf(dragged);
  if (fromIndex < 0) return () => {};
  const pointerId = down.pointerId ?? 1;
  const startX = down.clientX ?? 0;
  const startY = down.clientY ?? 0;
  const originalTransform = dragged.style.transform;
  let lastX = startX;
  let lastY = startY;
  let destination = fromIndex;
  let finished = false;

  down.preventDefault();
  dragged.classList.add("nh-studio-dragging");
  try { handle.setPointerCapture(pointerId); } catch { /* Window listeners remain as fallback. */ }

  const clearMarkers = () => {
    container.querySelectorAll<HTMLElement>("[data-drop-before], [data-drop-after]").forEach((el) => {
      el.removeAttribute("data-drop-before");
      el.removeAttribute("data-drop-after");
    });
  };
  const cleanup = () => {
    if (finished) return;
    finished = true;
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onCancel);
    window.removeEventListener("keydown", onKeyDown);
    handle.removeEventListener("lostpointercapture", onLostCapture);
    dragged.style.transform = originalTransform;
    dragged.classList.remove("nh-studio-dragging");
    clearMarkers();
    try { if (handle.hasPointerCapture(pointerId)) handle.releasePointerCapture(pointerId); } catch { /* Capture can end with the window. */ }
  };
  const updateDrop = () => {
    const rects = items.map((item) => item.getBoundingClientRect());
    destination = resolveDropIndex({ x: lastX, y: lastY }, rects, options.axis, fromIndex);
    clearMarkers();
    if (destination === fromIndex) return;
    const targetIndex = destination > fromIndex ? destination + 1 : destination;
    const target = items[targetIndex] ?? items.at(-1);
    if (!target || target === dragged) return;
    target.setAttribute(destination > fromIndex ? "data-drop-after" : "data-drop-before", "");
  };
  const onMove = (event: PointerEvent) => {
    if ((event.pointerId ?? pointerId) !== pointerId || finished) return;
    lastX = event.clientX ?? lastX;
    lastY = event.clientY ?? lastY;
    const dx = lastX - startX;
    const dy = lastY - startY;
    dragged.style.transform = `translate(${Math.round(dx)}px, ${Math.round(dy)}px)`;
    updateDrop();
    const bounds = container.getBoundingClientRect();
    const edge = Math.min(48, options.axis === "vertical" ? bounds.height / 3 : bounds.width / 3);
    if (options.axis === "vertical") {
      if (lastY < bounds.top + edge) window.scrollBy({ top: -12, behavior: "instant" });
      else if (lastY > bounds.bottom - edge) window.scrollBy({ top: 12, behavior: "instant" });
    } else {
      if (lastY < bounds.top + edge) window.scrollBy({ top: -12, behavior: "instant" });
      else if (lastY > bounds.bottom - edge) window.scrollBy({ top: 12, behavior: "instant" });
    }
  };
  const onUp = (event: PointerEvent) => {
    if ((event.pointerId ?? pointerId) !== pointerId || finished) return;
    lastX = event.clientX ?? lastX;
    lastY = event.clientY ?? lastY;
    updateDrop();
    const toIndex = destination;
    cleanup();
    if (toIndex !== fromIndex) options.onReorder(fromIndex, toIndex);
  };
  const onCancel = (event: PointerEvent) => {
    if ((event.pointerId ?? pointerId) === pointerId) cleanup();
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    cleanup();
    handle.focus({ preventScroll: true });
  };
  const onLostCapture = () => {
    if (!finished) cleanup();
  };
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  window.addEventListener("pointercancel", onCancel);
  window.addEventListener("keydown", onKeyDown);
  handle.addEventListener("lostpointercapture", onLostCapture);
  // The last pointer-up is the only commit point; re-rendering is owned by the caller.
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
  return attachDrag(downEv, chainEl, {
    handleSelector: ".nh-leg-card__handle",
    itemSelector: ".nh-studio-chain-item",
    axis: "horizontal",
    onReorder: (_fromIndex, toIndex) => onReorder(legId, toIndex),
  });
}

export function handleChainItemPointerDown(
  downEv: PointerEvent,
  chainEl: HTMLElement,
  onReorderIndex: ReorderCallback,
): () => void {
  return attachDrag(downEv, chainEl, {
    handleSelector: ".nh-leg-card__handle, .nh-chain-node__handle",
    itemSelector: ".nh-studio-chain-item",
    axis: "grid",
    onReorder: onReorderIndex,
  });
}

export function handleLanePointerDown(
  downEv: PointerEvent,
  container: HTMLElement,
  onReorder: ReorderCallback,
): () => void {
  return attachDrag(downEv, container, {
    handleSelector: ".nh-studio-lane__handle",
    itemSelector: ".nh-studio-lane",
    axis: "vertical",
    onReorder,
  });
}

export function handleKeyItemPointerDown(
  downEv: PointerEvent,
  container: HTMLElement,
  onReorderIndex: ReorderCallback,
): () => void {
  return attachDrag(downEv, container, {
    handleSelector: ".nh-key-item__handle",
    itemSelector: ".nh-key-item[data-cred-id]",
    axis: "vertical",
    onReorder: onReorderIndex,
  });
}
