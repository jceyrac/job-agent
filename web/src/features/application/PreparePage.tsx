import { useCallback, useEffect, useState } from "react";
import { Check } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { screenFor } from "./review";
import { api, type Preparation } from "../../lib/api";
import { CURRENT_STEP_HINT, LEAVE_NOTE, SLOW_TEXT, elapsedLabel, isSlow, pollInterval, startedAgo, stepList, stepSeconds } from "./preparation";
import { FixPanel } from "./FixPanel";
import { fixSubtitle } from "./fix";
import { WorkspaceShell, useWorkspaceJob } from "./WorkspaceShell";

// Boards S054-Progress and S054-Fix: the run's steps, refreshed every 3 s while the runner works;
// a run waiting on missing details shows the Fix form in place of the steps.
export function PreparePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const job = useWorkspaceJob(id);
  const [prep, setPrep] = useState<Preparation | null>(null);
  const [failed, setFailed] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  const load = useCallback(() => {
    api.preparation(id).then((p) => { setPrep(p); setFailed(false); }).catch(() => setFailed(true));
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const run = prep?.run ?? null;
  useEffect(() => {
    if (screenFor(run?.status) === "review") navigate(`/jobs/${id}/review`, { replace: true });
  }, [run?.status, id, navigate]);
  const every = pollInterval(run);
  useEffect(() => {
    if (every == null) return;
    const t = window.setInterval(load, every);
    return () => window.clearInterval(t);
  }, [every, load]);

  const steps = stepList(run);
  const working = run != null && (run.status === "queued" || run.status === "running");
  useEffect(() => {                       // the elapsed time ticks once a second while the runner works
    if (!working) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [working]);
  const secs = working ? stepSeconds(run, now) : null;
  const slow = working && isSlow(run, now);
  const fixing = run != null && run.status === "needs_you" && run.gate?.kind === "fix";
  const badge = run
    ? { status: run.status, step: run.step, needs_you: run.status === "needs_you" || run.status === "awaiting_approval" }
    : null;

  async function stop() {
    await api.decide(id, { kind: "stop" }).catch(() => null);
    load();
  }
  async function retry() {
    await api.retryPreparation(id).catch(() => null);
    load();
  }

  const subtitle = fixing ? fixSubtitle(run.gate?.fields.length ?? 0) : run ? startedAgo(run.created_at) : undefined;

  return (
    <WorkspaceShell
      job={job}
      subtitle={subtitle}
      badge={badge}
      bottom={
        working ? (
          <button type="button" className="ws__btn ws__btn--wide" onClick={stop}>Stop preparation</button>
        ) : run?.status === "failed" ? (
          <button type="button" className="ws__btn ws__btn--primary ws__btn--wide" onClick={retry}>Retry</button>
        ) : undefined
      }
    >
      {failed && !prep && <p className="prepare__error" role="alert">Couldn't load the preparation.</p>}
      {prep && prep.service === "down" && working && (
        <p className="prepare__notice" role="status">
          The CV service isn't running right now. Your run will continue when it is back.
        </p>
      )}
      {prep && !run && <p className="prepare__hint">No preparation started for this job.</p>}
      {fixing && run ? (
        <FixPanel key={run.gate?.seq} jobId={id} run={run} onChanged={load} />
      ) : (
        run && (
          <>
            <section className="ws__card">
              <ol className="steps" aria-label="Preparation steps">
                {steps.map((s) => (
                  <li key={s.key} className={`steps__item steps__item--${s.state}`}
                      aria-current={s.state === "current" ? "step" : undefined}>
                    <span className="steps__dot" aria-hidden>
                      {s.state === "done" && <Check size={14} />}
                      {s.state === "current" && (working ? <span className="steps__spinner" /> : <span className="steps__core" />)}
                    </span>
                    <span className="steps__text">
                      <span className="steps__label">
                        {s.label}{s.state === "current" && working && s.key !== "approval" ? "…" : ""}
                        {s.state === "current" && working && secs != null && s.key !== "approval" && (
                          <span className="steps__elapsed"> {elapsedLabel(secs)}</span>
                        )}
                      </span>
                      {s.state === "current" && slow && <span className="steps__slow" role="status">{SLOW_TEXT}</span>}
                      {s.state === "current" && s.key !== "approval" && run.status !== "failed" && (
                        <span className="steps__hint">{CURRENT_STEP_HINT}</span>
                      )}
                      {s.state === "failed" && <span className="steps__hint">Failed</span>}
                    </span>
                  </li>
                ))}
              </ol>
            </section>
            {working && <p className="ws__note">{LEAVE_NOTE}</p>}
            {run.status === "failed" && <p className="prepare__error" role="alert">{run.error || "The preparation failed."}</p>}
          </>
        )
      )}
    </WorkspaceShell>
  );
}
