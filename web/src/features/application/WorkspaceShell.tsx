import { useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api } from "../../lib/api";
import { badgeFor, type Badge } from "../applications/applicationsOrder";

export interface WorkspaceJob { title: string; company: string }

export function useWorkspaceJob(id: string): WorkspaceJob | null {
  const [job, setJob] = useState<WorkspaceJob | null>(null);
  useEffect(() => {
    api.job(id)
      .then((r) => {
        const j = r.job as { title?: unknown; company?: unknown };
        setJob({ title: typeof j.title === "string" ? j.title : "", company: typeof j.company === "string" ? j.company : "" });
      })
      .catch(() => setJob(null));
  }, [id]);
  return job;
}

// The shared frame of the workspace boards (S054-Progress/Fix/Review/Changes/Ready): back + company,
// then the job title, a one-line subtitle and the run's pill, then the content and a bottom action bar.
export function WorkspaceShell({ job, subtitle, badge, bottom, children }: {
  job: WorkspaceJob | null;
  subtitle?: string;
  badge?: Badge | null;
  bottom?: ReactNode;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  const pill = badge ? badgeFor(badge) : null;
  return (
    <div className="ws">
      <header className="ws__bar">
        <button type="button" className="job-topbar__icon" aria-label="Back" onClick={() => navigate(-1)}>
          <ArrowLeft size={20} aria-hidden />
        </button>
        <h1 className="ws__company">{job?.company || "Application"}</h1>
      </header>
      <div className="ws__head">
        <div className="ws__headtext">
          <div className="ws__title">{job?.title ?? ""}</div>
          {subtitle && <div className="ws__sub">{subtitle}</div>}
        </div>
        {pill && <span className={`prep-badge prep-badge--${pill.tone}`}>{pill.text}</span>}
      </div>
      {children}
      {bottom && <div className="ws__bottom">{bottom}</div>}
    </div>
  );
}
