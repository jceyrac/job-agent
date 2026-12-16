import { cardStatus, type RunView } from "./preparation";

// "CV for this job": status only. The action lives in the job page's action bar (staging feedback).
export function PrepareStatusCard({ run }: { run: RunView | null }) {
  return (
    <section className="job-card" aria-label="CV for this job">
      <h2 className="job-card__title">CV for this job</h2>
      <p className="prepare__status">{cardStatus(run)}</p>
    </section>
  );
}
