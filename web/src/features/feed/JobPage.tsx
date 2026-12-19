import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, ArrowUpRight, MoreHorizontal } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import { api, FeedJob, Preparation, toFeedJob, Transition, UndoPayload } from "../../lib/api";
import { activeScore } from "../../lib/score";
import { label } from "../../lib/labels";
import { ageOf } from "../../lib/format";
import { useMe } from "../../lib/me-context";
import { STREAMLIT_BASE } from "../../lib/config";
import { ScoreBadge } from "../../components/ScoreBadge";
import { StatusPill } from "../../components/StatusPill";
import { AttrPill } from "../../components/AttrPill";
import { ActionBar } from "../job/ActionBar";
import { PrepareStatusCard } from "../application/PrepareEntry";
import { PrepareSheet } from "../application/PrepareSheet";
import { barModel } from "../job/actionBarModel";
import { canPrepare, primaryAction } from "../application/preparation";
import { NoteEditor } from "../job/NoteEditor";
import { statusChangeOutcome } from "./jobPageState";
import {
  factText,
  FACT_LABELS,
  FACT_ORDER,
  isOpenByDefault,
  presentSections,
  SECTION_LABELS,
} from "./jobSections";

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
  const { activeProfileId, webActionsEnabled, cvPrepareEnabled } = useMe();
  const [job, setJob] = useState<FeedJob | null>(null);
  const [events, setEvents] = useState<LifecycleEventView[]>([]);
  const [error, setError] = useState(false);
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [transitions, setTransitions] = useState<Transition[] | null>(null);
  const [prep, setPrep] = useState<Preparation | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [statusVersion, setStatusVersion] = useState(0);
  const [confirmation, setConfirmation] = useState<string | null>(null);
  const [sections, setSections] = useState<Record<string, string> | null>(null);
  const [keyFacts, setKeyFacts] = useState<Record<string, unknown> | null>(null);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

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
        const secs =
          r.sections && typeof r.sections === "object"
            ? (r.sections as Record<string, string>)
            : null;
        setSections(secs);
        setCollapsed(
          new Set(presentSections(secs).filter((k) => !isOpenByDefault(k))),
        );
        setKeyFacts(
          r.key_facts && typeof r.key_facts === "object"
            ? (r.key_facts as Record<string, unknown>)
            : null,
        );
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

  useEffect(() => {
    if (!id || !webActionsEnabled) return;
    api.nextStatuses(id).then((r) => setTransitions(r.allowed)).catch(() => setTransitions([]));
  }, [id, webActionsEnabled, statusVersion, job?.status]);

  // Coming back to this page (another tab, the CV approved elsewhere) refreshes what the buttons offer.
  useEffect(() => {
    const refresh = () => { if (document.visibilityState === "visible") { load(); setStatusVersion((v) => v + 1); api.preparation(id!).then(setPrep).catch(() => null); } };
    document.addEventListener("visibilitychange", refresh);
    return () => document.removeEventListener("visibilitychange", refresh);
  }, [load, id]);

  useEffect(() => {
    if (!id || !canPrepare({ webActionsEnabled, cvPrepareEnabled })) return;
    api.preparation(id).then(setPrep).catch(() => setPrep(null));
  }, [id, webActionsEnabled, cvPrepareEnabled]);

  async function saveForLater() {
    setMoreOpen(false);
    try {
      const r = await api.setStatus(id!, "queued");
      handleChanged("queued", r.undo);
    } catch {
      setConfirmation("Couldn't save, try again.");
    }
  }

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

  function toggleSection(key: string) {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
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

  // 054: the primary action follows the CV run; without the agent the old bar stays.
  const showPrepare = canPrepare({ webActionsEnabled, cvPrepareEnabled })
    && (job.status === "new" || job.status === "queued" || job.status == null || prep?.run != null);
  const action = primaryAction(prep?.run ?? null);
  const menu = barModel(transitions ?? [], showPrepare);
  function openAction() {
    if (action.target === "sheet") setSheetOpen(true);
    else navigate(`/jobs/${job!.id}/${action.target}`);
  }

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
              {menu.saveForLater && (
                <button type="button" role="menuitem" className="job-topbar__menu-item" onClick={saveForLater}>
                  {menu.saveForLater.label}
                </button>
              )}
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

      {/* 050 — key facts, only the ones stated */}
      {keyFacts && FACT_ORDER.some((f) => keyFacts[f]) && (
        <div className="job-card">
          <h2 className="job-card__title">Key facts</h2>
          <ul className="key-facts">
            {FACT_ORDER.filter((f) => keyFacts[f]).map((f) => (
              <li key={f} className="key-facts__item">
                <span className="key-facts__label">{FACT_LABELS[f]}</span>
                <span className="key-facts__value">{factText(keyFacts[f])}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* 050 — "In short", the scorer's existing summary, AI-labelled */}
      {job.summary && (
        <div className="job-card">
          <h2 className="job-card__title">
            In short <span className="job-card__ai">AI-written</span>
          </h2>
          <p className="job__reason">{job.summary}</p>
        </div>
      )}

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

      {/* 050 — collapsible sections, or the raw description as fallback */}
      {sections && presentSections(sections).length > 0 ? (
        <div className="job-sections">
          {presentSections(sections).map((key) => (
            <section key={key} className="job-card">
              <button
                type="button"
                className="job-section__toggle"
                aria-expanded={!collapsed.has(key)}
                onClick={() => toggleSection(key)}
              >
                {SECTION_LABELS[key]}
              </button>
              {!collapsed.has(key) && (
                <div className="job__description">
                  <ReactMarkdown rehypePlugins={[rehypeSanitize]}>
                    {sections[key]}
                  </ReactMarkdown>
                </div>
              )}
            </section>
          ))}
        </div>
      ) : (
        job.description && (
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
        )
      )}

      {/* 054 — prepare the CV in the app (only for jobs not yet acted on beyond the queue) */}
      {showPrepare && <PrepareStatusCard run={prep?.run ?? null} />}

      {/* J7 — sticky action bar (re-keyed after a change so next-statuses refetch) */}
      {webActionsEnabled && (
        <ActionBar jobId={job.id} transitions={transitions} onChanged={handleChanged}
                   prepare={showPrepare ? { label: action.label, onClick: openAction } : null} />
      )}

      {sheetOpen && (
        <PrepareSheet jobId={job.id} onClose={() => setSheetOpen(false)}
                      onStarted={() => { setSheetOpen(false); navigate(`/jobs/${job.id}/prepare`); }} />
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
