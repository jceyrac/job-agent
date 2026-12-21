import { useState } from "react";
import { X } from "lucide-react";
import { useSheet } from "../../components/useSheet";
import {
  INTERVIEW_TYPES, SHEET_CHOICES, availability, buildEventBody, buildPatchBody, needsApplied, suggestedRound,
  type EventDraft, type WhatKey,
} from "./eventDraftModel";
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

// Add past event / Log interview / edit an event (board S058-Event-Sheet): a bottom sheet with chips for
// what happened, a segmented control for the interview type, and full-width 44 px buttons.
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
        what: whatOf(editing), date: (editing.occurred_at ?? "").slice(0, 10), appliedDate: "", notes: editing.notes ?? "",
        interviewType: (editing.interview_type as EventDraft["interviewType"]) ?? null, round: editing.interview_round,
      }
    : {
        what: initialWhat ?? "applied", date: "", appliedDate: "", notes: "", interviewType: null,
        round: initialWhat === "interview" ? suggestedRound(events) : null,
      });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const today = new Date();
  const isInterview = draft.what === "interview";
  const askApplied = !editing && needsApplied(draft.what, status);
  const title = editing ? "Edit event" : isInterview && initialWhat === "interview" ? "Log interview" : "Add past event";
  const unreachable = availability("applied", status);

  async function save() {
    setError(null);
    const built = editing
      ? buildPatchBody(draft, editing.type, today)
      : buildEventBody(draft, status, today);
    if (!built.ok) { setError(built.error); return; }
    setPending(true);
    try {
      const r = editing ? await api.editEvent(jobId, editing.id, built.body) : await api.addEvent(jobId, built.body);
      if (r.ok) onSaved();
      else setError(r.message);
    } catch {
      setError("Couldn't save. Nothing was changed, try again.");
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
      <div ref={ref} className="sheet event-sheet" role="dialog" aria-modal="true" aria-label={title}
           onClick={(e) => e.stopPropagation()}>
        <div className="sheet__grab" aria-hidden="true" />
        <div className="event-sheet__head">
          <h2 className="sheet__title">{title}</h2>
          <button type="button" className="icon-button" aria-label="Close" onClick={onClose}><X size={20} aria-hidden /></button>
        </div>

        <div className="event-sheet__body">
          {!editing && (
            <fieldset className="event-sheet__group">
              <legend className="event-sheet__legend">What happened</legend>
              <div className="event-sheet__chips">
                {SHEET_CHOICES.map((w) => {
                  const a = availability(w.key, status);
                  const on = draft.what === w.key;
                  return (
                    <label key={w.key} className={`chip chip--lg ${on ? "active" : ""} ${a.enabled ? "" : "is-disabled"}`}>
                      <input type="radio" name="what" className="visually-hidden" checked={on} disabled={!a.enabled}
                             onChange={() => setDraft({ ...draft, what: w.key, round: w.key === "interview" ? draft.round ?? suggestedRound(events) : draft.round })} />
                      {on ? "✓ " : ""}{w.label}
                    </label>
                  );
                })}
              </div>
              {!unreachable.enabled && <p className="event-sheet__hint" role="status">{unreachable.reason}</p>}
            </fieldset>
          )}

          {isInterview && (
            <fieldset className="event-sheet__group">
              <legend className="event-sheet__legend">Interview type</legend>
              <div className="segmented" role="radiogroup" aria-label="Interview type">
                {INTERVIEW_TYPES.map((t) => (
                  <label key={t.value} className={`segmented__item ${draft.interviewType === t.value ? "active" : ""}`}>
                    <input type="radio" name="itype" className="visually-hidden" checked={draft.interviewType === t.value}
                           onChange={() => setDraft({ ...draft, interviewType: t.value })} />
                    {t.label}
                  </label>
                ))}
              </div>
            </fieldset>
          )}

          <div className={`event-sheet__grid ${isInterview ? "" : "event-sheet__grid--one"}`}>
            <label className="field">
              <span className="field__label">Date</span>
              <input type="date" className="input" value={draft.date} max={localDateISO(today)} aria-required="true"
                     onChange={(e) => setDraft({ ...draft, date: e.target.value })} />
              <span className="field__hint">Required</span>
            </label>
            {isInterview && (
              <label className="field">
                <span className="field__label">Round</span>
                <input type="number" min={1} inputMode="numeric" className="input" value={draft.round ?? ""}
                       onChange={(e) => setDraft({ ...draft, round: e.target.value === "" ? null : Number(e.target.value) })} />
              </label>
            )}
          </div>

          {askApplied && (
            <label className="field">
              <span className="field__label">When did you apply?</span>
              <input type="date" className="input" value={draft.appliedDate} max={draft.date || localDateISO(today)} aria-required="true"
                     onChange={(e) => setDraft({ ...draft, appliedDate: e.target.value })} />
              <span className="field__hint">This job isn't marked as applied yet. Required, on or before the date above.</span>
            </label>
          )}

          <label className="field">
            <span className="field__label">Notes</span>
            <textarea rows={2} className="input input--area" value={draft.notes}
                      onChange={(e) => setDraft({ ...draft, notes: e.target.value })} />
          </label>

          {error && <p className="action-bar__error" role="alert">{error}</p>}
        </div>

        <div className="event-sheet__footer">
          {confirmDelete ? (
            <>
              <button type="button" className="btn" onClick={() => setConfirmDelete(false)}>Keep it</button>
              <button type="button" className="btn btn--danger" disabled={pending} onClick={remove}>Delete this event</button>
            </>
          ) : (
            <>
              {editing && <button type="button" className="btn btn--danger-ghost" onClick={() => setConfirmDelete(true)}>Delete</button>}
              <button type="button" className="btn" onClick={onClose}>Cancel</button>
              <button type="button" className="btn btn--primary" disabled={pending || (!editing && !availability(draft.what, status).enabled)} onClick={save}>
                {editing ? "Save" : "Add"}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
