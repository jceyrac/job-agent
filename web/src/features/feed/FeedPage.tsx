import { useEffect, useMemo, useRef, useState } from "react";
import { api, FeedJob, toFeedJob } from "../../lib/api";
import { bandFor } from "../../lib/score";
import { formatCount } from "../../lib/format";
import { JobRow } from "../../components/JobRow";

type Chip = "all" | "hot" | "solid" | "maybe";

const CHIPS: { key: Chip; label: string }[] = [
  { key: "all", label: "All" },
  { key: "hot", label: "Hot 9–10" },
  { key: "solid", label: "Solid 7–8" },
  { key: "maybe", label: "Maybe 5–6" },
];

const PAGE = 20;

// Feed scroll position survives a job open/close (FR-003).
let feedScrollY = 0;

function chipPasses(score: number | null, chip: Chip): boolean {
  if (chip === "all") return true;
  return bandFor(score) === chip;
}

export function FeedPage() {
  const [jobs, setJobs] = useState<FeedJob[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState(false);
  const [chip, setChip] = useState<Chip>("all");
  const [visible, setVisible] = useState(PAGE);
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    window.scrollTo(0, feedScrollY);
    return () => {
      feedScrollY = window.scrollY;
    };
  }, []);

  useEffect(() => {
    api
      .feed(500, 0)
      .then((r) => {
        setJobs(r.items.map(toFeedJob));
        setTotal(r.total);
      })
      .catch(() => setError(true));
  }, []);

  const filtered = useMemo(
    () => jobs.filter((j) => chipPasses(j.score, chip)),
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
        if (entries[0].isIntersecting) setVisible((v) => v + PAGE);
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
        <h1 className="feed__title">Feed</h1>
        <p className="feed__count">
          {formatCount(total)} jobs · score, then newest
        </p>
      </header>

      <div className="feed__chips" role="group" aria-label="Score filter">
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

      {error && <div className="empty" role="status">Couldn't load the feed.</div>}

      {!error &&
        shown.map((job) => <JobRow key={job.id} job={job} />)}

      {!error && shown.length === 0 && (
        <div className="empty" role="status">No jobs in this view. Try another chip.</div>
      )}

      {!error && shown.length < filtered.length && (
        <div className="loading-row" ref={sentinelRef} role="status">
          Loading more jobs…
        </div>
      )}
    </div>
  );
}
