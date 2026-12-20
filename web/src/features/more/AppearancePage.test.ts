import { createElement } from "react";
import { renderToString } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { APPEARANCE_KEY } from "../../lib/appearance";
import { AppearancePage, AppearanceRow } from "./AppearancePage";

const store = (v: string | null) => () => ({ getItem: (k: string) => (k === APPEARANCE_KEY ? v : null), setItem: () => undefined }) as unknown as Storage;
const page = (v: string | null) =>
  renderToString(createElement(MemoryRouter, null, createElement(AppearancePage, { getStorage: store(v) })));

describe("Appearance page (FR-002, FR-008)", () => {
  it("is one fieldset with a legend and exactly three labelled radios, System selected by default", () => {
    const html = page(null);
    expect(html).toMatch(/<fieldset[^>]*>\s*<legend/);
    const radios = [...html.matchAll(/<input[^>]*type="radio"[^>]*>/g)].map((m) => m[0]);
    expect(radios).toHaveLength(3);
    expect(new Set(radios.map((r) => /name="([^"]+)"/.exec(r)?.[1])).size).toBe(1);   // one group: arrows move between options
    expect(radios.map((r) => /value="([^"]+)"/.exec(r)?.[1])).toEqual(["system", "light", "dark"]);
    expect(radios.filter((r) => /checked/.test(r))).toHaveLength(1);
    expect(radios[0]).toMatch(/checked/);
    expect((html.match(/<label/g) ?? []).length).toBe(3);                              // the whole row is the label
    for (const text of ["System", "Light", "Dark", "Follow this device", "Always light", "Always dark", "Saved on this device"]) expect(html).toContain(text);
  });

  it("pre-selects the stored choice", () => {
    for (const mode of ["light", "dark"]) {
      const radios = [...page(mode).matchAll(/<input[^>]*type="radio"[^>]*>/g)].map((m) => m[0]);
      expect(radios.filter((r) => /checked/.test(r)).map((r) => /value="([^"]+)"/.exec(r)?.[1])).toEqual([mode]);
    }
  });

  it("shows the selected row with a check as well as the colour (not colour alone)", () => {
    expect(page("dark")).toContain("appearance__check");
  });

  it("More shows the current choice as the row's value and links to the page", () => {
    const html = renderToString(createElement(MemoryRouter, null, createElement(AppearanceRow, { getStorage: store("dark") })));
    expect(html).toContain('href="/more/appearance"');
    expect(html).toContain("Appearance");
    expect(html).toContain("Dark");
  });
});
