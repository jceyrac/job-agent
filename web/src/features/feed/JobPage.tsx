import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, ArrowUpRight, MoreHorizontal } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import { api, FeedJob, toFeedJob, UndoPayload } from "../../lib/api";
import { activeScore } from "../../lib/score";
import { label } from "../../lib/labels";
import { ageOf } from "../../lib/format";
import { useMe } from "../../lib/me-context";
import { STREAMLIT_BASE } from "../../lib/config";
import { ScoreBadge } from "../../components/ScoreBadge";
import { StatusPill } from "../../components/StatusPill";
import { AttrPill } from "../../components/AttrPill";
import { ActionBar } from "../job/ActionBar";
import { NoteEditor } from "../job/NoteEditor";
import { statusChangeOutcome } from "./jobPageState";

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
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [statusVersion, setStatusVersion] = useState(0);
  const [confirmation, setConfirmation] = useState<string | null>(null);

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

  useEffect(() => {
    if (!confirmation) return;
    const t = setTimeout(() => setConfirmation(null), 4000);
    return () => clearTimeout(t);
  }, [confirmation]);

  function handleChanged(status: string, undo: UndoPayload | null, occurredAt?: string) {
    const outcome = statusChangeOutcome(status, undo, occurredAt);
    if (outcome.kind === "navigate") {
      navigate("/", {
        state: { pendingUndo: { jobId: id, message: outcome.message, undo: outcome.undo } },
      });
    } else {
      load();
      setStatusVersion((v) => v + 1);
      setConfirmation(outcome.confirmation);
    }
  }

  if (error) return <div className="empty">Job not found.</div>;
  if (!job) return <div className="loading-row">Loading…</div>;

  const age = ageOf(job.first_seen);
  const actedOn = job.status !== "new" && job.status != null;
  const pills = [
    label(job.work_mode),
    label(job.geo_zone),
    label(job.company_size),
    label(job.contract_type),
  ].filter(Boolean) as string[];

  return (
    <div className="job-page">
      {/* J1 — top bar: back · (⋯ menu) · open original */}
      <header className="job-topbar">
        <button
          type="button"
          className="job-topbar__icon"
          onClick={() => navigate(-1)}
          aria-label="Back"
        >
          <ArrowLeft size={20} aria-hidden />
        </button>
        <div className="job-topbar__spacer" />
        {job.url && (
          <a
            className="job-topbar__icon"
            href={job.url}
            target="_blank"
            rel="noreferrer"
            aria-label="Open original posting"
          >
            <ArrowUpRight size={20} aria-hidden />
          </a>
        )}
        <div className="job-topbar__menu-wrap">
          <button
            type="button"
            className="job-topbar__icon"
            aria-label="More options"
            aria-expanded={moreOpen}
            onClick={() => setMoreOpen((v) => !v)}
          >
            <MoreHorizontal size={20} aria-hidden />
          </button>
          {moreOpen && (
            <div className="job-topbar__menu-pop" role="menu">
              <a
                role="menuitem"
                href={`${STREAMLIT_BASE}/job_detail?id=${job.id}`}
                target="_blank"
                rel="noreferrer"
                onClick={() => setMoreOpen(false)}
              >
                Open in Streamlit
              </a>
            </div>
          )}
        </div>
      </header>

      {/* J2 — header: title, one meta line, one row of pills */}
      <h1 className="job__title">{job.title}</h1>
      <p className="job__meta">
        {job.company && (
          job.url ? (
            <a className="job__company-link" href={job.url} target="_blank" rel="noreferrer">
              {job.company}
            </a>
          ) : (
            <span>{job.company}</span>
          )
        )}
        {job.location && <span> · {job.location}</span>}
        {age && <span> · posted {age}</span>}
      </p>
      <div className="job__pills">
        {actedOn && <StatusPill status={job.status} />}
        <ScoreBadge score={job.score} />
        {pills.map((p) => (
          <AttrPill key={p}>{p}</AttrPill>
        ))}
      </div>

      {/* J3 — score card: badge + reason side by side */}
      {job.reason && (
        <div className="job-card job-card--score">
          <ScoreBadge score={job.score} />
          <p className="job__reason">{job.reason}</p>
        </div>
      )}

      {/* J5 — note + timeline (only for jobs you've acted on) */}
      {actedOn && (
        <>
          <section className="job-card">
            <h2 className="job-card__title">My note</h2>
            {webActionsEnabled ? (
              <NoteEditor jobId={job.id} note={job.notes} onDirtyChange={() => {}} />
            ) : (
              job.notes && <p className="job__reason">{job.notes}</p>
            )}
          </section>

          {events.length > 0 && (
            <section className="job-card">
              <h2 className="job-card__title">Timeline</h2>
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
        </>
      )}

      {/* J4 — seen on: one small meta line */}
      {job.source && (
        <p className="job__seen">
          Seen on {job.source}
          {job.url && (
            <>
              {" · "}
              <a className="job__seen-link" href={job.url} target="_blank" rel="noreferrer">
                original posting
              </a>
            </>
          )}
        </p>
      )}

      {/* J6 — description, collapsed to ~8 lines */}
      {job.description && (
        <section className="job__desc-section">
          <div
            className={`job__description ${descriptionExpanded ? "" : "job__description--collapsed"}`}
          >
            <ReactMarkdown rehypePlugins={[rehypeSanitize]}>
              {job.description}
            </ReactMarkdown>
          </div>
          <button
            type="button"
            className="job__show-more"
            aria-expanded={descriptionExpanded}
            onClick={() => setDescriptionExpanded((v) => !v)}
          >
            {descriptionExpanded ? "Show less" : "Show full description"}
          </button>
        </section>
      )}

      {/* J7 — sticky action bar (re-keyed after a change so next-statuses refetch) */}
      {webActionsEnabled && (
        <ActionBar key={statusVersion} jobId={job.id} onChanged={handleChanged} />
      )}

      {/* J9 — confirmation after an in-place status change */}
      {confirmation && (
        <div className="confirmation-bar" role="status">
          {confirmation}
        </div>
      )}
    </div>
  );
}
