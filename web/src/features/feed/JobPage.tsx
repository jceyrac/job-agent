import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api, FeedJob } from "../../lib/api";
import { ScoreBadge } from "../../components/ScoreBadge";
import { StatusPill } from "../../components/StatusPill";
import { STREAMLIT_BASE } from "../../App";

export function JobPage() {
  const { id } = useParams<{ id: string }>();
  const [job, setJob] = useState<FeedJob | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!id) return;
    api
      .job(id)
      .then((r) => setJob(r.job))
      .catch(() => setError(true));
  }, [id]);

  if (error) return <div className="empty">Job not found.</div>;
  if (!job) return <div className="loading-row">Loading…</div>;

  const attrs = [
    job.location,
    job.work_mode,
    job.geo_zone,
    job.company_size,
    job.contract_type,
    job.industry_sector,
    job.language_required,
  ].filter(Boolean) as string[];

  return (
    <div>
      <Link to="/" className="streamlit-link" style={{ marginBottom: "var(--space-3)" }}>
        <ArrowLeft size={16} aria-hidden /> Back
      </Link>

      <h1 className="job__title">{job.title}</h1>
      <p className="job__company">{job.company}</p>

      <div className="job__badges">
        <ScoreBadge score={job.score} />
        <StatusPill status={job.status} />
      </div>

      {job.reason && (
        <section className="job__section">
          <h2>Why this score</h2>
          <p className="job__reason">{job.reason}</p>
        </section>
      )}

      <section className="job__section">
        <h2>Attributes</h2>
        <div className="job__badges">
          {attrs.map((a) => (
            <span key={a} className="attr-pill">
              {a}
            </span>
          ))}
        </div>
      </section>

      <section className="job__section">
        <h2>Seen on</h2>
        <p className="job-row__meta">
          {job.source}
          {job.url && (
            <>
              {" · "}
              <a className="streamlit-link" href={job.url} target="_blank" rel="noreferrer">
                original posting
              </a>
            </>
          )}
        </p>
      </section>

      {job.description && (
        <section className="job__section">
          <h2>Description</h2>
          <p className="job__description">{job.description}</p>
        </section>
      )}

      <a className="streamlit-link" href={`${STREAMLIT_BASE}/job_detail?id=${job.id}`}>
        Open in Streamlit →
      </a>
    </div>
  );
}
