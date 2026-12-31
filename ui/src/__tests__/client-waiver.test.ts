import { describe, expect, it } from "vitest";
import { analyzeClientSlotGate } from "../screens/screen-clients";

describe("client capability waivers", () => {
  it("skips optional gate warnings when a client explicitly does not use the capability", () => {
    const result = analyzeClientSlotGate(
      true,
      "VISION",
      "",
      "tpl-text",
      [{ id: "tpl-text", name: "Text" }],
      [{ id: "leg-1", provider_id: "p1", capabilities: { VISION: { supported: true, mode: "allow" } } }],
      { p1: "active" },
      true,
    );
    expect(result.kind).toBe("waived");
    expect(result.message).toContain("Không dùng");
  });

  it("still requires TEXT_TOOL even when the waiver flag is supplied", () => {
    const result = analyzeClientSlotGate(
      true,
      "TEXT_TOOL",
      "",
      "",
      [],
      [{ id: "leg-1", provider_id: "p1" }],
      { p1: "active" },
      true,
    );
    expect(result.kind).toBe("ok");
  });
});
