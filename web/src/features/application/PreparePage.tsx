import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Check, Circle, Loader2, AlertTriangle } from "lucide-react";
import { api, type Preparation } from "../../lib/api";
import { pollInterval, stepList, needsYouLabel } from "./preparation";
import { FixPanel } from "./FixPanel";

// Board S054-Progress: the run's steps, refreshed every 3 s while the runner is working.
// Fix, review and ready screens arrive in the next phases; here a waiting run says what it waits for.
export function PreparePage() {
  const { id = "" } = useParams();
  const [prep, setPrep] = useState<Preparation | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    api.preparation(id).then((p) => { setPrep(p); setFailed(false); }).catch(() => setFailed(true));
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const run = prep?.run ?? null;
  const every = pollInterval(run);
  useEffect(() => {
    if (every == null) return;
    const t = window.setInterval(load, every);
    return () => window.clearInterval(t);
  }, [every, load]);

  const steps = stepList(run);
  const waiting = run && run.gate?.kind !== "fix" ? needsYouLabel(run.status) : null;
  const working = run != null && (run.status === "queued" || run.status === "running");

  async function stop() {
    await api.decide(id, { kind: "stop" }).catch(() => null);
    load();
  }
  async function retry() {
    await api.retryPreparation(id).catch(() => null);
    load();
  }

  return (
    <div className="prepare">
      <header className="feed__header">
        <h1 className="feed__title">Preparing your CV</h1>
      </header>
      {failed && !prep && <p className="prepare__error" role="alert">Couldn't load the preparation.</p>}
      {prep && prep.service === "down" && run && (run.status === "queued" || run.status === "running") && (
        <p className="prepare__notice" role="status">
          The CV service isn't running right now. Your run will continue when it is back.
        </p>
      )}
      {prep && !run && <p className="prepare__hint">No preparation started for this job.</p>}
      <ol className="steps" aria-label="Preparation steps">
        {steps.map((s) => (
          <li key={s.key} className={`steps__item steps__item--${s.state}`} aria-current={s.state === "current" ? "step" : undefined}>
            <span className="steps__icon" aria-hidden>
              {s.state === "done" && <Check size={18} />}
              {s.state === "current" && <Loader2 size={18} className="steps__spin" />}
              {s.state === "todo" && <Circle size={18} />}
              {s.state === "failed" && <AlertTriangle size={18} />}
            </span>
            <span className="steps__label">{s.label}</span>
            <span className="steps__state">
              {s.state === "done" ? "Done" : s.state === "current" ? "In progress" : s.state === "failed" ? "Failed" : ""}
            </span>
          </li>
        ))}
      </ol>
      {run && run.status === "needs_you" && run.gate?.kind === "fix" && (
        <FixPanel key={run.gate.seq} jobId={id} run={run} onChanged={load} />
      )}
      {working && (
        <p><button type="button" className="prepare__cancel" onClick={stop}>Stop preparation</button></p>
      )}
      {run?.status === "failed" && (
        <p><button type="button" className="prepare__start" onClick={retry}>Retry</button></p>
      )}
      {waiting && <p className="prepare__notice" role="status">{waiting}. Open it from Applications when you are ready.</p>}
      {run?.status === "failed" && <p className="prepare__error" role="alert">{run.error || "The preparation failed."}</p>}
      <p><Link className="streamlit-link" to={`/jobs/${id}`}>Back to the job</Link></p>
    </div>
  );
}
