import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import type { MasterContent, MasterVersion } from "./masterCvView";
import { conflictView, type FieldError } from "./roleEditor";

export type Phase = "loading" | "ready" | "saving" | "missing" | "error";

// Shared load / draft / save / conflict logic of every Master CV editor (spec 052).
// The save is a whole-document PUT based on the loaded version, so a stale edit is
// refused (409) and the person's text stays on screen (S6). `exists` lets an editor
// declare its target missing (e.g. a role deleted elsewhere).
export function useMasterDraft(exists: (c: MasterContent) => boolean = () => true) {
  const nav = useNavigate();
  const [loaded, setLoaded] = useState<MasterVersion | null>(null);
  const [draft, setDraft] = useState<MasterContent | null>(null);
  const [phase, setPhase] = useState<Phase>("loading");
  const [errors, setErrors] = useState<FieldError[]>([]);
  const [conflict, setConflict] = useState<number | null>(null);

  const load = useCallback(() => {
    setPhase("loading");
    api.masterCv().then((v) => {
      if (!v || !exists(v.content)) { setPhase("missing"); return; }
      setLoaded(v); setDraft(v.content); setErrors([]); setConflict(null); setPhase("ready");
    }).catch(() => setPhase("error"));
  }, []);
  useEffect(load, [load]);

  async function save() {
    if (!loaded || !draft) return;
    setPhase("saving");
    const out = await api.saveMasterCv(loaded.version, draft).catch(() => ({ kind: "error" as const }));
    if (out.kind === "saved") { nav("/more/master-cv"); return; }
    setPhase("ready");
    if (out.kind === "conflict") setConflict(out.currentVersion);
    else if (out.kind === "invalid") setErrors(out.errors);
    else setErrors([{ path: "", message: "Couldn't save. Your edit is still here; try again." }]);
  }

  /** Asks before discarding the unsaved edit (S6). */
  function reloadLatest() {
    const v = conflictView(draft!, "", conflict ?? loaded!.version);
    if (window.confirm(v.reloadConfirmMessage)) load();
  }

  return { loaded, draft, setDraft, phase, errors, conflict, save, reloadLatest, load };
}
