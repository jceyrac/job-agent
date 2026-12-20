import { describe, expect, it } from "vitest";
import { newsLine, shortDate } from "./trackingRowModel";

const TODAY = new Date(2026, 11, 20);

describe("tracking row text (spec 058, S058-Applications)", () => {
  it("formats a date without a year inside the current year", () => {
    expect(shortDate("2026-10-05", TODAY)).toBe("5 Oct");
    expect(shortDate("2025-10-05", TODAY)).toBe("5 Oct 2025");
    expect(shortDate(null, TODAY)).toBe("");
  });

  it("says how long ago the last news was", () => {
    expect(newsLine({ applied_at: "2026-10-05", last_news_at: "2026-12-08" }, TODAY)).toBe("Applied 5 Oct · news 12 d ago");
    expect(newsLine({ applied_at: "2026-10-05", last_news_at: "2026-12-20" }, TODAY)).toBe("Applied 5 Oct · news today");
    expect(newsLine({ applied_at: "2026-10-05", last_news_at: "2026-10-05" }, TODAY)).toBe("Applied 5 Oct · no news since");
  });

  it("copes with missing dates", () => {
    expect(newsLine({ applied_at: null, last_news_at: null }, TODAY)).toBe("No dates yet");
    expect(newsLine({ applied_at: null, last_news_at: "2026-12-10" }, TODAY)).toBe("News 10 d ago");
  });
});
