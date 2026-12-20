// Appearance choice (spec 055): System (default), Light or Dark, kept on this device only.
// Presentation only: nothing is sent to the server. System removes the override, so the
// `prefers-color-scheme` rules in tokens.css (and the two media `theme-color` metas) follow the device.
export type Appearance = "system" | "light" | "dark";
export const APPEARANCES: readonly Appearance[] = ["system", "light", "dark"];
export const APPEARANCE_KEY = "job_agent.appearance";
export const THEME_ATTR = "data-theme";
const DEFAULT_ATTR = "data-default";

export interface MetaLike {
  getAttribute(name: string): string | null;
  setAttribute(name: string, value: string): void;
}
export interface RootLike {
  setAttribute(name: string, value: string): void;
  removeAttribute(name: string): void;
}

export function parseAppearance(raw: unknown): Appearance {
  return raw === "light" || raw === "dark" || raw === "system" ? raw : "system";
}

// Blocked or full storage (private mode, policy) must never break the app: both the access to the
// storage object and the call are guarded, and the caller keeps the choice in memory for the session.
export function readAppearance(getStorage: () => Storage): Appearance {
  try {
    return parseAppearance(getStorage().getItem(APPEARANCE_KEY));
  } catch {
    return "system";
  }
}

export function saveAppearance(mode: Appearance, getStorage: () => Storage): boolean {
  try {
    getStorage().setItem(APPEARANCE_KEY, mode);
    return true;
  } catch {
    return false;
  }
}

// theme-color (E1): the colours are those of index.html's two media metas, remembered on first use,
// never new literals. Light puts the light colour on both, Dark the dark one, System restores each.
export function applyAppearance(mode: Appearance, root: RootLike, metas: MetaLike[]): void {
  if (mode === "system") root.removeAttribute(THEME_ATTR);
  else root.setAttribute(THEME_ATTR, mode);
  for (const m of metas) if (m.getAttribute(DEFAULT_ATTR) == null) m.setAttribute(DEFAULT_ATTR, m.getAttribute("content") ?? "");
  const own = metas.find((m) => (m.getAttribute("media") ?? "").includes(mode));
  for (const m of metas) {
    const colour = mode === "system" || !own ? m.getAttribute(DEFAULT_ATTR) : own.getAttribute(DEFAULT_ATTR);
    if (colour != null) m.setAttribute("content", colour);
  }
}

export function applyToDocument(mode: Appearance): void {
  applyAppearance(mode, document.documentElement, Array.from(document.querySelectorAll('meta[name="theme-color"]')));
}

export const APPEARANCE_LABEL: Record<Appearance, string> = { system: "System", light: "Light", dark: "Dark" };
