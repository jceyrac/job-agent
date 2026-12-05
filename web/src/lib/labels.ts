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
};

export function label(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const v = raw.trim();
  if (!v) return null;
  const low = v.toLowerCase();
  if (low === "unknown" || low === "none" || low === "n/a") return null;
  return LABELS[low] ?? v;
}

export function joinLabels(...values: (string | null | undefined)[]): string {
  return values.filter(Boolean).join(" · ");
}
