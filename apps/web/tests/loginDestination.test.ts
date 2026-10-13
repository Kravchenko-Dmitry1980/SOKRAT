import { describe, expect, it } from "vitest";
import { resolveLoginDestination } from "../lib/loginDestination";

const origin = "http://127.0.0.1:3100";

describe("resolveLoginDestination", () => {
  it.each(["", "?next=", "?next=learn"])(
    "uses the learning cabinet when next is missing or not a relative path (%s)",
    (search) => {
      expect(resolveLoginDestination(search, origin)).toBe("/learn");
    },
  );

  it("preserves a same-origin book path, query, and fragment", () => {
    expect(resolveLoginDestination("?next=%2Fbooks%2Fsynthetic%3Fpage%3D3%23page-3", origin)).toBe(
      "/books/synthetic?page=3#page-3",
    );
  });

  it.each([
    "?next=https%3A%2F%2Fevil.example%2F",
    "?next=%2F%2Fevil.example%2F",
    "?next=%2F%2F%2Fevil.example%2F",
    "?next=%2F%5C%5Cevil.example%2F",
    "?next=%2FLOGIN%2F%3Fnext%3D%252Fadmin",
  ])("rejects an unsafe or login-loop destination: %s", (search) => {
    expect(resolveLoginDestination(search, origin)).toBe("/learn");
  });
});
