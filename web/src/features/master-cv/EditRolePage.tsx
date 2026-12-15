import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useMe } from "../../lib/me-context";
import { Field } from "./Field";
import type { MasterContent, MasterVersion } from "./masterCvView";
import {
  addBullet, canEdit, conflictView, editBullet, editRoleField, findRole, NEW_ROLE_ID, removeBullet,
  renameRole, roleErrors, withNewRole, setBulletUse, setRoleUse, type FieldError,
} from "./roleEditor";

// Role editor (spec 052, US2). One role at a time; the save is a whole-document PUT
// based on the version this page loaded, so a stale edit is refused (409), never lost.
export function EditRolePage() {
  const { roleId: param = "" } = useParams();
  const adding = param === "new";
  const roleId = adding ? NEW_ROLE_ID : param;
  const nav = useNavigate();
  const { webActionsEnabled } = useMe();
  const [loaded, setLoaded] = useState<MasterVersion | null>(null);
  const [draft, setDraft] = useState<MasterContent | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "missing" | "saving" | "error">("loading");
  const [errors, setErrors] = useState<FieldError[]>([]);
  const [conflict, setConflict] = useState<number | null>(null);

  function load() {
    setState("loading");
    api.masterCv().then((v) => {
      const content = adding && v ? withNewRole(v.content) : v?.content;
      if (!v || !content || !findRole(content, roleId)) { setState("missing"); return; }
      setLoaded(v); setDraft(content); setErrors([]); setConflict(null); setState("ready");
    }).catch(() => setState("error"));
  }
  useEffect(load, [roleId]);

  if (state === "loading") return <div className="loading-row">Loading…</div>;
  if (state === "missing") return <div className="empty">This role no longer exists. <Link to="/more/master-cv">Back</Link></div>;
  if (state === "error" || !loaded || !draft) return <div className="empty">Couldn't load the master CV. Try again.</div>;
  if (!canEdit(webActionsEnabled)) return <div className="empty">Editing is switched off. <Link to="/more/master-cv">Back</Link></div>;

  const found = findRole(draft, roleId)!;
  const role = found.role;
  const errs = roleErrors(draft, roleId, errors);
  const update = (next: MasterContent) => setDraft(next);

  async function save() {
    setState("saving");
    const out = await api.saveMasterCv(loaded!.version, draft!).catch(() => ({ kind: "error" as const }));
    if (out.kind === "saved") { nav("/more/master-cv"); return; }
    setState("ready");
    if (out.kind === "conflict") setConflict(out.currentVersion);
    else if (out.kind === "invalid") setErrors(out.errors);
    else setErrors([{ path: "", message: "Couldn't save. Your edit is still here; try again." }]);
  }

  function reloadLatest() {
    const v = conflictView(draft!, roleId, conflict ?? loaded!.version);
    if (!v.reloadNeedsConfirmation || window.confirm(v.reloadConfirmMessage)) load();
  }

  return (
    <div className="master">
      <Link className="master__back" to="/more/master-cv">← Master CV</Link>
      <header className="feed__header"><h1 className="feed__title">{adding ? "Add role" : "Edit role"}</h1></header>

      {conflict !== null && (() => {
        const v = conflictView(draft, roleId, conflict);
        return (
          <div className="master__conflict" role="alert">
            <p>{v.banner}</p>
            <label>
              Your text (copy it before reloading)
              <textarea readOnly rows={6} value={v.copyableText} onFocus={(e) => e.currentTarget.select()} />
            </label>
            <button type="button" onClick={reloadLatest}>Reload latest version</button>
          </div>
        );
      })()}

      {errors.some((e) => e.path === "") && <p className="master__error" role="alert">{errors.find((e) => e.path === "")!.message}</p>}

      <div className="mform">
        <Field label="Role title" value={role.title} error={errs.title}
               onChange={(v) => update(renameRole(draft, roleId, v))} />

        <div className="mfield">
          <label className="mfield__label" htmlFor="role-use">Used in</label>
          <select id="role-use" className="mfield__control" value={found.group}
                  onChange={(e) => update(setRoleUse(draft, roleId, e.target.value as "always" | "optional"))}>
            <option value="always">In every CV</option>
            <option value="optional">Only if relevant</option>
          </select>
        </div>

        <Field label="Dates" value={role.dates} placeholder="Jan 2024 – Present" error={errs.dates}
               onChange={(v) => update(editRoleField(draft, roleId, "dates", v))} />
        <Field label="Employer and place" value={role.sub} placeholder="Company, City" error={errs.sub}
               onChange={(v) => update(editRoleField(draft, roleId, "sub", v))} />
      </div>

      <h2>Bullets</h2>
      <div className="mform">
        {role.bullets.map((b, i) => (
          <div key={b.id ?? `new-${i}`} className="mbullet">
            <Field label={`Bullet ${i + 1}`} long value={b.text} error={errs.bullets[i]}
                   onChange={(v) => update(b.id
                     ? editBullet(draft, roleId, b.id, v)
                     : { ...draft, ...replaceNew(draft, roleId, i, v) })} />
            {b.id && (
              <div className="mbullet__row">
                <label className="mbullet__use">
                  <input type="checkbox" checked={b.use === "if_relevant"}
                         onChange={(e) => update(setBulletUse(draft, roleId, b.id!, e.target.checked ? "if_relevant" : "always"))} />
                  {" "}If relevant
                </label>
                <button type="button" className="isheet__remove" onClick={() => update(removeBullet(draft, roleId, b.id!))}>
                  Remove
                </button>
              </div>
            )}
          </div>
        ))}
        <button type="button" className="mcard__add" onClick={() => update(addBullet(draft, roleId, ""))}>+ Add bullet</button>
      </div>

      <div className="master__actions">
        <button type="button" className="master__save" disabled={state === "saving" || conflict !== null} onClick={save}>
          {state === "saving" ? "Saving…" : "Save"}
        </button>
        <Link to="/more/master-cv">Cancel</Link>
      </div>
    </div>
  );
}

// A bullet added in this session has no id yet: edit it by position.
function replaceNew(c: MasterContent, roleId: string, index: number, text: string): Partial<MasterContent> {
  const map = (rs: MasterContent["roles"]) =>
    rs.map((r) => (r.id === roleId ? { ...r, bullets: r.bullets.map((b, i) => (i === index ? { ...b, text } : b)) } : r));
  return { roles: map(c.roles), optional_roles: map(c.optional_roles) };
}
