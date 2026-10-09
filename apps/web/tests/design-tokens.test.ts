import { describe, expect, it } from "vitest";
import { designTokens } from "../src/design-tokens";

describe("SOKRAT design tokens", () => {
  it("keeps the warm paper, ink, and dark companion palette", () => {
    expect(designTokens.color.canvas).toBe("#F6F4EE");
    expect(designTokens.color.ink).toBe("#172B3A");
    expect(designTokens.color.navy).toBe("#0C1B2A");
    expect(designTokens.color.cyan).toBe("#76D8F0");
  });

  it("uses the documented four-pixel spacing scale", () => {
    expect(designTokens.space).toEqual([4, 8, 12, 16, 24, 32, 48, 64]);
  });
});
