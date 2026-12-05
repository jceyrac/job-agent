import { label } from "../../lib/labels";
import { EMPTY_FILTER, FilterState } from "../../lib/filterUrl";
import { FacetEnvelope } from "../../lib/api";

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
  { value: 7, label: "Last 7 days" },
  { value: 14, label: "Last 14 days" },
  { value: 30, label: "Last 30 days" },
];

function toggle(arr: string[], v: string): string[] {
  return arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v];
}

// The Feed filter sheet (US6, FR-017–FR-022). Values come from `/feed/facets`
// (including "Unknown"); OR within a facet, AND across.
export function FilterSheet({
  filter,
  facets,
  onChange,
  onClose,
}: {
  filter: FilterState;
  facets: FacetEnvelope | null;
  onChange: (f: FilterState) => void;
  onClose: () => void;
}) {
  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div className="sheet filter-sheet" onClick={(e) => e.stopPropagation()}>
        <div className="filter-sheet__head">
          <p className="sheet__title">Filters</p>
          <button type="button" onClick={onClose}>
            Done
          </button>
        </div>

        <section className="filter-sheet__group">
          <p className="filter-sheet__label">Posted within</p>
          <div className="filter-sheet__chips">
            {POSTED.map((o) => (
              <button
                key={o.value}
                type="button"
                className={`chip ${filter.postedWithin === o.value ? "active" : ""}`}
                aria-pressed={filter.postedWithin === o.value}
                onClick={() =>
                  onChange({ ...filter, postedWithin: filter.postedWithin === o.value ? null : o.value })
                }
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
          return (
            <section key={f.field} className="filter-sheet__group">
              <p className="filter-sheet__label">{f.title}</p>
              <div className="filter-sheet__chips">
                {values.map((v) => (
                  <button
                    key={v.value}
                    type="button"
                    className={`chip ${selected.includes(v.value) ? "active" : ""}`}
                    aria-pressed={selected.includes(v.value)}
                    onClick={() =>
                      onChange({ ...filter, [f.key]: toggle(selected, v.value) } as FilterState)
                    }
                  >
                    {v.value === "unknown" ? "Unknown" : (label(v.value) ?? v.value)} · {v.count}
                  </button>
                ))}
              </div>
            </section>
          );
        })}

        <section className="filter-sheet__group">
          <label className="filter-sheet__toggle">
            <input
              type="checkbox"
              checked={filter.monitoredOnly}
              onChange={(e) => onChange({ ...filter, monitoredOnly: e.target.checked })}
            />
            Monitored companies only
          </label>
        </section>

        <div className="sheet__actions">
          <button type="button" className="button-primary" onClick={onClose}>
            Show jobs
          </button>
          <button type="button" onClick={() => onChange(EMPTY_FILTER)}>
            Clear all
          </button>
        </div>
      </div>
    </div>
  );
}
