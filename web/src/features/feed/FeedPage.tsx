import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { SlidersHorizontal } from "lucide-react";
import { api, FeedJob, toFeedJob, UndoPayload, FacetEnvelope } from "../../lib/api";
import { bandFor } from "../../lib/score";
import { formatCount } from "../../lib/format";
import { FilterState, encodeFilters, decodeFilters, activeCount } from "../../lib/filterUrl";
import { useMe } from "../../lib/me-context";
import { JobRow } from "../../components/JobRow";
import { UndoToast } from "../../components/UndoToast";
import { FilterSheet } from "./FilterSheet";

const REASONS = [
  "Not a PM role",
  "Location / remote",
  "Seniority",
  "Company",
  "Already seen",
  "Other",
];

type Chip = "all" | "hot" | "solid" | "maybe";

const CHIPS: { key: Chip; label: string }[] = [
  { key: "all", label: "All" },
  { key: "hot", label: "Hot 9–10" },
  { key: "solid", label: "Solid 7–8" },
  { key: "maybe", label: "Maybe 5–6" },
];

const PAGE = 20;

let feedScrollY = 0;

function chipPasses(score: number | null, chip: Chip): boolean {
  if (chip === "all") return true;
  return bandFor(score) === chip;
}

export function FeedPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { webActionsEnabled } = useMe();
  const [jobs, setJobs] = useState<FeedJob[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState(false);
  const [chip, setChip] = useState<Chip>("all");
  const [visible, setVisible] = useState(PAGE);
  const [filter, setFilter] = useState<FilterState>(() =>
    decodeFilters(new URLSearchParams(location.search)),
  );
  const [facets, setFacets] = useState<FacetEnvelope | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [undo, setUndo] = useState<{ jobId: string; message: string; undo: UndoPayload } | null>(null);
  const [undoError, setUndoError] = useState<string | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<FeedJob | null>(null);
  const [archiveReason, setArchiveReason] = useState<string | null>(null);
  const [archiveNote, setArchiveNote] = useState("");
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    window.scrollTo(0, feedScrollY);
    return () => {
      feedScrollY = window.scrollY;
    };
  }, []);

  // Server-side fetch, re-run when the facet filter changes.
  useEffect(() => {
    api
      .feed(500, 0, { ...filter })
      .then((r) => {
        setJobs(r.items.map(toFeedJob));
        setTotal(r.total);
      })
      .catch(() => setError(true));
    api
      .feedFacets({ status: ["new"], ...filter })
      .then((r) => setFacets(r))
      .catch(() => {});
  }, [filter]);

  // I5: consume the undo payload the job page passed back.
  useEffect(() => {
    const s = location.state as
      | { pendingUndo?: { jobId: string; message: string; undo: UndoPayload } }
      | null;
    if (s?.pendingUndo) {
      setUndo(s.pendingUndo);
      navigate(location.pathname, { replace: true, state: null });
    }
  }, [location.state, location.pathname, navigate]);

  const filtered = useMemo(() => {
    const base = undo ? jobs.filter((j) => j.id !== undo.jobId) : jobs;
    return base.filter((j) => chipPasses(j.score, chip));
  }, [jobs, chip, undo]);

  useEffect(() => {
    setVisible(PAGE);
  }, [chip]);

  useEffect(() => {
    const el = sentinelRef.current;
    if (!el) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) setVisible((v) => v + PAGE);
      },
      { rootMargin: "200px" },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [filtered.length]);

  function changeFilter(f: FilterState) {
    setFilter(f);
    navigate(`?${encodeFilters(f).toString()}`, { replace: true });
  }

  async function actOnJob(job: FeedJob, status: string, notes?: string, occurredAt?: string) {
    try {
      const r = await api.setStatus(job.id, status, occurredAt, notes);
      if (r.undo) {
        setUndo({
          jobId: job.id,
          message: status === "archived" ? "Archived" : "To prepare",
          undo: r.undo,
        });
      }
    } catch {
      // Swipe actions are best-effort; the Undo bar and list stay put on failure.
    }
  }

  function handleQueue(job: FeedJob) {
    actOnJob(job, "queued");
  }

  function handleArchiveOpen(job: FeedJob) {
    setArchiveTarget(job);
    setArchiveReason(null);
    setArchiveNote("");
  }

  async function handleArchiveConfirm() {
    if (!archiveTarget || !archiveReason) return;
    const notes = archiveReason + (archiveNote ? ` — ${archiveNote}` : "");
    await actOnJob(archiveTarget, "archived", notes);
    setArchiveTarget(null);
    setArchiveReason(null);
    setArchiveNote("");
  }

  async function handleUndo() {
    if (!undo) return;
    setUndoError(null);
    try {
      await api.undo(undo.jobId, undo.undo);
      setUndo(null);
      api
        .feed(500, 0, { ...filter })
        .then((r) => {
          setJobs(r.items.map(toFeedJob));
          setTotal(r.total);
        })
        .catch(() => {});
    } catch {
      setUndo(null);
      setUndoError("Couldn't undo — the job changed elsewhere.");
    }
  }

  useEffect(() => {
    if (!undoError) return;
    const t = setTimeout(() => setUndoError(null), 5000);
    return () => clearTimeout(t);
  }, [undoError]);

  const shown = filtered.slice(0, visible);
  const displayTotal = total - (undo ? 1 : 0);

  return (
    <div>
      <header className="feed__header">
        <div>
          <h1 className="feed__title">Feed</h1>
          <p className="feed__count">
            {formatCount(displayTotal)} jobs · score, then newest
          </p>
        </div>
        <button
          type="button"
          className={`chip filter-button ${activeCount(filter) > 0 ? "active" : ""}`}
          onClick={() => setSheetOpen(true)}
        >
          <SlidersHorizontal size={16} aria-hidden /> Filters
          {activeCount(filter) > 0 ? ` (${activeCount(filter)})` : ""}
        </button>
      </header>

      <div className="feed__chips" role="group" aria-label="Score filter">
        {CHIPS.map(({ key, label }) => (
          <button
            key={key}
            className={`chip ${chip === key ? "active" : ""}`}
            onClick={() => setChip(key)}
            aria-pressed={chip === key}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <div className="empty" role="status">Couldn't load the feed.</div>}

      {!error &&
        shown.map((job) => (
          <JobRow
            key={job.id}
            job={job}
            onArchive={webActionsEnabled ? () => handleArchiveOpen(job) : undefined}
            onQueue={webActionsEnabled ? () => handleQueue(job) : undefined}
          />
        ))}

      {!error && shown.length === 0 && (
        <div className="empty" role="status">
          No jobs match.{" "}
          <button type="button" className="chip" onClick={() => changeFilter(decodeFilters(new URLSearchParams()))}>
            Clear filters
          </button>
        </div>
      )}

      {!error && shown.length < filtered.length && (
        <div className="loading-row" ref={sentinelRef} role="status">
          Loading more jobs…
        </div>
      )}

      {undoError && (
        <div className="empty" role="status">
          {undoError}
        </div>
      )}

      {undo && (
        <UndoToast message={undo.message} onUndo={handleUndo} onClose={() => setUndo(null)} />
      )}

      {sheetOpen && (
        <FilterSheet
          filter={filter}
          facets={facets}
          feedTotal={displayTotal}
          onChange={changeFilter}
          onClose={() => setSheetOpen(false)}
        />
      )}

      {archiveTarget && (
        <div className="sheet-backdrop" onClick={() => setArchiveTarget(null)}>
          <div className="sheet" role="dialog" aria-label="Archive reason" onClick={(e) => e.stopPropagation()}>
            <p className="sheet__title">Why archive this job?</p>
            <div className="sheet__list">
              {REASONS.map((r) => (
                <button
                  key={r}
                  type="button"
                  className={`sheet__option ${archiveReason === r ? "active" : ""}`}
                  onClick={() => setArchiveReason(r)}
                  aria-pressed={archiveReason === r}
                >
                  {r}
                </button>
              ))}
            </div>
            <input
              className="reason-picker__note"
              value={archiveNote}
              onChange={(e) => setArchiveNote(e.target.value)}
              placeholder="Optional note"
            />
            <div className="sheet__actions">
              <button
                type="button"
                className="button-primary"
                disabled={!archiveReason}
                onClick={handleArchiveConfirm}
              >
                Archive
              </button>
              <button type="button" onClick={() => setArchiveTarget(null)}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
