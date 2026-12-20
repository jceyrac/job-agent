import { X } from "lucide-react";
import { useSheet } from "../../components/useSheet";
import {
  APPLIED_PRESETS, EMPTY_TRACKING, NEWS_AGES, TRACKING_STATUSES, type TrackingFilter,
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
  const toggleStatus = (v: string) =>
    onChange({ ...filter, statuses: filter.statuses.includes(v) ? filter.statuses.filter((s) => s !== v) : [...filter.statuses, v] });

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
              const on = filter.statuses.includes(s.value);
              return (
                <label key={s.value} className={`chip ${on ? "active" : ""}`}>
                  <input type="checkbox" className="visually-hidden" checked={on} onChange={() => toggleStatus(s.value)} />
                  {on ? "✓ " : ""}{s.label}
                </label>
              );
            })}
          </div>
        </fieldset>

        <fieldset className="filter-sheet__group">
          <legend className="filter-sheet__label">Applied date</legend>
          <div className="filter-sheet__chips">
            {APPLIED_PRESETS.map((p) => {
              const on = filter.appliedPreset === p.value;
              return (
                <label key={p.value} className={`chip ${on ? "active" : ""}`}>
                  <input type="radio" name="applied" className="visually-hidden" checked={on}
                         onChange={() => onChange({ ...filter, appliedPreset: p.value })} />
                  {on ? "✓ " : ""}{p.label}
                </label>
              );
            })}
          </div>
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
