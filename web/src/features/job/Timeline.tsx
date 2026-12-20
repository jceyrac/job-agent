import { useState } from "react";
import { EventSheet, type TimelineEvent } from "./EventSheet";
import { shortDate } from "../applications/trackingRowModel";
import { INTERVIEW_TYPES, type WhatKey } from "./eventDraftModel";

export function eventLabel(e: TimelineEvent): string {
  switch (e.type) {
    case "application_submitted": return "Applied";
    case "interview_invited": return "Interview invited";
    case "interview": {
      const t = INTERVIEW_TYPES.find((x) => x.value === e.interview_type)?.label;
      const round = e.interview_round ? `Round ${e.interview_round}` : "";
      return ["Interview", [round, t?.toLowerCase()].filter(Boolean).join(" · ")].filter(Boolean).join(" — ");
    }
    case "decision_received": return e.outcome === "positive" ? "Offer" : "Rejected";
    case "withdrawn": return "Withdrawn";
    case "checked": return "Checked, no news";
    default: return e.type;
  }
}

// The editable timeline (spec 058, board S058-Timeline): newest first; a tap opens the event;
// "Add past event" and "Log interview" open the same sheet.
export function Timeline({
  jobId, status, events, editable, onChanged,
}: {
  jobId: string;
  status: string;
  events: TimelineEvent[];
  editable: boolean;
  onChanged: () => void;
}) {
  const [sheet, setSheet] = useState<{ editing: TimelineEvent | null; what?: WhatKey } | null>(null);
  const today = new Date();
  const newestFirst = [...events].sort((a, b) =>
    (b.occurred_at ?? "").localeCompare(a.occurred_at ?? "") || b.id - a.id);

  return (
    <section className="job-card">
      <h2 className="job-card__title">Timeline</h2>
      {newestFirst.length === 0 && <p className="job__reason">No events yet.</p>}
      <ul className="timeline">
        {newestFirst.map((e) => (
          <li key={e.id} className="timeline__item">
            {editable ? (
              <button type="button" className="timeline__button" onClick={() => setSheet({ editing: e })}
                      aria-label={`${eventLabel(e)}, ${shortDate(e.occurred_at, today)}. Edit`}>
                <span className="timeline__label">{eventLabel(e)}</span>
                <span className="timeline__date">{shortDate(e.occurred_at, today)}</span>
              </button>
            ) : (
              <>
                <span className="timeline__label">{eventLabel(e)}</span>
                <span className="timeline__date">{shortDate(e.occurred_at, today)}</span>
              </>
            )}
          </li>
        ))}
      </ul>
      {editable && (
        <div className="timeline__actions">
          <button type="button" className="chip" onClick={() => setSheet({ editing: null })}>Add past event</button>
          <button type="button" className="chip" onClick={() => setSheet({ editing: null, what: "interview" })}>Log interview</button>
        </div>
      )}
      {sheet && (
        <EventSheet
          jobId={jobId} status={status} events={events} editing={sheet.editing} initialWhat={sheet.what}
          onClose={() => setSheet(null)}
          onSaved={() => { setSheet(null); onChanged(); }}
        />
      )}
    </section>
  );
}
