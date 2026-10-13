import { describe, expect, it } from "vitest";

import { resolveNextDistDir } from "../lib/nextBuildDir";

describe("resolveNextDistDir", () => {
  it("keeps the standard Next.js output directory when unset", () => {
    expect(resolveNextDistDir(undefined)).toBe(".next");
  });

  it("accepts only a generated verification directory name", () => {
    expect(resolveNextDistDir(".next-verify-0123456789abcdef0123456789abcdef")).toBe(
      ".next-verify-0123456789abcdef0123456789abcdef",
    );
  });

  it.each(["../outside", "D:\\private", ".next/nested", ".next-verify-invalid"])(
    "rejects an unsafe or non-generated directory: %s",
    (value) => {
      expect(() => resolveNextDistDir(value)).toThrow();
    },
  );
});
