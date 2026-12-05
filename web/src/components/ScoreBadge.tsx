import { Flame, Star, Eye, Minus } from "lucide-react";

type Band = "hot" | "solid" | "maybe" | "none";

function bandFor(score: number | null): Band {
  if (score == null) return "none";
  if (score >= 9) return "hot";
  if (score >= 7) return "solid";
  if (score >= 5) return "maybe";
  return "none";
}

const ICON = {
  hot: Flame,
  solid: Star,
  maybe: Eye,
  none: Minus,
};

export function ScoreBadge({ score }: { score: number | null }) {
  const band = bandFor(score);
  const Icon = ICON[band];
  return (
    <span
      className={`score-badge score-badge--${band}`}
      aria-label={band === "none" ? "unscored" : `score ${score}`}
    >
      <Icon size={14} strokeWidth={1.75} aria-hidden />
      <span>{score == null ? "—" : score}</span>
    </span>
  );
}
