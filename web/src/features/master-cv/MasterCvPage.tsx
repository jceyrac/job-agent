import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useMe } from "../../lib/me-context";
import { overviewModel, type MasterVersion } from "./masterCvView";
import { canEdit } from "./roleEditor";

type State =
  | { kind: "loading" }
  | { kind: "empty" }
  | { kind: "error" }
  | { kind: "ready"; version: MasterVersion };

// Master CV overview, read-only (spec 052, US1). Editing arrives with US2.
export function MasterCvPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [notesOpen, setNotesOpen] = useState(false);
  const { webActionsEnabled } = useMe();

  useEffect(() => {
    api
      .masterCv()
      .then((v) => setState(v ? { kind: "ready", version: v } : { kind: "empty" }))
      .catch(() => setState({ kind: "error" }));
  }, []);

  if (state.kind === "loading") return <div className="loading-row">Loading…</div>;
  if (state.kind === "error") return <div className="empty">Couldn't load the master CV. Try again.</div>;
  if (state.kind === "empty") {
    return (
      <div className="master">
        <h1 className="feed__title">Master CV</h1>
        <p className="empty">No master CV yet. It is imported once by Jean Claude.</p>
      </div>
    );
  }

  const m = overviewModel(state.version);
  return (
    <div className="master">
      <Link className="master__back" to="/more">← More</Link>
      <h1 className="feed__title">Master CV</h1>
      <p className="master__version">{m.versionLine}</p>

      <section className="master__section">
        <h2>Title and profile</h2>
        <p className="master__title">{m.title}</p>
        <p>{m.profile}</p>
      </section>

      <section className="master__section">
        <h2>Competencies <span className="master__count">{m.competenciesCount}</span></h2>
        <ul className="master__list">
          {m.competencies.map((c) => (
            <li key={c.id}><strong>{c.label}</strong> {c.text}</li>
          ))}
        </ul>
      </section>

      <section className="master__section">
        <h2>Experience</h2>
        {m.roles.map((r) => (
          <article key={r.id} className="master__role">
            <header>
              <span className="master__role-title">{r.title}</span>
              <span className={`master__tag master__tag--${r.group}`}>
                {r.group === "always" ? "Always" : "Optional"}
              </span>
              {canEdit(webActionsEnabled) && (
                <Link className="master__edit" to={`/more/master-cv/roles/${r.id}`}>Edit</Link>
              )}
            </header>
            <p className="master__meta">{r.dates} · {r.sub}</p>
            <ul className="master__list">
              {r.bullets.map((b) => (
                <li key={b.id}>
                  {b.text} <span className="master__tag">{b.useLabel}</span>
                </li>
              ))}
            </ul>
          </article>
        ))}
      </section>

      <section className="master__section">
        <h2>Education</h2>
        <ul className="master__list">
          {m.education.map((e) => (
            <li key={e.id}><strong>{e.label}</strong> {e.text} <span className="master__tag">{e.useLabel}</span></li>
          ))}
        </ul>
      </section>

      <section className="master__section">
        <h2>Languages</h2>
        <ul className="master__list">
          {m.languages.map((l) => (<li key={l.id}><strong>{l.label}</strong> {l.text}</li>))}
        </ul>
      </section>

      <section className="master__section">
        <h2>Interests</h2>
        <ul className="master__list">
          {m.interests.map((i) => (<li key={i.id}><strong>{i.label}</strong> {i.text}</li>))}
        </ul>
      </section>

      <section className="master__section">
        <button
          type="button"
          className="job-section__toggle"
          aria-expanded={notesOpen}
          onClick={() => setNotesOpen((o) => !o)}
        >
          Notes for the agent
        </button>
        {notesOpen && <p className="master__notes">{m.notes}</p>}
      </section>

      <section className="master__section">
        <h2>Contact details</h2>
        <p className="master__meta">{m.contactProfile.label} (read-only)</p>
      </section>
    </div>
  );
}
