/// <reference types="vite/client" />
import { build } from "vite";
import { describe, expect, it } from "vitest";
import { APPEARANCE_KEY, applyAppearance, type Appearance, type MetaLike } from "./appearance";

const raw = import.meta.glob("../../public/theme-init.js", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const script = Object.values(raw)[0];

function metas(): MetaLike[] {
  const make = (media: string, content: string): MetaLike => {
    const attrs: Record<string, string> = { media, content };
    return { getAttribute: (n) => attrs[n] ?? null, setAttribute: (n, v) => { attrs[n] = v; } };
  };
  return [make("(prefers-color-scheme: light)", "#F8FAFC"), make("(prefers-color-scheme: dark)", "#0B1120")];
}
function fakeDoc(ms: MetaLike[]) {
  const attrs = new Map<string, string>();
  return {
    attrs,
    document: {
      documentElement: { setAttribute: (n: string, v: string) => void attrs.set(n, v), removeAttribute: (n: string) => void attrs.delete(n) },
      querySelectorAll: () => ms,
    },
  };
}
const snapshot = (a: Map<string, string>, ms: MetaLike[]) => JSON.stringify([[...a.entries()], ms.map((m) => m.getAttribute("content"))]);

function runScript(stored: string | "THROW" | null) {
  const ms = metas();
  const d = fakeDoc(ms);
  const win = stored === "THROW"
    ? { get localStorage(): never { throw new Error("blocked"); } }
    : { localStorage: { getItem: (k: string) => (k === APPEARANCE_KEY ? stored : null) } };
  new Function("window", "document", script)(win, d.document);
  return snapshot(d.attrs, ms);
}
function runModule(mode: Appearance) {
  const ms = metas();
  const d = fakeDoc(ms);
  applyAppearance(mode, d.document.documentElement, ms);
  return snapshot(d.attrs, ms);
}

describe("head script (FR-005) stays in step with the app code", () => {
  it("uses the same key and the same attribute", () => {
    expect(script).toContain(APPEARANCE_KEY);
    expect(script).toContain("data-theme");
    expect(script).toContain("data-default");
  });

  it("gives the same result as applyAppearance for every stored value", () => {
    for (const mode of ["light", "dark", "system"] as const) expect(runScript(mode), mode).toBe(runModule(mode));
  });

  it("treats unknown, missing and blocked storage as System", () => {
    for (const stored of ["blue", "Dark", "", null, "THROW"] as const) expect(runScript(stored), String(stored)).toBe(runModule("system"));
  });
});

describe("the built page (E2)", () => {
  it("loads theme-init.js synchronously in <head>, before the module script and every stylesheet", async () => {
    const out = await build({ root: new URL("../..", import.meta.url).pathname, logLevel: "silent", build: { write: false } });
    const outputs = (Array.isArray(out) ? out : [out]).flatMap((o) => ("output" in o ? o.output : []));
    const page = outputs.find((o) => o.fileName === "index.html");
    expect(page && "source" in page).toBe(true);
    const html = String((page as { source: string | Uint8Array }).source);
    const head = html.slice(html.indexOf("<head>"), html.indexOf("</head>"));
    const init = head.indexOf('src="/theme-init.js"');
    expect(init, "theme-init.js is in <head>").toBeGreaterThan(-1);
    const tag = head.slice(head.lastIndexOf("<script", init), head.indexOf(">", init) + 1);
    expect(tag).not.toMatch(/\b(defer|async)\b|type="module"/);                 // classic and blocking
    const module = head.search(/<script[^>]*type="module"/);
    expect(module, "the app's module script is in the page").toBeGreaterThan(-1);
    expect(init).toBeLessThan(module);
    for (const m of head.matchAll(/<link[^>]*rel="stylesheet"/g)) expect(init).toBeLessThan(m.index!);
    expect(script.length).toBeGreaterThan(0);                                    // the file is in public/, copied to dist
  }, 60_000);
});
