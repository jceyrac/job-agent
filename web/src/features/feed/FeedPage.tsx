import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, FeedJob } from "../../lib/api";
import { ScoreBadge } from "../../components/ScoreBadge";

type Chip = "all" | "hot" | "solid" | "maybe";

const CHIPS: { key: Chip; label: string }[] = [
  { key: "all", label: "All" },
  { key: "hot", label: "Hot" },
  { key: "solid", label: "Solid" },
  { key: "maybe", label: "Maybe" },
];

const PAGE = 20;

function bandPasses(score: number | null, chip: Chip): boolean {
  if (chip === "all") return true;
  if (score == null) return false;
  if (chip === "hot") return score >= 9;
  if (chip === "solid") return score >= 7 && score <= 8;
  return score >= 5 && score <= 6;
}

function ageOf(job: FeedJob): string {
  const base = job.first_seen ?? job.posted_date;
  if (!base) return "";
  const then = Date.parse(base);
  if (Number.isNaN(then)) return "";
  const days = Math.max(0, Math.floor((Date.now() - then) / 86_400_000));
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 30) return `${days}d ago`;
  const months = Math.floor(days / 30);
  return `${months}mo ago`;
}

export function FeedPage({ name }: { name: string }) {
  const [jobs, setJobs] = useState<FeedJob[]>([]);
  const [error, setError] = useState(false);
  const [chip, setChip] = useState<Chip>("all");
  const [visible, setVisible] = useState(PAGE);
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    api
      .feed(500, 0)
      .then((r) => setJobs(r.items))
      .catch(() => setError(true));
  }, []);

  const filtered = useMemo(
    () => jobs.filter((j) => bandPasses(j.score, chip)),
    [jobs, chip],
  );

  useEffect(() => {
    setVisible(PAGE);
  }, [chip]);

  useEffect(() => {
    const el = sentinelRef.current;
    if (!el) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          setVisible((v) => v + PAGE);
        }
      },
      { rootMargin: "200px" },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [filtered.length]);

  const shown = filtered.slice(0, visible);

  return (
    <div>
      <header className="feed__header">
        <h1 className="feed__title">Hi, {name}</h1>
      </header>

      <div className="feed__chips" role="tablist" aria-label="Score filter">
        {CHIPS.map(({ key, label }) => (
          <button
            key={key}
            className={`chip ${chip === key ? "active" : ""}`}
            onClick={() => setChip(key)}
            aria-pressed={chip === key}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <div className="empty">Couldn't load the feed.</div>}

      {!error && shown.map((job) => (
        <Link key={job.id} to={`/jobs/${job.id}`} className="job-row">
          <span className="job-row__score">
            <ScoreBadge score={job.score} />
          </span>
          <span style={{ minWidth: 0 }}>
            <p className="job-row__title">{job.title}</p>
            <p className="job-row__meta">
              {[job.company, job.location, job.work_mode].filter(Boolean).join(" · ")}
            </p>
            <p className="job-row__age">{ageOf(job)}</p>
          </span>
        </Link>
      ))}

      {!error && shown.length === 0 && (
        <div className="empty">
          No jobs in this view. Try another chip.
        </div>
      )}

      {!error && shown.length < filtered.length && (
        <div className="loading-row" ref={sentinelRef}>
          Loading more jobs…
        </div>
      )}
    </div>
  );
}
