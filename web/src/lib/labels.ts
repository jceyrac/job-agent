// Display labels for raw catalogue values (U7/U8). "unknown"/empty → null so the
// caller can omit the value entirely rather than showing "Unknown".

const LABELS: Record<string, string> = {
  "on-site": "On-site",
  remote: "Remote",
  hybrid: "Hybrid",
  europe: "Europe",
  global_remote: "Global remote",
  russia_cis: "Russia / CIS",
  startup: "Startup",
  scaleup: "Scale-up",
  sme: "SME",
  large: "Large",
  permanent: "Permanent",
  freelance: "Freelance",
  contract: "Contract",
  english: "English",
  french: "French",
  german: "German",
  spanish: "Spanish",
  italian: "Italian",
  dutch: "Dutch",
  portuguese: "Portuguese",
  // Zones / countries that aren't covered by the canonical names above (X3).
  "us_only": "US only",
  "us_remote": "US remote",
  apac: "APAC",
  latam: "LatAm",
  emea: "EMEA",
  "north_america": "North America",
  "south_america": "South America",
};

// Readable fallback for unmapped values: underscores → spaces, title case,
// keep already-uppercase acronyms intact (X3).
function fallback(raw: string): string {
  return raw
    .split(/[_\s]+/)
    .map((w) => (/^[A-Z0-9]+$/.test(w) ? w : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}

export function label(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const v = raw.trim();
  if (!v) return null;
  const low = v.toLowerCase();
  if (low === "unknown" || low === "none" || low === "n/a") return null;
  return LABELS[low] ?? fallback(v);
}

export function joinLabels(...values: (string | null | undefined)[]): string {
  return values.filter(Boolean).join(" · ");
}
