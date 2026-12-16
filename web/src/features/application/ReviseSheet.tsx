import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { api } from "../../lib/api";
import { decisionOutcome } from "./fix";
import { canSendRevision, reviseBody } from "./review";

// Board S054-Revise: one change per line; the agent writes a new version and this one stays viewable.
export function ReviseSheet({ jobId, gateSeq, initialText = "", onSent, onClose }: {
  jobId: string; gateSeq: number; initialText?: string; onSent: () => void; onClose: () => void;
}) {
  const [text, setText] = useState(initialText);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function send() {
    setPending(true);
    setError(null);
    try {
      const r = await api.decide(jobId, reviseBody(gateSeq, text));
      const out = decisionOutcome(r.status, r.body);
      if (out.kind === "ok" || out.kind === "already") onSent();
      else setError("Couldn't send — try again.");
    } catch {
      setError("Couldn't send — try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="isheet-backdrop">
      <button type="button" className="isheet-scrim" aria-label="Close" tabIndex={-1} onClick={onClose} />
      <div className="isheet" role="dialog" aria-modal="true" aria-label="Revise the CV">
        <div className="isheet__handle" aria-hidden />
        <div className="isheet__head">
          <h2 className="isheet__title">Revise the CV</h2>
          <button type="button" className="job-topbar__icon" aria-label="Close" onClick={onClose}>
            <X size={20} aria-hidden />
          </button>
        </div>
        <div className="isheet__body">
          <label className="prepare__label" htmlFor="revise-notes">
            What should change?
            <textarea id="revise-notes" ref={ref} className="prepare__field" rows={4} maxLength={4000}
                      value={text} onChange={(e) => setText(e.target.value)} />
            <span className="fix__hint">One change per line. The agent writes a new version; this one stays viewable.</span>
          </label>
          {error && <p className="prepare__error" role="alert">{error}</p>}
        </div>
        <div className="isheet__footer">
          <button type="button" className="ws__btn" onClick={onClose}>Cancel</button>
          <button type="button" className="ws__btn ws__btn--primary" disabled={pending || !canSendRevision(text)} onClick={send}>
            Send to the agent
          </button>
        </div>
      </div>
    </div>
  );
}
