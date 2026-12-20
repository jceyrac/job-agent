import { useState } from "react";
import { useSheet } from "../../components/useSheet";
import { INTERVIEW_TYPES, WHAT, buildEventBody, buildPatchBody, suggestedRound, type EventDraft, type WhatKey } from "./eventDraftModel";
import { api } from "../../lib/api";
import { localDateISO } from "./ActionBar";

export interface TimelineEvent {
  id: number;
  type: string;
  outcome: string | null;
  occurred_at: string | null;
  notes: string | null;
  interview_type: string | null;
  interview_round: number | null;
}

function whatOf(e: TimelineEvent): WhatKey {
  switch (e.type) {
    case "application_submitted": return "applied";
    case "interview_invited": return "invited";
    case "interview": return "interview";
    case "decision_received": return e.outcome === "positive" ? "offer" : "rejected";
    case "withdrawn": return "withdrew";
    default: return "checked";
  }
}

// Add past event / Log interview / edit an event (board S058-Event-Sheet).
// The date is required and never prefilled: back-dating is the normal case.
export function EventSheet({
  jobId, status, events, editing, initialWhat, onSaved, onClose,
}: {
  jobId: string;
  status: string;
  events: TimelineEvent[];
  editing: TimelineEvent | null;
  initialWhat?: WhatKey;
  onSaved: () => void;
  onClose: () => void;
}) {
  const ref = useSheet(onClose);
  const [draft, setDraft] = useState<EventDraft>(() => editing
    ? {
        what: whatOf(editing), date: (editing.occurred_at ?? "").slice(0, 10), notes: editing.notes ?? "",
        interviewType: (editing.interview_type as EventDraft["interviewType"]) ?? null, round: editing.interview_round,
      }
    : {
        what: initialWhat ?? "applied", date: "", notes: "", interviewType: null,
        round: initialWhat === "interview" ? suggestedRound(events) : null,
      });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const today = new Date();
  const isInterview = draft.what === "interview";

  async function save() {
    setError(null);
    const built = editing
      ? buildPatchBody(draft, editing.type, today)
      : buildEventBody(draft, status, today);
    if (!built.ok) { setError(built.error); return; }
    setPending(true);
    try {
      if (editing) await api.editEvent(jobId, editing.id, built.body as Record<string, unknown>);
      else await api.addEvent(jobId, built.body as unknown as Record<string, unknown>);
      onSaved();
    } catch {
      setError("Couldn't save. Check the date and try again.");
    } finally {
      setPending(false);
    }
  }

  async function remove() {
    if (!editing) return;
    setPending(true);
    try {
      await api.deleteEvent(jobId, editing.id);
      onSaved();
    } catch {
      setError("Couldn't delete. Try again.");
      setPending(false);
    }
  }

  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div ref={ref} className="sheet event-sheet" role="dialog" aria-modal="true"
           aria-label={editing ? "Edit event" : "Add past event"} onClick={(e) => e.stopPropagation()}>
        <p className="sheet__title">{editing ? "Edit event" : isInterview ? "Log interview" : "Add past event"}</p>

        {!editing && (
          <fieldset className="event-sheet__what">
            <legend className="filter-sheet__label">What happened</legend>
            {WHAT.map((w) => (
              <label key={w.key} className="pick-row">
                <input type="radio" name="what" checked={draft.what === w.key}
                       onChange={() => setDraft({ ...draft, what: w.key, round: w.key === "interview" ? draft.round ?? suggestedRound(events) : draft.round })} />
                <span>{w.label}</span>
              </label>
            ))}
          </fieldset>
        )}

        {(isInterview) && (
          <>
            <fieldset className="event-sheet__what">
              <legend className="filter-sheet__label">Interview type</legend>
              <div className="filter-sheet__chips">
                {INTERVIEW_TYPES.map((t) => (
                  <label key={t.value} className={`chip ${draft.interviewType === t.value ? "active" : ""}`}>
                    <input type="radio" name="itype" className="visually-hidden" checked={draft.interviewType === t.value}
                           onChange={() => setDraft({ ...draft, interviewType: t.value })} />
                    {draft.interviewType === t.value ? "✓ " : ""}{t.label}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="field">
              <span className="filter-sheet__label">Round</span>
              <input type="number" min={1} inputMode="numeric" className="reason-picker__note" value={draft.round ?? ""}
                     onChange={(e) => setDraft({ ...draft, round: e.target.value === "" ? null : Number(e.target.value) })} />
            </label>
          </>
        )}

        <label className="field">
          <span className="filter-sheet__label">Date</span>
          <input type="date" className="reason-picker__note" value={draft.date} max={localDateISO(today)}
                 onChange={(e) => setDraft({ ...draft, date: e.target.value })} aria-required="true" />
        </label>
        <label className="field">
          <span className="filter-sheet__label">Notes (optional)</span>
          <input className="reason-picker__note" value={draft.notes}
                 onChange={(e) => setDraft({ ...draft, notes: e.target.value })} />
        </label>

        {error && <p className="action-bar__error" role="alert">{error}</p>}

        {confirmDelete ? (
          <div className="sheet__actions">
            <button type="button" className="button-primary" disabled={pending} onClick={remove}>Delete this event</button>
            <button type="button" onClick={() => setConfirmDelete(false)}>Keep it</button>
          </div>
        ) : (
          <div className="sheet__actions">
            <button type="button" className="button-primary" disabled={pending} onClick={save}>
              {editing ? "Save" : "Add event"}
            </button>
            <button type="button" onClick={onClose}>Cancel</button>
            {editing && <button type="button" className="button-danger" onClick={() => setConfirmDelete(true)}>Delete</button>}
          </div>
        )}
      </div>
    </div>
  );
}
