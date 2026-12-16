import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { MoreHorizontal } from "lucide-react";
import { FeedJob } from "../lib/api";
import { rowMeta } from "../lib/jobMeta";
import { ageOf } from "../lib/format";
import { ScoreBadge } from "./ScoreBadge";
import type { BadgeView } from "../features/applications/applicationsOrder";

const SWIPE_THRESHOLD = 60;

// The design system's JobRow (U6) with optional triage actions (US5): swipe left
// to archive, right to queue on touch; a "⋯" menu for keyboard/desktop.
export function JobRow({
  job,
  onArchive,
  onQueue,
  prep,
}: {
  job: FeedJob;
  prep?: BadgeView | null;
  onArchive?: () => void;
  onQueue?: () => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const startX = useRef<number | null>(null);

  const meta = rowMeta(job);

  function onPointerDown(e: React.PointerEvent) {
    startX.current = e.clientX;
  }
  function onPointerUp(e: React.PointerEvent) {
    if (startX.current == null) return;
    const d = e.clientX - startX.current;
    startX.current = null;
    if (d < -SWIPE_THRESHOLD && onArchive) onArchive();
    else if (d > SWIPE_THRESHOLD && onQueue) onQueue();
  }

  return (
    <div
      className="job-row"
      onPointerDown={onPointerDown}
      onPointerUp={onPointerUp}
      onPointerCancel={() => (startX.current = null)}
    >
      <Link to={prep ? `/jobs/${job.id}/prepare` : `/jobs/${job.id}`} className="job-row__main">
        <span className="job-row__score">
          <ScoreBadge score={job.score} />
        </span>
        <span className="job-row__body">
          <span className="job-row__title">{job.title}</span>
          <span className="job-row__meta">{meta}</span>
        </span>
        {prep && (
          <span className="job-row__prep">
            <span className={`prep-badge prep-badge--${prep.tone}`}>{prep.text}</span>
            {prep.detail && <span className="job-row__prep-detail">{prep.detail}</span>}
          </span>
        )}
        <span className="job-row__age">{ageOf(job.first_seen)}</span>
      </Link>
      {(onArchive || onQueue) && (
        <div className="job-row__actions">
          <button
            type="button"
            className="job-row__menu"
            aria-label="Actions"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((v) => !v)}
          >
            <MoreHorizontal size={20} aria-hidden />
          </button>
          {menuOpen && (
            <div className="job-row__menu-pop">
              {onQueue && (
                <button type="button" onClick={() => { setMenuOpen(false); onQueue(); }}>
                  To prepare
                </button>
              )}
              {onArchive && (
                <button type="button" onClick={() => { setMenuOpen(false); onArchive(); }}>
                  Archive
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
