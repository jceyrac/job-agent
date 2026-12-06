import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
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
import { ActionBar } from "../job/ActionBar";
import { NoteEditor } from "../job/NoteEditor";

interface LifecycleEventView {
  id: number;
  type: string;
  outcome: string | null;
  occurred_at: string | null;
}

function eventLabel(e: LifecycleEventView): string {
  switch (e.type) {
    case "application_submitted":
      return "Applied";
    case "interview_invited":
      return "Interview invited";
    case "interview":
      return "Interview";
    case "decision_received":
      return e.outcome === "positive" ? "Offer" : "Rejected";
    case "withdrawn":
      return "Withdrawn";
    default:
      return e.type;
  }
}

function eventDate(e: LifecycleEventView): string {
  return e.occurred_at ? e.occurred_at.slice(0, 10) : "";
}

export function JobPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { activeProfileId, webActionsEnabled } = useMe();
  const [job, setJob] = useState<FeedJob | null>(null);
  const [events, setEvents] = useState<LifecycleEventView[]>([]);
  const [error, setError] = useState(false);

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
        setEvents(
          (r.events ?? []).map((e) => {
            const ev = e as Record<string, unknown>;
            return {
              id: typeof ev.id === "number" ? ev.id : 0,
              type: typeof ev.type === "string" ? ev.type : "",
              outcome: typeof ev.outcome === "string" ? ev.outcome : null,
              occurred_at: typeof ev.occurred_at === "string" ? ev.occurred_at : null,
            };
          }),
        );
      })
      .catch(() => setError(true));
  }, [id, activeProfileId]);

  useEffect(load, [load]);

  function handleChanged(status: string, undo: UndoPayload | null) {
    if (undo) {
      const message =
        status === "archived" ? "Archived" : status === "queued" ? "To prepare" : status;
      navigate("/", { state: { pendingUndo: { jobId: id, message, undo } } });
    } else {
      load();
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
        <h2>My note</h2>
        {webActionsEnabled ? (
          <NoteEditor jobId={job.id} note={job.notes} onDirtyChange={() => {}} />
        ) : (
          job.notes && <p className="job__reason">{job.notes}</p>
        )}
      </section>

      {events.length > 0 && (
        <section className="job__section">
          <h2>Timeline</h2>
          <ul className="timeline">
            {events.map((e) => (
              <li key={e.id} className="timeline__item">
                <span className="timeline__label">{eventLabel(e)}</span>
                <span className="timeline__date">{eventDate(e)}</span>
              </li>
            ))}
          </ul>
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

      {webActionsEnabled && <ActionBar jobId={job.id} onChanged={handleChanged} />}

      <a className="streamlit-link" href={`${STREAMLIT_BASE}/job_detail?id=${job.id}`}>
        Open in Streamlit →
      </a>
    </div>
  );
}
