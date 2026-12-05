import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import { api, FeedJob, toFeedJob, UndoPayload } from "../../lib/api";
import { activeScore } from "../../lib/score";
import { label } from "../../lib/labels";
import { useMe } from "../../lib/me-context";
import { STREAMLIT_BASE } from "../../lib/config";
import { ScoreBadge } from "../../components/ScoreBadge";
import { StatusPill } from "../../components/StatusPill";
import { AttrPill } from "../../components/AttrPill";
import { UndoToast } from "../../components/UndoToast";
import { ActionBar } from "../job/ActionBar";

export function JobPage() {
  const { id } = useParams<{ id: string }>();
  const { activeProfileId, webActionsEnabled } = useMe();
  const [job, setJob] = useState<FeedJob | null>(null);
  const [error, setError] = useState(false);
  const [toast, setToast] = useState<{ message: string; undo: UndoPayload } | null>(null);
  const [undoError, setUndoError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!id) return;
    api
      .job(id)
      .then((r) => {
        const s = activeScore(r.scores, activeProfileId);
        setJob({
          ...toFeedJob(r.job),
          score: typeof s?.score === "number" ? s.score : null,
          reason: typeof s?.reason === "string" ? s.reason : null,
        });
      })
      .catch(() => setError(true));
  }, [id, activeProfileId]);

  useEffect(load, [load]);

  function handleChanged(status: string, undo: UndoPayload | null) {
    setUndoError(null);
    load();
    if (undo) {
      const message =
        status === "archived" ? "Archived" : status === "queued" ? "To prepare" : status;
      setToast({ message, undo });
    }
  }

  async function handleUndo() {
    if (!id || !toast) return;
    try {
      await api.undo(id, toast.undo);
      setToast(null);
      load();
    } catch {
      setToast(null);
      setUndoError("Couldn't undo — the job changed elsewhere.");
    }
  }

  if (error) return <div className="empty">Job not found.</div>;
  if (!job) return <div className="loading-row">Loading…</div>;

  const meta = [job.company, job.location].filter(Boolean).join(" · ");
  const attrs = [
    label(job.work_mode),
    label(job.geo_zone),
    label(job.company_size),
    label(job.contract_type),
    label(job.language_required),
  ].filter(Boolean) as string[];

  return (
    <div>
      <Link to="/" className="streamlit-link back-link">
        <ArrowLeft size={16} aria-hidden /> Back
      </Link>

      <h1 className="job__title">{job.title}</h1>
      <p className="job__company">{meta}</p>

      <div className="job__badges">
        <ScoreBadge score={job.score} />
        {job.status !== "new" && <StatusPill status={job.status} />}
      </div>

      {job.reason && (
        <section className="job__section reason-card">
          <h2>Why this score</h2>
          <p className="job__reason">{job.reason}</p>
        </section>
      )}

      <section className="job__section">
        <h2>Attributes</h2>
        <div className="job__badges">
          {attrs.map((a) => (
            <AttrPill key={a}>{a}</AttrPill>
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
          <div className="job__description">
            <ReactMarkdown rehypePlugins={[rehypeSanitize]}>
              {job.description}
            </ReactMarkdown>
          </div>
        </section>
      )}

      {undoError && (
        <div className="empty" role="status">
          {undoError}
        </div>
      )}

      {webActionsEnabled && <ActionBar jobId={job.id} onChanged={handleChanged} />}

      <a className="streamlit-link" href={`${STREAMLIT_BASE}/job_detail?id=${job.id}`}>
        Open in Streamlit →
      </a>

      {toast && (
        <UndoToast
          message={toast.message}
          onUndo={handleUndo}
          onClose={() => setToast(null)}
        />
      )}
    </div>
  );
}
