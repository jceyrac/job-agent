import { describe, expect, it } from "vitest";
import { rowMeta } from "./jobMeta";

const j = (company: string | null, location: string | null, work_mode: string | null) =>
  ({ company, location, work_mode });

describe("rowMeta: company · location · work mode, without repeating remote", () => {
  it("shows all three when they differ", () => {
    expect(rowMeta(j("Acme", "Zurich, ZH, CH", "hybrid"))).toBe("Acme · Zurich, ZH, CH · Hybrid");
  });
  it("does not repeat 'Remote' when location and work mode are both remote", () => {
    expect(rowMeta(j("Tether.io", "Remote", "remote"))).toBe("Tether.io · Remote");
    expect(rowMeta(j("Tether.io", "remote", "remote"))).toBe("Tether.io · remote");
  });
  it("drops a work mode already contained in the location", () => {
    expect(rowMeta(j("Acme", "Remote, Switzerland", "remote"))).toBe("Acme · Remote, Switzerland");
    expect(rowMeta(j("Acme", "Remote (EU)", "remote"))).toBe("Acme · Remote (EU)");
  });
  it("keeps remote when the location is a place", () => {
    expect(rowMeta(j("Tether", "Lugano, TI, CH", "remote"))).toBe("Tether · Lugano, TI, CH · Remote");
  });
  it("omits unknown and empty parts", () => {
    expect(rowMeta(j("Nexthink", "Lausanne, Vaud, Switzerland", "unknown"))).toBe("Nexthink · Lausanne, Vaud, Switzerland");
    expect(rowMeta(j(null, null, null))).toBe("");
  });
});
