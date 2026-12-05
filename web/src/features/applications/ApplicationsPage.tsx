import { useEffect, useState } from "react";
import { api, FeedJob, toFeedJob } from "../../lib/api";
import { JobRow } from "../../components/JobRow";

const BUCKETS = [
  { key: "prepare", label: "To prepare", statuses: ["queued", "ready"] },
  { key: "sent", label: "Sent", statuses: ["applied"] },
  { key: "process", label: "In process", statuses: ["interviewing", "offer"] },
  { key: "closed", label: "Closed", statuses: ["rejected", "withdrawn", "archived", "expired"] },
];

export function ApplicationsPage() {
  const [active, setActive] = useState("prepare");
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [jobs, setJobs] = useState<FeedJob[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    for (const b of BUCKETS) {
      api
        .feed(1, 0, { status: b.statuses })
        .then((r) => setCounts((c) => ({ ...c, [b.key]: r.total })))
        .catch(() => {});
    }
  }, []);

  useEffect(() => {
    const b = BUCKETS.find((x) => x.key === active);
    if (!b) return;
    setLoading(true);
    api
      .feed(200, 0, { status: b.statuses })
      .then((r) => setJobs(r.items.map(toFeedJob)))
      .catch(() => setJobs([]))
      .finally(() => setLoading(false));
  }, [active]);

  return (
    <div>
      <h1 className="feed__title">Applications</h1>
      <div className="feed__chips" role="tablist" aria-label="Stage">
        {BUCKETS.map((b) => (
          <button
            key={b.key}
            role="tab"
            aria-selected={active === b.key}
            className={`chip ${active === b.key ? "active" : ""}`}
            onClick={() => setActive(b.key)}
          >
            {b.label}
            {counts[b.key] != null ? ` · ${counts[b.key]}` : ""}
          </button>
        ))}
      </div>
      {loading && <div className="loading-row">Loading…</div>}
      {!loading && jobs.map((j) => <JobRow key={j.id} job={j} />)}
      {!loading && jobs.length === 0 && (
        <div className="empty" role="status">
          No jobs in this stage.
        </div>
      )}
    </div>
  );
}
