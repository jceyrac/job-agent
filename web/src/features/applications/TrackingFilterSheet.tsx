import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useSheet } from "../../components/useSheet";
import {
  EMPTY_TRACKING, NEWS_AGES, SHEET_PRESETS, TRACKING_STATUSES, currentMonth, effectiveStatuses, monthLabel,
  rangeError, shiftMonth, toggleStatus, type AppliedPreset, type TrackingFilter,
} from "./trackingFilterModel";

// Applications › Sent filter sheet (board S058-Filters). Same open-sections pattern as the Feed's.
export function TrackingFilterSheet({
  filter, total, onChange, onClose,
}: {
  filter: TrackingFilter;
  total: number | null;
  onChange: (f: TrackingFilter) => void;
  onClose: () => void;
}) {
  const ref = useSheet(onClose);
  const nowMonth = currentMonth(new Date());
  const shown = effectiveStatuses(filter);
  const err = rangeError(filter);
  const pick = (p: AppliedPreset) =>
    onChange({ ...filter, appliedPreset: p, month: p === "month" ? filter.month || nowMonth : filter.month });
  const step = (d: number) => onChange({ ...filter, month: shiftMonth(filter.month || nowMonth, d) });

  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div ref={ref} className="sheet filter-sheet filter-sheet--panel" role="dialog" aria-modal="true" aria-label="Filters"
           onClick={(e) => e.stopPropagation()}>
        <div className="filter-sheet__head">
          <button type="button" className="filter-sheet__close" onClick={onClose} aria-label="Close">
            <X size={20} aria-hidden />
          </button>
          <p className="sheet__title">Filters</p>
        </div>

        <fieldset className="filter-sheet__group">
          <legend className="filter-sheet__label">Status</legend>
          <div className="filter-sheet__chips">
            {TRACKING_STATUSES.map((s) => {
              const on = shown.includes(s.value);
              return (
                <label key={s.value} className={`chip ${on ? "active" : ""}`}>
                  <input type="checkbox" className="visually-hidden" checked={on} onChange={() => onChange(toggleStatus(filter, s.value))} />
                  {on ? "✓ " : ""}{s.label}
                </label>
              );
            })}
          </div>
        </fieldset>

        <fieldset className="filter-sheet__group">
          <legend className="filter-sheet__label">Applied date</legend>
          <div className="filter-sheet__chips">
            {SHEET_PRESETS.map((p) => {
              const on = filter.appliedPreset === p.value;
              return (
                <label key={p.value} className={`chip ${on ? "active" : ""}`}>
                  <input type="radio" name="applied" className="visually-hidden" checked={on}
                         onChange={() => pick(p.value)} />
                  {on ? "✓ " : ""}{p.label}
                </label>
              );
            })}
          </div>
          {filter.appliedPreset === "month" && (
            <div className="month-picker" role="group" aria-label="Month applied">
              <button type="button" className="month-picker__arrow" aria-label="Previous month" onClick={() => step(-1)}>
                <ChevronLeft size={20} aria-hidden />
              </button>
              <span className="month-picker__label" aria-live="polite">{monthLabel(filter.month || nowMonth)}</span>
              <button type="button" className="month-picker__arrow" aria-label="Next month"
                      disabled={(filter.month || nowMonth) >= nowMonth} onClick={() => step(1)}>
                <ChevronRight size={20} aria-hidden />
              </button>
            </div>
          )}
          {filter.appliedPreset === "custom" && (
            <div className="filter-sheet__inline range-row">
              <label className="field"><span className="filter-sheet__label">From</span>
                <input type="date" className="reason-picker__note" value={filter.from}
                       onChange={(e) => onChange({ ...filter, from: e.target.value })} /></label>
              <label className="field"><span className="filter-sheet__label">To</span>
                <input type="date" className="reason-picker__note" value={filter.to}
                       onChange={(e) => onChange({ ...filter, to: e.target.value })} /></label>
            </div>
          )}
          {err && <p className="sheet__error" role="alert">{err}</p>}
        </fieldset>

        <fieldset className="filter-sheet__group">
          <legend className="filter-sheet__label">Last news</legend>
          <div className="filter-sheet__chips">
            {NEWS_AGES.map((a) => {
              const on = filter.lastNewsOlderThan === a.value;
              return (
                <label key={String(a.value)} className={`chip ${on ? "active" : ""}`}>
                  <input type="radio" name="news" className="visually-hidden" checked={on}
                         onChange={() => onChange({ ...filter, lastNewsOlderThan: a.value })} />
                  {on ? "✓ " : ""}{a.label}
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="filter-sheet__footer">
          <button type="button" className="filter-sheet__clear" onClick={() => onChange(EMPTY_TRACKING)}>Clear</button>
          <button type="button" className="button-primary filter-sheet__show" onClick={onClose}>
            {total == null ? "Show" : `Show ${total}`}
          </button>
        </div>
      </div>
    </div>
  );
}
