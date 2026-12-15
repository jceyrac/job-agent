import { label } from "./labels";

/**
 * "Company · location · work mode" for a job row. The work mode is dropped when the
 * location already says it ("Remote" + remote, "Remote, Switzerland" + remote), so a
 * row never reads "Remote · Remote".
 */
export function rowMeta(job: {
  company: string | null;
  location: string | null;
  work_mode: string | null;
}): string {
  const mode = label(job.work_mode);
  const loc = job.location?.trim() || null;
  const redundant = !!mode && !!loc && loc.toLowerCase().includes(mode.toLowerCase());
  return [job.company, loc, redundant ? null : mode].filter(Boolean).join(" · ");
}
