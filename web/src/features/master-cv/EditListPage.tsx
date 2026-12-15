import { useEffect, useRef, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useMe } from "../../lib/me-context";
import { canEdit } from "./roleEditor";
import {
  addEntry, canAdd, competenciesCapMessage, entryErrors, listRows, moveEntry, moveFlags, removeEntry,
  setEducationUse, type ListKey,
} from "./sectionEditor";
import { ConflictBanner, Gate, GeneralError, SaveBar } from "./EditorParts";
import { ItemSheet } from "./ItemSheet";
import { useMasterDraft } from "./useMasterDraft";
import type { MasterContent } from "./masterCvView";

// List editor (boards S052F-List / -Item): one row per item, tap a row to edit that one
// item in a sheet, compact up/down at the row end. Education adds Always / If relevant.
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
  const [params] = useSearchParams();
  const cfg = LISTS[key];
  const { webActionsEnabled } = useMe();
  const m = useMasterDraft(() => !!cfg);
  const { draft } = m;
  const [open, setOpen] = useState<{ key: ListKey; index: number } | null>(null);
  const handled = useRef(false);

  // ?item=<n> opens that item; ?item=new adds an entry and opens it (overview rows and + Add).
  useEffect(() => {
    if (!draft || !cfg || handled.current) return;
    const want = params.get("item");
    if (want == null) return;
    handled.current = true;
    const k = cfg.keys[0];
    if (want === "new") {
      if (canAdd(draft, k)) {
        m.setDraft(addEntry(draft, k));
        setOpen({ key: k, index: (draft[k] ?? []).length });
      }
    } else if (Number.isInteger(Number(want)) && Number(want) < (draft[k] ?? []).length) {
      setOpen({ key: k, index: Number(want) });
    }
  }, [draft, cfg, params, m]);

  if (!cfg) return <div className="empty">Unknown section.</div>;
  return (
    <Gate phase={m.phase} editing={canEdit(webActionsEnabled)}>
      {draft && (
        <div className="master">
          <header className="feed__header"><h1 className="feed__title">{cfg.heading}</h1></header>
          {m.conflict !== null && (
            <ConflictBanner version={m.conflict} copyable={copyableOf(draft, cfg.keys)}
              onReload={m.reloadLatest} />
          )}
          <GeneralError message={m.errors.find((e) => e.path === "")?.message} />
          {cfg.keys.map((k) => {
            const errs = entryErrors(m.errors, k);
            const cap = k === "competencies" ? competenciesCapMessage(draft) : undefined;
            const rows = listRows(draft, [k]);
            return (
              <section key={k} className="mcard">
                <header className="mcard__head">
                  <h2>{cfg.keys.length > 1 ? (k === "education" ? "In every CV" : "If relevant") : cfg.heading}</h2>
                  <button type="button" className="mcard__add" disabled={!canAdd(draft, k)}
                          onClick={() => { m.setDraft(addEntry(draft, k)); setOpen({ key: k, index: rows.length }); }}>
                    + Add
                  </button>
                </header>
                {(errs.section || cap) && <p className="master__error mcard__note" role="alert">{errs.section ?? cap}</p>}
                {rows.length === 0 && <p className="mcard__empty">Nothing here yet.</p>}
                {rows.map((r) => {
                  const mv = moveFlags(rows.length, r.index);
                  return (
                    <div key={r.id ?? `new-${r.index}`} className={`mrow mrow--item${errs.items[r.index] ? " mrow--error" : ""}`}>
                      <button type="button" className="mrow__open" onClick={() => setOpen({ key: k, index: r.index })}>
                        <span className="mrow__text">
                          <span className="mrow__label">{r.label || "Untitled"}</span>
                          {r.hint && <span className="mrow__hint">{r.hint}</span>}
                          {errs.items[r.index] && <span className="master__error">{errs.items[r.index]}</span>}
                        </span>
                      </button>
                      <button type="button" className="mrow__move" aria-label={`Move ${r.label || "item"} up`} disabled={!mv.up}
                              onClick={() => m.setDraft(moveEntry(draft, k, r.index, -1))}>
                        <ArrowUp size={16} aria-hidden />
                      </button>
                      <button type="button" className="mrow__move" aria-label={`Move ${r.label || "item"} down`} disabled={!mv.down}
                              onClick={() => m.setDraft(moveEntry(draft, k, r.index, 1))}>
                        <ArrowDown size={16} aria-hidden />
                      </button>
                    </div>
                  );
                })}
              </section>
            );
          })}
          <SaveBar phase={m.phase} blocked={m.conflict !== null} onSave={m.save} />
          {open && (
            <ItemSheet draft={draft} listKey={open.key} index={open.index}
              error={entryErrors(m.errors, open.key).items[open.index]}
              onChange={m.setDraft}
              onClose={() => setOpen(null)}
              onRemove={() => { m.setDraft(removeEntry(draft, open.key, open.index)); setOpen(null); }}
              onUse={(to) => {
                const target: ListKey = to === "always" ? "education" : "optional_education";
                if (target === open.key) return;
                m.setDraft(setEducationUse(draft, open.key as "education" | "optional_education", open.index, to));
                setOpen({ key: target, index: (draft[target] ?? []).length });
              }} />
          )}
        </div>
      )}
    </Gate>
  );
}
