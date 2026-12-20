import { describe, expect, it } from "vitest";
import { APPEARANCE_KEY, applyAppearance, parseAppearance, readAppearance, saveAppearance, type MetaLike } from "./appearance";

// Metas as index.html declares them: the colours come from there, never from the code.
function metas(): MetaLike[] {
  const make = (media: string, content: string): MetaLike => {
    const attrs: Record<string, string> = { media, content };
    return { getAttribute: (n) => attrs[n] ?? null, setAttribute: (n, v) => { attrs[n] = v; } };
  };
  return [make("(prefers-color-scheme: light)", "#F8FAFC"), make("(prefers-color-scheme: dark)", "#0B1120")];
}
function root() {
  const attrs = new Map<string, string>();
  return { attrs, setAttribute: (n: string, v: string) => void attrs.set(n, v), removeAttribute: (n: string) => void attrs.delete(n) };
}
const colours = (ms: MetaLike[]) => ms.map((m) => m.getAttribute("content"));

describe("appearance choice (spec 055)", () => {
  it("reads only the three known values, anything else is System", () => {
    expect(parseAppearance("light")).toBe("light");
    expect(parseAppearance("dark")).toBe("dark");
    expect(parseAppearance("system")).toBe("system");
    for (const junk of ["Dark", "", "blue", null, undefined, 3, {}]) expect(parseAppearance(junk)).toBe("system");
  });

  it("is stored under one key", () => {
    expect(APPEARANCE_KEY).toBe("job_agent.appearance");
  });

  it("falls back to System when the storage object, the read or the write throws (FR-003)", () => {
    expect(readAppearance(() => { throw new Error("blocked"); })).toBe("system");
    expect(readAppearance(() => ({ getItem: () => { throw new Error("denied"); } }) as unknown as Storage)).toBe("system");
    expect(saveAppearance("dark", () => { throw new Error("blocked"); })).toBe(false);
    expect(saveAppearance("dark", () => ({ setItem: () => { throw new Error("full"); } }) as unknown as Storage)).toBe(false);
  });

  it("round-trips through a working storage", () => {
    const data = new Map<string, string>();
    const st = { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v) } as unknown as Storage;
    expect(saveAppearance("light", () => st)).toBe(true);
    expect(data.get(APPEARANCE_KEY)).toBe("light");
    expect(readAppearance(() => st)).toBe("light");
  });

  it("Light and Dark set data-theme, System removes it (FR-004)", () => {
    const r = root();
    applyAppearance("dark", r, metas());
    expect(r.attrs.get("data-theme")).toBe("dark");
    applyAppearance("light", r, metas());
    expect(r.attrs.get("data-theme")).toBe("light");
    applyAppearance("system", r, metas());
    expect(r.attrs.has("data-theme")).toBe(false);
  });

  it("theme-color follows the choice on both metas, System restores the original pair (E1)", () => {
    const ms = metas();
    const r = root();
    applyAppearance("light", r, ms);
    expect(colours(ms)).toEqual(["#F8FAFC", "#F8FAFC"]);        // Light on a dark device: both light
    applyAppearance("dark", r, ms);
    expect(colours(ms)).toEqual(["#0B1120", "#0B1120"]);        // Dark on a light device: both dark
    applyAppearance("system", r, ms);
    expect(colours(ms)).toEqual(["#F8FAFC", "#0B1120"]);        // exactly the original pair
    applyAppearance("dark", r, ms);
    applyAppearance("light", r, ms);
    applyAppearance("system", r, ms);
    expect(colours(ms)).toEqual(["#F8FAFC", "#0B1120"]);
  });
});
