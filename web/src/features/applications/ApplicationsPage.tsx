import { useCallback, useEffect, useState } from "react";
import { api, FeedJob, toFeedJob } from "../../lib/api";
import { JobRow } from "../../components/JobRow";
import { BUCKETS, badgeFor, orderByPreparation, type Badge } from "./applicationsOrder";
import { SentTab } from "./SentTab";

// J10 — status filter chips for the Closed tab (multi-status GET /feed).
const CLOSED_FILTERS: { value: string | null; label: string }[] = [
  { value: null, label: "All" },
  { value: "archived", label: "Archived" },
  { value: "rejected", label: "Rejected" },
  { value: "withdrawn", label: "Withdrawn" },
  { value: "expired", label: "Expired" },
];

export function ApplicationsPage() {
  const [active, setActive] = useState("prepare");
  const [closedFilter, setClosedFilter] = useState<string | null>(null);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const onSentCount = useCallback((n: number) => setCounts((c) => (c.sent === n ? c : { ...c, sent: n })), []);
  const [jobs, setJobs] = useState<FeedJob[]>([]);
  const [loading, setLoading] = useState(false);
  const [badges, setBadges] = useState<Record<string, Badge>>({});

  useEffect(() => {
    for (const b of BUCKETS) {
      api
        .feed(1, 0, { status: b.statuses })
        .then((r) => setCounts((c) => ({ ...c, [b.key]: r.total })))
        .catch(() => {});
    }
  }, []);

  // 054: the newest preparation run of each job drives the badge and the "Needs you first" order.
  useEffect(() => {
    api
      .applications()
      .then((r) => {
        const m: Record<string, Badge> = {};
        for (const a of r.items) if (a.preparation && typeof a.job_id === "string") m[a.job_id] = a.preparation;
        setBadges(m);
      })
      .catch(() => setBadges({}));
  }, []);

  useEffect(() => {
    const b = BUCKETS.find((x) => x.key === active);
    if (!b || active === "sent") return;   // Sent reads the tracking endpoint (SentTab)
    const statuses = active === "closed" && closedFilter ? [closedFilter] : b.statuses;
    setLoading(true);
    api
      .feed(200, 0, { status: statuses })
      .then((r) => setJobs(r.items.map(toFeedJob)))
      .catch(() => setJobs([]))
      .finally(() => setLoading(false));
  }, [active, closedFilter]);

  return (
    <div>
      <header className="feed__header">
        <h1 className="feed__title">Applications</h1>
      </header>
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
      {active === "closed" && (
        <div className="feed__chips" role="group" aria-label="Closed status">
          {CLOSED_FILTERS.map((f) => (
            <button
              key={f.value ?? "all"}
              className={`chip ${closedFilter === f.value ? "active" : ""}`}
              aria-pressed={closedFilter === f.value}
              onClick={() => setClosedFilter(f.value)}
            >
              {f.label}
            </button>
          ))}
        </div>
      )}
      {active === "sent" && <SentTab onCount={onSentCount} />}
      {active !== "sent" && loading && <div className="loading-row">Loading…</div>}
      {active !== "sent" && !loading &&
        (active === "prepare" ? orderByPreparation(jobs, badges) : jobs).map((j) => (
          <JobRow key={j.id} job={j} prep={active === "prepare" ? badgeFor(badges[j.id]) : null} />
        ))}
      {!loading && active === "prepare" && Object.keys(badges).length > 0 && jobs.length > 0 && (
        <p className="ws__note">Jobs waiting for you come first.</p>
      )}
      {active !== "sent" && !loading && jobs.length === 0 && (
        <div className="empty" role="status">
          No jobs in this stage.
        </div>
      )}
    </div>
  );
}
