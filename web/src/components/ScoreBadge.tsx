import { Flame, Star, Eye, Minus } from "lucide-react";
import { Band, bandFor } from "../lib/score";

const ICON: Record<Band, typeof Flame> = {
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
