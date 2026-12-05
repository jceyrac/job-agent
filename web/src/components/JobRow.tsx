import { Link } from "react-router-dom";
import { FeedJob } from "../lib/api";
import { label } from "../lib/labels";
import { ageOf } from "../lib/format";
import { ScoreBadge } from "./ScoreBadge";

// The design system's JobRow (U6): a flat ~60px list row — score badge, one-line
// title, one-line meta, age right-aligned, no card border.
export function JobRow({ job }: { job: FeedJob }) {
  const meta = [job.company, job.location, label(job.work_mode)]
    .filter(Boolean)
    .join(" · ");

  return (
    <Link to={`/jobs/${job.id}`} className="job-row">
      <span className="job-row__score">
        <ScoreBadge score={job.score} />
      </span>
      <span className="job-row__body">
        <span className="job-row__title">{job.title}</span>
        <span className="job-row__meta">{meta}</span>
      </span>
      <span className="job-row__age">{ageOf(job.first_seen)}</span>
    </Link>
  );
}
