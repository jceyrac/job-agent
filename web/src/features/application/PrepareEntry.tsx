import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Preparation } from "../../lib/api";
import { PrepareSheet } from "./PrepareSheet";

// The job page's way in: "Prepare CV" (opens the sheet), or "View preparation" when a run exists.
export function PrepareEntry({ jobId }: { jobId: string }) {
  const nav = useNavigate();
  const [prep, setPrep] = useState<Preparation | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    api.preparation(jobId).then(setPrep).catch(() => setPrep(null));
  }, [jobId]);

  const run = prep?.run ?? null;
  const active = run != null && run.status !== "stopped" && run.status !== "failed";
  return (
    <section className="job-card">
      <h2 className="job-card__title">CV for this job</h2>
      {active ? (
        <button type="button" className="prepare__open" onClick={() => nav(`/jobs/${jobId}/prepare`)}>
          View preparation
        </button>
      ) : (
        <button type="button" className="button-primary prepare__open" onClick={() => setOpen(true)}>
          Prepare CV
        </button>
      )}
      {open && (
        <PrepareSheet
          jobId={jobId}
          onClose={() => setOpen(false)}
          onStarted={() => { setOpen(false); nav(`/jobs/${jobId}/prepare`); }}
        />
      )}
    </section>
  );
}
