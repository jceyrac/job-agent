import { useState } from "react";
import { OUTCOMES, type Outcome } from "./batchModel";
import { localDateISO } from "../job/ActionBar";

export interface UpdateRowInfo { id: string; title: string; company: string }

// One outcome for the whole selection (boards S058-Update-Sheet and S058-Desktop-Update).
// The date is required and starts empty. On narrow screens the per-row dates live here;
// on desktop they sit in the table, so `showRowDates` is false there.
export function UpdateForm({
  rows, outcome, date, notes, overrides, showRowDates, error, pending,
  onOutcome, onDate, onNotes, onOverride, onSubmit, onCancel,
}: {
  rows: UpdateRowInfo[];
  outcome: Outcome | null;
  date: string;
  notes: string;
  overrides: Record<string, string>;
  showRowDates: boolean;
  error: string | null;
  pending: boolean;
  onOutcome: (o: Outcome) => void;
  onDate: (d: string) => void;
  onNotes: (n: string) => void;
  onOverride: (id: string, d: string) => void;
  onSubmit: () => void;
  onCancel: () => void;
}) {
  const [showDates, setShowDates] = useState(false);
  const max = localDateISO(new Date());
  return (
    <div className="update-form">
      <p className="sheet__title">Update {rows.length} application{rows.length === 1 ? "" : "s"}</p>

      <fieldset className="event-sheet__what">
        <legend className="filter-sheet__label">Outcome for all</legend>
        {OUTCOMES.map((o) => (
          <label key={o.value} className="pick-row">
            <input type="radio" name="outcome" checked={outcome === o.value} onChange={() => onOutcome(o.value)} />
            <span><span className="pick-row__label">{o.label}</span><span className="pick-row__hint">{o.hint}</span></span>
          </label>
        ))}
      </fieldset>

      <label className="field">
        <span className="filter-sheet__label">Date for all</span>
        <input type="date" className="reason-picker__note" value={date} max={max} aria-required="true"
               onChange={(e) => onDate(e.target.value)} />
      </label>

      {showRowDates && (
        <div>
          <button type="button" className="chip chip--link" aria-expanded={showDates} onClick={() => setShowDates(!showDates)}>
            {showDates ? "Hide row dates" : "Different date for a row"}
          </button>
          {showDates && (
            <ul className="update-form__rows">
              {rows.map((r) => (
                <li key={r.id}>
                  <label className="field">
                    <span>{r.title}<span className="update-form__co"> · {r.company}</span></span>
                    <input type="date" className="reason-picker__note" value={overrides[r.id] ?? ""} max={max}
                           aria-label={`Date for ${r.title}`} onChange={(e) => onOverride(r.id, e.target.value)} />
                  </label>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <label className="field">
        <span className="filter-sheet__label">Notes (optional)</span>
        <input className="reason-picker__note" value={notes} onChange={(e) => onNotes(e.target.value)} />
      </label>

      {error && <p className="action-bar__error" role="alert">{error}</p>}
      <div className="sheet__actions">
        <button type="button" className="button-primary" disabled={pending || !outcome || !date} onClick={onSubmit}>
          Update {rows.length}
        </button>
        <button type="button" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}
