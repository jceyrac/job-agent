import { useCallback, useEffect, useState } from "react";
import { Check, AlertTriangle } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type Preparation } from "../../lib/api";
import { decisionOutcome } from "./fix";
import { decisionRows, documentsModel, fileUrl, findingCards, findingsLine, notesLine, notesRows, pageUrl, reviewState, screenFor, versionsRows, warningLine, type SummaryView } from "./review";
import { PagesViewer } from "./PagesViewer";
import { ReviseSheet } from "./ReviseSheet";
import { WorkspaceShell, useWorkspaceJob } from "./WorkspaceShell";

type Tab = "cv" | "changes" | "versions";
const TABS: { key: Tab; label: string }[] = [
  { key: "cv", label: "CV" }, { key: "changes", label: "What changed" }, { key: "versions", label: "Versions" },
];

// Boards S054-Review, S054-Changes: the rendered pages, what the agent decided, Revise and Approve.
export function ReviewPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const job = useWorkspaceJob(id);
  const [prep, setPrep] = useState<Preparation | null>(null);
  const [summary, setSummary] = useState<SummaryView | null>(null);
  const [tab, setTab] = useState<Tab>("cv");
  const [revise, setRevise] = useState<string | null>(null);   // null = closed, else the prefilled note
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [viewer, setViewer] = useState<{ version: number; page: number } | null>(null);   // what the full-screen view shows

  const load = useCallback(() => {
    api.preparation(id).then(setPrep).catch(() => setPrep(null));
  }, [id]);
  useEffect(() => { load(); }, [load]);

  const run = prep?.run ?? null;
  const latest = prep?.versions[0] ?? null;
  const state = reviewState(run?.status ?? "");

  useEffect(() => {
    if (!latest) return;
    api.versionDetail(id, latest.version).then((v) => setSummary(v.summary as SummaryView)).catch(() => setSummary(null));
  }, [id, latest?.version]);

  // A revision in progress belongs on the timeline; it brings the owner back here when ready.
  useEffect(() => {
    if (screenFor(run?.status) === "prepare") navigate(`/jobs/${id}/prepare`, { replace: true });
  }, [run?.status, id, navigate]);

  async function approve() {
    if (!run?.gate || !latest) return;
    setPending(true);
    setMessage(null);
    try {
      const r = await api.decide(id, { kind: "approve", gate_seq: run.gate.seq, version: latest.version });
      const out = decisionOutcome(r.status, r.body);
      if (out.kind === "error" || out.kind === "missing") setMessage("Couldn't approve — try again.");
      else if (out.kind === "already") setMessage("Already decided, possibly on another device.");
      load();
    } catch {
      setMessage("Couldn't approve — try again.");
    } finally {
      setPending(false);
    }
  }

  async function keep(findingId: string) {
    if (!latest) return;
    const r = await api.keepFinding(id, latest.version, findingId);
    if (r.status === 200) setSummary((r.body as { summary: SummaryView }).summary);
    else setMessage("Couldn't keep it — try again.");
  }

  // Findings (term, field, actions) when the version has them; the plain check line for older versions.
  const warn = latest ? (summary?.findings ? findingsLine(summary) : warningLine(latest)) : null;
  const docs = documentsModel(run?.status ?? "", prep?.approved_version ?? null, latest?.version ?? null);
  const pagesOf = (n: number) => Array.from({ length: prep?.versions.find((v) => v.version === n)?.page_count ?? 0 }, (_, i) => i + 1);
  const pages = latest ? pagesOf(latest.version) : [];
  const subtitle = latest
    ? tab === "changes" ? `Version ${latest.version} · built from master CV v${latest.master_version ?? "?"}` : `Version ${latest.version}`
    : undefined;

  return (
    <WorkspaceShell
      job={job}
      subtitle={subtitle}
      badge={run ? { status: run.status, step: run.step, needs_you: state.canApprove } : null}
      bottom={
        <>
          <button type="button" className="ws__btn" disabled={!state.canRevise || pending} onClick={() => setRevise("")}>Revise</button>
          <button type="button" className="ws__btn ws__btn--primary ws__btn--wide" disabled={!state.canApprove || pending} onClick={approve}
                  title={state.canApprove ? undefined : "Available when a version is waiting for your approval"}>
            <Check size={16} aria-hidden /> Approve
          </button>
        </>
      }
    >
      <div className="tabs" role="tablist" aria-label="Review">
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} className="tabs__item" onClick={() => setTab(t.key)}>
            {t.label}
          </button>
        ))}
      </div>
      {message && <p className="prepare__error" role="status">{message}</p>}

      {docs.show && docs.version != null && (
        <section className="ws__card" aria-label="Documents">
          <h2 className="job-card__title">{docs.heading}</h2>
          <ul className="decisions">
            {docs.downloads.map((d) => (
              <li key={d.kind} className="decisions__row">
                <a className="streamlit-link" href={fileUrl(id, docs.version!, d.kind)}>{d.label}</a>
              </li>
            ))}
          </ul>
          {docs.markApplied ? (
            <>
              <p className="ws__note">Send it yourself, then mark the job as applied.</p>
              <button type="button" className="ws__btn ws__btn--primary" onClick={() => navigate(`/jobs/${id}`)}>Mark as applied</button>
            </>
          ) : (
            <p className="ws__note">Approve the version first to confirm it as the one you send.</p>
          )}
        </section>
      )}

      {tab === "cv" && latest && (
        <>
          {warn && (
            <div className="ws__warn" role="status"><AlertTriangle size={16} aria-hidden /><span>{warn}</span></div>
          )}
          {summary && notesLine(summary) && (
            <div className="ws__warn" role="status"><AlertTriangle size={16} aria-hidden /><span>{notesLine(summary)}</span></div>
          )}
          <div className="pages">
            {pages.map((p) => (
              <img key={p} id={`cv-page-${p}`} className="pages__img" src={pageUrl(id, latest.version, p)}
                   alt={`CV page ${p} of ${latest.page_count}`} loading="lazy" onClick={() => setViewer({ version: latest.version, page: p })} />
            ))}
          </div>
          <div className="pages__meta">
            <span className="pages__chips" role="group" aria-label="Pages">
              {pages.map((p) => (
                <button key={p} type="button" className="pages__chip" aria-label={`Page ${p} of ${pages.length}`}
                        onClick={() => document.getElementById(`cv-page-${p}`)?.scrollIntoView?.({ behavior: "smooth", block: "start" })}>
                  {p}
                </button>
              ))}
            </span>
            <span>{latest.page_count} page{latest.page_count === 1 ? "" : "s"}</span>
            <button type="button" className="streamlit-link" onClick={() => setViewer({ version: latest.version, page: 1 })}>Open full screen</button>
          </div>
        </>
      )}

      {tab === "changes" && (
        <>
          {summary && findingCards(summary).length > 0 && (
            <section className="ws__card" aria-label="Findings">
              <h2 className="job-card__title">Findings</h2>
              {findingCards(summary).map((f) => (
                <article key={f.id} className="finding">
                  <h3 className="finding__title">{f.title}</h3>
                  {(f.term || f.where) && (
                    <p className="finding__where">
                      {f.term && <code className="finding__term">{f.term}</code>} {f.where}
                    </p>
                  )}
                  {f.parts && (
                    <p className="finding__ctx">{f.parts.before}<mark className="finding__mark">{f.parts.mark}</mark>{f.parts.after}</p>
                  )}
                  {f.hint && <p className="finding__hint">{f.hint}</p>}
                  <div className="finding__actions">
                    {f.removeNote && (
                      <button type="button" className="ws__btn" disabled={!state.canRevise || pending} onClick={() => setRevise(f.removeNote)}>Remove it</button>
                    )}
                    <button type="button" className="ws__btn" onClick={() => keep(f.id)}>Keep it</button>
                  </div>
                </article>
              ))}
            </section>
          )}
          <section className="ws__card">
            <h2 className="job-card__title">Decisions</h2>
            <ul className="decisions">
              {decisionRows(summary ?? {}).map((r, i) => (
                <li key={i} className="decisions__row">
                  <span className="decisions__area">{r.area}</span>
                  <span className="decisions__text">{r.text}</span>
                  <span className={`decisions__by decisions__by--${r.by.toLowerCase()}`}>{r.by}</span>
                </li>
              ))}
            </ul>
          </section>
          {summary && notesRows(summary).length > 0 && (
            <section className="ws__card" aria-label="Your notes">
              <h2 className="job-card__title">Notes</h2>
              <ul className="decisions">
                {notesRows(summary).map((n, i) => (
                  <li key={i} className="decisions__row decisions__row--stack">
                    <span className="decisions__area">{n.by}</span>
                    <span className="decisions__text">
                      {n.text}
                      {n.detail && <span className="decisions__sub">{n.detail}</span>}
                    </span>
                    <span className={`decisions__by decisions__by--${n.ok ? "agent" : "rule"}`}>{n.label}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <p className="ws__note">
            Agent: chosen by the AI for this job. Rule: fixed by your settings. Everything else comes from your master CV as is. To change one, tap Revise.
          </p>
        </>
      )}

      {tab === "versions" && (
        <ul className="decisions">
          {versionsRows(prep?.versions ?? []).map((v) => (
            <li key={v.version} className="decisions__row">
              <button type="button" className="versions__open" aria-label={`Open version ${v.version}`}
                      onClick={() => setViewer({ version: v.version, page: 1 })}>
                <span className="decisions__area">v{v.version}</span>
                <span className="decisions__text">
                  {v.label}
                  <span className="decisions__sub">{v.date}{v.detail ? ` · ${v.detail}` : ""}</span>
                </span>
                {v.approved && <span className="decisions__by decisions__by--rule">Approved</span>}
              </button>
            </li>
          ))}
        </ul>
      )}

      {viewer !== null && (
        <PagesViewer pages={pagesOf(viewer.version)} startAt={viewer.page} urlOf={(p) => pageUrl(id, viewer.version, p)} onClose={() => setViewer(null)} />
      )}

      {revise !== null && run?.gate && (
        <ReviseSheet jobId={id} gateSeq={run.gate.seq} initialText={revise} onClose={() => setRevise(null)}
                     onSent={() => { setRevise(null); navigate(`/jobs/${id}/prepare`); }} />
      )}
    </WorkspaceShell>
  );
}
