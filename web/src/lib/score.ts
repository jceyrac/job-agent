// Score helpers shared by the Feed and the job page.

export interface ScoreLike {
  profile_id: unknown;
  score: unknown;
  reason: unknown;
}

/** The active profile's score, falling back to the first one (U2). */
export function activeScore<T extends ScoreLike>(
  scores: T[],
  profileId: string | null,
): T | undefined {
  if (!scores.length) return undefined;
  if (!profileId) return scores[0];
  return scores.find((s) => s.profile_id === profileId) ?? scores[0];
}

export type Band = "hot" | "solid" | "maybe" | "none";

export function bandFor(score: number | null): Band {
  if (score == null) return "none";
  if (score >= 9) return "hot";
  if (score >= 7) return "solid";
  if (score >= 5) return "maybe";
  return "none";
}
