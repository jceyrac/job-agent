import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Check, SlidersHorizontal } from "lucide-react";
import { api, type TrackedApplication } from "../../lib/api";
import { StatusPill } from "../../components/StatusPill";
import { useSheet } from "../../components/useSheet";
import { TrackingFilterSheet } from "./TrackingFilterSheet";
import { UpdateForm } from "./UpdateForm";
import {
  EMPTY_TRACKING, activeCount, chips, clearChip, rangeError, trackingQuery, type TrackingFilter,
} from "./trackingFilterModel";
import { createTrackingLoader } from "./trackingLoader";
import { newsLine } from "./trackingRowModel";
import {
  buildBatchRequest, canUndo, doneSummary, skipText, undoSummary, type BatchResponse, type Outcome,
} from "./batchModel";

function useWide(): boolean {
  const q = typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(min-width: 1024px)") : null;
  const [wide, setWide] = useState(q?.matches ?? false);
  useEffect(() => {
    if (!q) return;
    const on = () => setWide(q.matches);
    q.addEventListener("change", on);
    return () => q.removeEventListener("change", on);
  }, [q]);
  return wide;
}

function UpdateSheetShell({ onClose, children }: { onClose: () => void; children: React.ReactNode }) {
  const ref = useSheet(onClose);
  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div ref={ref} className="sheet" role="dialog" aria-modal="true" aria-label="Update applications"
           onClick={(e) => e.stopPropagation()}>{children}</div>
    </div>
  );
}

// Applications › Sent: filters, select mode and the batch status update (spec 058).
export function SentTab({ onCount }: { onCount: (n: number) => void }) {
  const [filter, setFilter] = useState<TrackingFilter>(EMPTY_TRACKING);
  const [filterOpen, setFilterOpen] = useState(false);
  const [rows, setRows] = useState<TrackedApplication[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [updateOpen, setUpdateOpen] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [date, setDate] = useState("");
  const [notes, setNotes] = useState("");
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState<BatchResponse | null>(null);
  const [undoText, setUndoText] = useState<string | null>(null);
  const wide = useWide();
  const today = new Date();

  // Fetching lives in a loader keyed by the query string, never by callback identity: a parent
  // re-render must not refetch (the "Loading" loop the PO saw on staging).
  const onCountRef = useRef(onCount);
  onCountRef.current = onCount;
  const loader = useRef<ReturnType<typeof createTrackingLoader> | null>(null);
  if (!loader.current) {
    loader.current = createTrackingLoader((q) => api.trackedApplications(q), {
      start: () => { setLoading(true); setFailed(false); },
      ok: (r, q) => {
        setRows(r.items);
        setTotal(r.total);
        setLoading(false);
        if (q === trackingQuery(EMPTY_TRACKING, new Date())) onCountRef.current(r.total);
      },
      fail: () => { setRows([]); setFailed(true); setLoading(false); },
    });
  }
  const query = trackingQuery(filter, today);
  const badRange = rangeError(filter) != null;
  useEffect(() => { if (!badRange) loader.current?.request(query); }, [query, badRange]);
  const load = () => loader.current?.request(query, true);

  const picked = rows.filter((r) => selected.has(r.job_id));
  const results = useMemo(() => new Map((done?.results ?? []).map((r) => [r.job_id, r])), [done]);

  function toggle(id: string) {
    setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  }
  function leaveSelect() {
    const changed = done != null || undoText != null;
    setSelecting(false); setSelected(new Set()); setOverrides({}); setDone(null); setUndoText(null);
    setOutcome(null); setDate(""); setNotes(""); setFormError(null);
    if (changed) load();
  }

  async function submit() {
    if (!outcome) return;
    const built = buildBatchRequest({ outcome, date, notes, selected: picked.map((p) => p.job_id), overrides }, new Date());
    if (!built.ok) { setFormError(built.error); return; }
    setFormError(null);
    setPending(true);
    try {
      const r = (await api.batchStatus(built.body as never)) as unknown as BatchResponse;
      setDone(r);
      setUndoText(null);
      setUpdateOpen(false);
      setSelected(new Set());
    } catch {
      setFormError("Couldn't update. Nothing was changed, try again.");
    } finally {
      setPending(false);
    }
  }

  async function undo() {
    if (!done) return;
    setPending(true);
    try {
      const r = await api.undoBatch(done.batch_id);
      if (r.status === 200 && r.body) {
        setUndoText(undoSummary(r.body as never));
        setDone(null);
        load();
      } else {
        setUndoText("Undo is no longer possible. The update stays.");
        setDone({ ...done, undo_until: new Date(0).toISOString() });
      }
    } catch {
      setUndoText("Couldn't undo. Try again.");
    } finally {
      setPending(false);
    }
  }

  const formProps = {
    rows: picked.map((p) => ({ id: p.job_id, title: p.title ?? "Untitled", company: p.company ?? "" })),
    outcome, date, notes, overrides, error: formError, pending,
    onOutcome: setOutcome, onDate: setDate, onNotes: setNotes,
    onOverride: (id: string, d: string) => setOverrides((o) => ({ ...o, [id]: d })),
    onSubmit: submit, onCancel: () => setUpdateOpen(false),
  };

  const chipList = chips(filter, today);
  const count = activeCount(filter);

  return (
    <div className={`sent-tab ${wide && selecting ? "sent-tab--split" : ""}`}>
      <div className="sent-tab__main">
        <div className="sent-tab__toolbar">
          <button type="button" className="chip filter-button" onClick={() => setFilterOpen(true)}>
            <SlidersHorizontal size={16} aria-hidden /> Filter{count ? ` · ${count}` : ""}
          </button>
          <button type="button" className="chip chip--link" aria-pressed={selecting}
                  onClick={() => (selecting ? leaveSelect() : setSelecting(true))}>
            {selecting ? "Done" : "Select"}
          </button>
        </div>

        {chipList.length > 0 && (
          <div className="feed__chips" role="group" aria-label="Active filters">
            {chipList.map((c) => (
              <button key={c.key} type="button" className="chip active" aria-label={`Remove filter ${c.label}`}
                      onClick={() => setFilter(clearChip(filter, c.key))}>{c.label} ×</button>
            ))}
          </div>
        )}

        {selecting && !done && (
          <div className="sent-tab__selectbar">
            <label className="pick-row">
              <input type="checkbox" checked={rows.length > 0 && selected.size === rows.length}
                     onChange={(e) => setSelected(e.target.checked ? new Set(rows.map((r) => r.job_id)) : new Set())} />
              <span>Select all {rows.length}</span>
            </label>
          </div>
        )}

        {done && (
          <div className="update-done" role="status">
            <span>{doneSummary(done)}</span>
            {canUndo(done) && (
              <button type="button" disabled={pending} onClick={undo}>Undo this update ({done.updated})</button>
            )}
          </div>
        )}
        {undoText && <p className="sheet__hint" role="status">{undoText}</p>}

        {loading && <div className="loading-row">Loading…</div>}
        {!loading && failed && <div className="empty" role="alert">Couldn't load applications. Try again.</div>}
        {!loading && !failed && rows.length === 0 && (
          <div className="empty" role="status">{count ? "No application matches these filters." : "No sent applications yet."}</div>
        )}

        {!loading && rows.map((r) => {
          const res = results.get(r.job_id);
          return (
            <div key={r.job_id} className={`tracked-row ${selected.has(r.job_id) ? "is-selected" : ""}`}>
              {selecting && !done && (
                <input type="checkbox" className="tracked-row__box" checked={selected.has(r.job_id)}
                       aria-label={`Select ${r.title ?? "application"}`} onChange={() => toggle(r.job_id)} />
              )}
              {res?.result === "updated" && <Check size={18} aria-label="Updated" className="tracked-row__check" />}
              <Link to={`/jobs/${r.job_id}`} className="tracked-row__main">
                <span className="job-row__title">{r.title ?? "Untitled"}</span>
                <span className="job-row__meta">{[r.company, newsLine(r, today)].filter(Boolean).join(" · ")}</span>
                {res?.result === "skipped" && <span className="tracked-row__skip">Skipped: {skipText(res.reason)}</span>}
              </Link>
              {wide && selecting && !done && selected.has(r.job_id) && (
                <input type="date" className="reason-picker__note tracked-row__date" value={overrides[r.job_id] ?? ""}
                       aria-label={`Date for ${r.title ?? "application"}`} placeholder="Same as all"
                       onChange={(e) => setOverrides((o) => ({ ...o, [r.job_id]: e.target.value }))} />
              )}
              <StatusPill status={res?.new_status ?? r.status} />
            </div>
          );
        })}
        {selecting && !done && selected.size > 0 && !wide && (
          <div className="select-bar" role="region" aria-label="Selection">
            <span>{selected.size} selected</span>
            <button type="button" className="button-primary" onClick={() => setUpdateOpen(true)}>Update…</button>
          </div>
        )}
      </div>

      {wide && selecting && !done && (
        <aside className="sent-tab__panel" aria-label="Update selected applications">
          {selected.size === 0
            ? <p className="sheet__hint">Tick the applications to update, then pick one outcome and the date.</p>
            : <UpdateForm {...formProps} showRowDates={false} />}
        </aside>
      )}

      {updateOpen && !wide && (
        <UpdateSheetShell onClose={() => setUpdateOpen(false)}>
          <UpdateForm {...formProps} showRowDates />
        </UpdateSheetShell>
      )}

      {filterOpen && (
        <TrackingFilterSheet filter={filter} total={total} onChange={setFilter} onClose={() => setFilterOpen(false)} />
      )}
    </div>
  );
}
