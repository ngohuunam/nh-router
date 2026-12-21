import { afterEach, describe, expect, it, vi } from "vitest";
import { handleChainItemPointerDown, handleLanePointerDown } from "../screens/screen-studio-drag";

function pointer(type: string, values: Record<string, unknown> = {}): PointerEvent {
  const event = new Event(type, { bubbles: true, cancelable: true }) as PointerEvent;
  for (const [key, value] of Object.entries({ pointerId: 1, button: 0, isPrimary: true, clientX: 0, clientY: 0, ...values })) {
    Object.defineProperty(event, key, { value });
  }
  Object.defineProperty(event, "preventDefault", { value: vi.fn() });
  return event;
}
function rect(left: number, top: number, width = 100, height = 60): DOMRect {
  return { left, top, right: left + width, bottom: top + height, width, height, x: left, y: top, toJSON: () => ({}) } as DOMRect;
}
function mockPointerCapture(element: HTMLElement) {
  Object.defineProperty(element, "setPointerCapture", { configurable: true, value: vi.fn() });
  Object.defineProperty(element, "hasPointerCapture", { configurable: true, value: vi.fn(() => false) });
  Object.defineProperty(element, "releasePointerCapture", { configurable: true, value: vi.fn() });
}
function makeChain() {
  const chain = document.createElement("div");
  chain.innerHTML = ["L1", "L2", "L3"].map((id) => `<div class="nh-studio-chain-item"><nh-leg-card leg-id="${id}"><button class="nh-leg-card__handle"></button></nh-leg-card></div>`).join("");
  document.body.append(chain);
  chain.querySelectorAll<HTMLElement>(".nh-studio-chain-item").forEach((item, index) => vi.spyOn(item, "getBoundingClientRect").mockReturnValue(rect((index % 2) * 120, Math.floor(index / 2) * 80)));
  const handle = chain.querySelector<HTMLButtonElement>(".nh-leg-card__handle")!;
  mockPointerCapture(handle);
  return { chain, handle };
}
afterEach(() => { document.body.replaceChildren(); vi.restoreAllMocks(); });

describe("Studio drag reorder", () => {
  it("moves a wrapped grid item to the position inferred from row and column", () => {
    const { chain, handle } = makeChain();
    const reorder = vi.fn();
    vi.spyOn(window, "scrollBy").mockImplementation(() => {});
    const down = pointer("pointerdown", { clientX: 10, clientY: 10 });
    handle.dispatchEvent(down);
    handleChainItemPointerDown(down, chain, reorder);
    window.dispatchEvent(pointer("pointermove", { clientX: 190, clientY: 10 }));
    expect(chain.querySelectorAll("[data-drop-before], [data-drop-after]")).toHaveLength(1);
    window.dispatchEvent(pointer("pointerup", { clientX: 190, clientY: 10 }));
    expect(reorder).toHaveBeenCalledWith(0, 1);
    expect(chain.querySelectorAll("[data-drop-before], [data-drop-after]")).toHaveLength(0);
  });
  it("does not start from a non-primary button", () => {
    const { chain, handle } = makeChain(); const reorder = vi.fn();
    const down = pointer("pointerdown", { button: 2 });
    handle.dispatchEvent(down);
    handleChainItemPointerDown(down, chain, reorder);
    window.dispatchEvent(pointer("pointerup", { button: 2, clientX: 150, clientY: 10 }));
    expect(reorder).not.toHaveBeenCalled();
    expect((handle.setPointerCapture as ReturnType<typeof vi.fn>)).not.toHaveBeenCalled();
  });
  it("ignores events from other pointers and cancels on Escape", () => {
    const { chain, handle } = makeChain(); const reorder = vi.fn();
    const down = pointer("pointerdown", { pointerId: 4, clientX: 10, clientY: 10 });
    handle.dispatchEvent(down);
    handleChainItemPointerDown(down, chain, reorder);
    window.dispatchEvent(pointer("pointermove", { pointerId: 5, clientX: 150, clientY: 10 }));
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    window.dispatchEvent(pointer("pointerup", { pointerId: 4, clientX: 150, clientY: 10 }));
    expect(reorder).not.toHaveBeenCalled();
    expect(handle.classList.contains("nh-studio-dragging")).toBe(false);
  });
  it("uses a vertical handle for moving lanes and cleans up after release", () => {
    const lanes = document.createElement("div");
    lanes.innerHTML = ["a", "b", "c"].map((id) => `<div class="nh-studio-lane"><button class="nh-studio-lane__handle" data-id="${id}"></button></div>`).join("");
    document.body.append(lanes);
    lanes.querySelectorAll<HTMLElement>(".nh-studio-lane").forEach((lane, index) => vi.spyOn(lane, "getBoundingClientRect").mockReturnValue(rect(0, index * 80)));
    vi.spyOn(window, "scrollBy").mockImplementation(() => {});
    const handle = lanes.querySelector<HTMLButtonElement>(".nh-studio-lane__handle")!;
    mockPointerCapture(handle);
    const reorder = vi.fn();
    const down = pointer("pointerdown", { clientX: 10, clientY: 10 });
    handle.dispatchEvent(down);
    handleLanePointerDown(down, lanes, reorder);
    window.dispatchEvent(pointer("pointermove", { clientX: 10, clientY: 250 }));
    window.dispatchEvent(pointer("pointerup", { clientX: 10, clientY: 250 }));
    expect(reorder).toHaveBeenCalledWith(0, 2);
    expect(lanes.querySelectorAll(".nh-studio-dragging")).toHaveLength(0);
  });
});
