import { useParams } from "react-router-dom";
import { useMe } from "../../lib/me-context";
import { canEdit } from "./roleEditor";
import {
  addEntry, canAdd, competenciesCapMessage, editEntry, entryErrors, moveEntry, removeEntry,
  setEducationUse, type ListKey,
} from "./sectionEditor";
import { ConflictBanner, Gate, GeneralError, SaveBar } from "./EditorParts";
import { useMasterDraft } from "./useMasterDraft";
import type { MasterContent } from "./masterCvView";

// List editor (board S052-Edit-List): edit, reorder with up/down buttons (works with
// a keyboard and on a phone), add, remove. Education adds Always / If relevant.
const LISTS: Record<string, { heading: string; keys: ListKey[] }> = {
  competencies: { heading: "Competencies", keys: ["competencies"] },
  education: { heading: "Education", keys: ["education", "optional_education"] },
  languages: { heading: "Languages", keys: ["languages"] },
  interests: { heading: "Interests", keys: ["interests"] },
};

const copyableOf = (d: MasterContent, keys: ListKey[]) =>
  keys.flatMap((k) => (d[k] ?? []).map((e) => `${e.label}: ${e.text}`)).join("\n");

export function EditListPage() {
  const { key = "" } = useParams();
  const cfg = LISTS[key];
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
            <ConflictBanner version={m.conflict} copyable={copyableOf(draft, cfg.keys)}
              onReload={m.reloadLatest} />
          )}
          <GeneralError message={m.errors.find((e) => e.path === "")?.message} />
          {cfg.keys.map((k) => {
            const errs = entryErrors(m.errors, k);
            const cap = k === "competencies" ? competenciesCapMessage(draft) : undefined;
            const items = draft[k] ?? [];
            return (
              <section key={k} className="master__section">
                {cfg.keys.length > 1 && <h2>{k === "education" ? "Always" : "If relevant"}</h2>}
                {(errs.section || cap) && <p className="master__error" role="alert">{errs.section ?? cap}</p>}
                <ul className="master__list">
                  {items.map((e, i) => (
                    <li key={e.id ?? `new-${i}`} className="master__bullet">
                      <input aria-label={`Label ${i + 1}`} value={e.label} placeholder="Label"
                             aria-invalid={!!errs.items[i]} className={errs.items[i] ? "field--error" : undefined}
                             onChange={(ev) => m.setDraft(editEntry(draft, k, i, { label: ev.target.value }))} />
                      <textarea aria-label={`Text ${i + 1}`} rows={2} value={e.text} placeholder="Text"
                                aria-invalid={!!errs.items[i]} className={errs.items[i] ? "field--error" : undefined}
                                onChange={(ev) => m.setDraft(editEntry(draft, k, i, { text: ev.target.value }))} />
                      {errs.items[i] && <span className="master__error">{errs.items[i]}</span>}
                      <div className="master__row">
                        <button type="button" aria-label={`Move ${i + 1} up`} disabled={i === 0}
                                onClick={() => m.setDraft(moveEntry(draft, k, i, -1))}>↑</button>
                        <button type="button" aria-label={`Move ${i + 1} down`} disabled={i === items.length - 1}
                                onClick={() => m.setDraft(moveEntry(draft, k, i, 1))}>↓</button>
                        {(k === "education" || k === "optional_education") && (
                          <button type="button"
                                  onClick={() => m.setDraft(setEducationUse(draft, k, i, k === "education" ? "optional" : "always"))}>
                            {k === "education" ? "Make if relevant" : "Make always"}
                          </button>
                        )}
                        <button type="button" onClick={() => m.setDraft(removeEntry(draft, k, i))}>Remove</button>
                      </div>
                    </li>
                  ))}
                </ul>
                <button type="button" disabled={!canAdd(draft, k)} onClick={() => m.setDraft(addEntry(draft, k))}>
                  + Add
                </button>
              </section>
            );
          })}
          <SaveBar phase={m.phase} blocked={m.conflict !== null} onSave={m.save} />
        </div>
      )}
    </Gate>
  );
}
