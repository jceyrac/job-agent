import { describe, expect, it } from "vitest";
import { localDateISO } from "./ActionBar";

describe("localDateISO (D1)", () => {
  it("returns the device-local date for a 00:30 local instant", () => {
    // new Date(year, month-1, day, h, min) uses local components.
    const d = new Date(2026, 11, 6, 0, 30); // 2026-12-06 00:30 local
    expect(localDateISO(d)).toBe("2026-12-06");
  });

  it("never returns the UTC slice of the same instant", () => {
    const d = new Date(2026, 11, 6, 0, 30);
    const utc = d.toISOString().slice(0, 10);
    // In a non-UTC timezone these differ; in UTC they match. The function must
    // equal the local date, which is what this next assertion pins:
    expect(localDateISO(d)).toBe(
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`,
    );
    // The old bug (toISOString) returned `utc`; the fix must not.
    if (utc !== localDateISO(d)) {
      expect(localDateISO(d)).not.toBe(utc);
    }
  });
});
