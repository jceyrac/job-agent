import { useParams } from "react-router-dom";
import { useMe } from "../../lib/me-context";
import { canEdit } from "./roleEditor";
import { editText, textError, type TextField } from "./sectionEditor";
import { ConflictBanner, Gate, GeneralError, SaveBar } from "./EditorParts";
import { useMasterDraft } from "./useMasterDraft";

// Text editor (board S052-Edit-Text): title and profile, or the notes for the agent.
const SECTIONS: Record<string, { heading: string; fields: { key: TextField; label: string; rows: number }[] }> = {
  "title-profile": { heading: "Title & profile", fields: [
    { key: "title", label: "Title", rows: 1 }, { key: "profile", label: "Profile", rows: 8 }] },
  notes: { heading: "Notes for the agent", fields: [{ key: "notes", label: "Notes", rows: 8 }] },
};

export function EditTextPage() {
  const { section = "" } = useParams();
  const cfg = SECTIONS[section];
  const { webActionsEnabled } = useMe();
  const m = useMasterDraft(() => !!cfg);
  const { draft } = m;
  if (!cfg) return <div className="empty">Unknown section.</div>;
  return (
    <Gate phase={m.phase} editing={canEdit(webActionsEnabled)}>
      {draft && (
        <div className="master">
          <h1 className="feed__title">{cfg.heading}</h1>
          {m.conflict !== null && (
            <ConflictBanner version={m.conflict}
              copyable={cfg.fields.map((f) => draft[f.key]).join("\n\n")}
              onReload={m.reloadLatest} />
          )}
          <GeneralError message={m.errors.find((e) => e.path === "")?.message} />
          {cfg.fields.map((f) => {
            const err = textError(m.errors, f.key);
            return (
              <label key={f.key} className="master__field">
                {f.label}
                {f.rows === 1
                  ? <input aria-label={f.label} value={draft[f.key]} aria-invalid={!!err} className={err ? "field--error" : undefined}
                           onChange={(e) => m.setDraft(editText(draft, f.key, e.target.value))} />
                  : <textarea aria-label={f.label} rows={f.rows} value={draft[f.key]} aria-invalid={!!err}
                              className={err ? "field--error" : undefined}
                              onChange={(e) => m.setDraft(editText(draft, f.key, e.target.value))} />}
                {err && <span className="master__error">{err}</span>}
              </label>
            );
          })}
          <SaveBar phase={m.phase} blocked={m.conflict !== null} onSave={m.save} />
        </div>
      )}
    </Gate>
  );
}
