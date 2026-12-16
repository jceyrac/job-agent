import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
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
      <div className="isheet" role="dialog" aria-modal="true" aria-label="Prepare a CV">
        <div className="isheet__handle" aria-hidden />
        <div className="isheet__head">
          <h2 className="isheet__title">Prepare a CV</h2>
          <button type="button" className="job-topbar__icon" aria-label="Close" onClick={onClose}>
            <X size={20} aria-hidden />
          </button>
        </div>
        <div className="isheet__body">
          <label className="prepare__label" htmlFor="prepare-directions">
            Directions for the agent (optional)
            <textarea
              id="prepare-directions"
              ref={fieldRef}
              className="prepare__field"
              rows={3}
              maxLength={MAX}
              value={directions}
              onChange={(e) => setDirections(e.target.value)}
            />
            <span className="fix__hint">For example: stress API onboarding, keep Web3 to one line.</span>
          </label>
          <p className="prepare__hint">
            The agent picks from your master CV and writes the title and profile. You review the PDF before
            anything is final. A cover letter can be added afterwards if the job needs one.
          </p>
          {error && <p className="prepare__error" role="alert">{error}</p>}
        </div>
        <div className="isheet__footer">
          <button type="button" className="ws__btn" onClick={onClose}>Cancel</button>
          <button type="button" className="ws__btn ws__btn--primary prepare__start" disabled={pending} onClick={start}>
            {pending ? "Starting…" : "Start"}
          </button>
        </div>
      </div>
    </div>
  );
}
