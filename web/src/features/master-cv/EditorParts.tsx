import { Link } from "react-router-dom";
import type { Phase } from "./useMasterDraft";

export function Gate({ phase, back = "/more/master-cv", editing, children }: {
  phase: Phase; back?: string; editing: boolean; children: React.ReactNode;
}) {
  if (phase === "loading") return <div className="loading-row">Loading…</div>;
  if (phase === "missing") return <div className="empty">This item no longer exists. <Link to={back}>Back</Link></div>;
  if (phase === "error") return <div className="empty">Couldn't load the master CV. Try again.</div>;
  if (!editing) return <div className="empty">Editing is switched off. <Link to={back}>Back</Link></div>;
  return <>{children}</>;
}

// S6: after a 409 the edit stays visible and copyable; reloading asks first.
export function ConflictBanner({ version, copyable, onReload }: {
  version: number; copyable: string; onReload: () => void;
}) {
  return (
    <div className="master__conflict" role="alert">
      <p>The master CV changed elsewhere (now version {version}). Your edit was not saved.</p>
      <label>
        Your text (copy it before reloading)
        <textarea readOnly rows={6} value={copyable} onFocus={(e) => e.currentTarget.select()} />
      </label>
      <button type="button" onClick={onReload}>Reload latest version</button>
    </div>
  );
}

export function SaveBar({ phase, blocked, onSave }: { phase: Phase; blocked: boolean; onSave: () => void }) {
  return (
    <div className="master__actions">
      <button type="button" className="master__save" disabled={phase === "saving" || blocked} onClick={onSave}>
        {phase === "saving" ? "Saving…" : "Save"}
      </button>
      <Link to="/more/master-cv">Cancel</Link>
    </div>
  );
}

export function GeneralError({ message }: { message?: string }) {
  return message ? <p className="master__error" role="alert">{message}</p> : null;
}
