import { useEffect, useRef, useState } from "react";
import { api, type PreparationRun } from "../../lib/api";

const MAX = 2000;

// Board S054-Prepare: a bottom sheet (side panel on desktop) with the optional directions and Start.
export function PrepareSheet({ jobId, onStarted, onClose }: {
  jobId: string;
  onStarted: (run: PreparationRun) => void;
  onClose: () => void;
}) {
  const [directions, setDirections] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fieldRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    fieldRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function start() {
    setPending(true);
    setError(null);
    try {
      const r = await api.prepare(jobId, directions.trim());
      if (r.ok) onStarted(r.run);
      else setError(r.message);
    } catch {
      setError("Couldn't start the preparation. Try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="isheet-backdrop">
      <button type="button" className="isheet-scrim" aria-label="Close" tabIndex={-1} onClick={onClose} />
      <div className="isheet" role="dialog" aria-modal="true" aria-labelledby="prepare-title">
        <div className="isheet__body">
          <h2 id="prepare-title" className="prepare__title">Prepare your CV</h2>
          <p className="prepare__hint">
            The agent adapts your master CV to this job. It only stops if something is missing.
          </p>
          <label className="prepare__label" htmlFor="prepare-directions">
            Directions for the agent <span className="prepare__optional">(optional)</span>
          </label>
          <textarea
            id="prepare-directions"
            ref={fieldRef}
            className="prepare__field"
            rows={4}
            maxLength={MAX}
            value={directions}
            onChange={(e) => setDirections(e.target.value)}
            placeholder="For example: stress payments experience"
          />
          {error && <p className="prepare__error" role="alert">{error}</p>}
        </div>
        <div className="isheet__footer">
          <button type="button" className="prepare__cancel" onClick={onClose}>Cancel</button>
          <button type="button" className="master__save prepare__start" disabled={pending} onClick={start}>
            {pending ? "Starting…" : "Start"}
          </button>
        </div>
      </div>
    </div>
  );
}
