import { describe, expect, it } from "vitest";
import { feedUrl } from "./api";

describe("feedUrl", () => {
  it("requests status=new so the Feed lists only unacted-on jobs (U1)", () => {
    const url = feedUrl({ limit: 20, offset: 0, status: ["new"] });
    expect(url).toContain("status=new");
  });

  it("carries limit and offset for paging", () => {
    const url = feedUrl({ limit: 20, offset: 40, status: ["new"] });
    expect(url).toContain("limit=20");
    expect(url).toContain("offset=40");
  });

  it("omits status when not requested", () => {
    const url = feedUrl({ limit: 20, offset: 0 });
    expect(url).not.toContain("status=");
  });
});
