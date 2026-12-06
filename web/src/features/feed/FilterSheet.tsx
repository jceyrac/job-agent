import { useState } from "react";
import { Check, X } from "lucide-react";
import { label } from "../../lib/labels";
import { EMPTY_FILTER, FilterState } from "../../lib/filterUrl";
import { FacetEnvelope, FacetValue } from "../../lib/api";

const FACETS: { key: keyof FilterState; field: string; title: string }[] = [
  { key: "workMode", field: "work_mode", title: "Work mode" },
  { key: "geoZone", field: "geo_zone", title: "Zone" },
  { key: "country", field: "country", title: "Country" },
  { key: "companySize", field: "company_size", title: "Company size" },
  { key: "sector", field: "sector", title: "Sector" },
  { key: "language", field: "language", title: "Language" },
  { key: "contractType", field: "contract_type", title: "Contract" },
  { key: "source", field: "source", title: "Source" },
];

const POSTED = [
  { value: null, label: "Any" },
  { value: 7, label: "7 d" },
  { value: 14, label: "14 d" },
  { value: 30, label: "30 d" },
];

const LONG_THRESHOLD = 8;

function display(v: string): string {
  return v === "unknown" ? "Unknown" : (label(v) ?? v);
}

function toggle(arr: string[], v: string): string[] {
  return arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v];
}

function selectedAndTop(visible: FacetValue[], selected: string[], n: number): FacetValue[] {
  const top = [...visible].sort((a, b) => b.count - a.count).slice(0, n);
  const sel = selected
    .map((s) => visible.find((v) => v.value === s))
    .filter((v): v is FacetValue => Boolean(v));
  const seen = new Set<string>();
  return [...sel, ...top].filter((v) => {
    if (seen.has(v.value)) return false;
    seen.add(v.value);
    return true;
  });
}

// Filter sheet v3 — open sections (no accordion). Long facets show selected +
// top 4 then "All N ›" opening the picker. Desktop (≥768px) is a right panel.
export function FilterSheet({
  filter,
  facets,
  feedTotal,
  onChange,
  onClose,
}: {
  filter: FilterState;
  facets: FacetEnvelope | null;
  feedTotal: number;
  onChange: (f: FilterState) => void;
  onClose: () => void;
}) {
  const [picker, setPicker] = useState<{ key: keyof FilterState; field: string; title: string } | null>(null);

  function toggleFacet(key: keyof FilterState, v: string) {
    const cur = filter[key] as string[];
    onChange({ ...filter, [key]: toggle(cur, v) } as FilterState);
  }

  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div className="sheet filter-sheet filter-sheet--panel" onClick={(e) => e.stopPropagation()}>
        <div className="filter-sheet__head">
          <button type="button" className="filter-sheet__close" onClick={onClose} aria-label="Close">
            <X size={20} aria-hidden />
          </button>
          <p className="sheet__title">Filters</p>
        </div>

        <section className="filter-sheet__group">
          <p className="filter-sheet__label">Posted</p>
          <div className="segmented" role="group" aria-label="Posted within">
            {POSTED.map((o) => (
              <button
                key={String(o.value)}
                type="button"
                className={`segmented__option ${filter.postedWithin === o.value ? "active" : ""}`}
                aria-pressed={filter.postedWithin === o.value}
                onClick={() => onChange({ ...filter, postedWithin: o.value })}
              >
                {o.label}
              </button>
            ))}
          </div>
        </section>

        {FACETS.map((f) => {
          const values = facets?.facets[f.field] ?? [];
          if (values.length === 0) return null;
          const selected = filter[f.key] as string[];
          const visible = values.filter((v) => v.count > 0 || selected.includes(v.value));
          const isLong = values.length > LONG_THRESHOLD;
          const chips = isLong ? selectedAndTop(visible, selected, 4) : visible;
          return (
            <section key={f.field} className="filter-sheet__group">
              <p className="filter-sheet__label">
                {f.title}
                {selected.length > 0 && <span className="filter-sheet__badge">{selected.length}</span>}
              </p>
              <div className="filter-sheet__chips">
                {chips.map((v) => (
                  <button
                    key={v.value}
                    type="button"
                    className={`chip ${selected.includes(v.value) ? "active" : ""}`}
                    aria-pressed={selected.includes(v.value)}
                    onClick={() => toggleFacet(f.key, v.value)}
                  >
                    {selected.includes(v.value) && <Check size={16} aria-hidden />}
                    {display(v.value)} · {v.count}
                  </button>
                ))}
                {isLong && (
                  <button type="button" className="chip chip--link" onClick={() => setPicker(f)}>
                    All {visible.length} ›
                  </button>
                )}
              </div>
            </section>
          );
        })}

        <label className="filter-sheet__toggle">
          <input
            type="checkbox"
            checked={filter.monitoredOnly}
            onChange={(e) => onChange({ ...filter, monitoredOnly: e.target.checked })}
          />
          Monitored
        </label>

        <div className="filter-sheet__footer">
          <button type="button" className="filter-sheet__clear" onClick={() => onChange(EMPTY_FILTER)}>
            Clear all
          </button>
          <button type="button" className="button-primary filter-sheet__show" onClick={onClose}>
            Show {feedTotal} jobs
          </button>
        </div>
      </div>

      {picker && (
        <FacetPicker
          facet={picker}
          values={facets?.facets[picker.field] ?? []}
          selected={filter[picker.key] as string[]}
          onToggle={(v) => toggleFacet(picker.key, v)}
          onClose={() => setPicker(null)}
        />
      )}
    </div>
  );
}

function FacetPicker({
  facet,
  values,
  selected,
  onToggle,
  onClose,
}: {
  facet: { title: string };
  values: FacetValue[];
  selected: string[];
  onToggle: (v: string) => void;
  onClose: () => void;
}) {
  const [query, setQuery] = useState("");
  const [showAll, setShowAll] = useState(false);

  const visible = values.filter((v) => v.count > 0 || selected.includes(v.value));
  const selectedValues = values.filter((v) => selected.includes(v.value));
  const top = [...visible].sort((a, b) => b.count - a.count).slice(0, 5);
  const q = query.trim().toLowerCase();
  const searched = q ? visible.filter((v) => display(v.value).toLowerCase().includes(q)) : visible;
  const list = showAll ? searched : top;

  return (
    <div className="picker-backdrop" onClick={onClose}>
      <div className="sheet picker" onClick={(e) => e.stopPropagation()}>
        <div className="picker__head">
          <button type="button" onClick={onClose}>
            Back
          </button>
          <p className="sheet__title">{facet.title}</p>
        </div>
        <input
          className="picker__search"
          placeholder="Search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {selectedValues.length > 0 && (
          <div className="picker__group">
            <p className="filter-sheet__label">Selected</p>
            {selectedValues.map((v) => (
              <label key={v.value} className="check-row">
                <input type="checkbox" checked onChange={() => onToggle(v.value)} />
                {display(v.value)}
              </label>
            ))}
          </div>
        )}
        <div className="picker__group">
          <p className="filter-sheet__label">{query ? "Results" : "Most jobs"}</p>
          {list.map((v) => (
            <label key={v.value} className="check-row">
              <input
                type="checkbox"
                checked={selected.includes(v.value)}
                onChange={() => onToggle(v.value)}
              />
              {display(v.value)}
              <span className="check-row__count">{v.count}</span>
            </label>
          ))}
        </div>
        {!showAll && searched.length > top.length && (
          <button type="button" className="chip" onClick={() => setShowAll(true)}>
            Show all {searched.length}
          </button>
        )}
        <div className="sheet__actions">
          <button type="button" className="button-primary" onClick={onClose}>
            Apply · {selected.length} selected
          </button>
        </div>
      </div>
    </div>
  );
}
