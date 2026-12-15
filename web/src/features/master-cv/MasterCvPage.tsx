import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useMe } from "../../lib/me-context";
import { overviewModel, type IndexRow, type MasterVersion } from "./masterCvView";
import { canEdit } from "./roleEditor";

type State =
  | { kind: "loading" }
  | { kind: "empty" }
  | { kind: "error" }
  | { kind: "ready"; version: MasterVersion };

function Chevron() {
  return <span className="mrow__chev" aria-hidden>›</span>;
}

// One summary row: label, one-line hint, optional chip, chevron when it opens something.
function Row({ row, to }: { row: IndexRow; to?: string }) {
  const body = (
    <>
      <span className="mrow__text">
        <span className="mrow__label">{row.label}</span>
        {row.hint && <span className="mrow__hint">{row.hint}</span>}
      </span>
      {row.chip && <span className={`mrow__chip mrow__chip--${row.chip.toLowerCase()}`}>{row.chip}</span>}
      {to && <Chevron />}
    </>
  );
  return to ? <Link className="mrow" to={to}>{body}</Link> : <div className="mrow">{body}</div>;
}

function Card({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="mcard">
      <header className="mcard__head">
        <h2>{title}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}

// Master CV overview (spec 052, board S052-MasterCV): a summary index. Bullets and
// full texts appear only in the editors. Rows open their editor only when editing is on.
export function MasterCvPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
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
        <header className="feed__header"><h1 className="feed__title">Master CV</h1></header>
        <p className="empty">No master CV yet. It is imported once by Jean Claude.</p>
      </div>
    );
  }

  const m = overviewModel(state.version);
  const editable = canEdit(webActionsEnabled);
  return (
    <div className="master">
      <Link className="master__back" to="/more">← More</Link>
      <header className="feed__header">
      <h1 className="feed__title">Master CV</h1>
      <p className="master__version">
        {m.versionLine}
        {" · "}
        <Link className="master__history" to="/more/master-cv/history">History</Link>
      </p>
      </header>
      <p className="master__intro">{m.intro}</p>

      <Card title="Title & profile">
        <Row row={m.titleProfile} to={editable ? "/more/master-cv/edit/title-profile" : undefined} />
      </Card>

      <Card
        title={m.competenciesHeader}
        action={editable && m.canAddCompetency
          ? <Link className="mcard__add" to="/more/master-cv/lists/competencies?item=new">+ Add</Link> : undefined}
      >
        {m.competencyRows.map((r) => (
          <Row key={r.id} row={r} to={editable ? `/more/master-cv/lists/competencies?item=${r.index}` : undefined} />
        ))}
      </Card>

      <Card
        title={m.experienceHeader}
        action={editable ? <Link className="mcard__add" to="/more/master-cv/roles/new">+ Add</Link> : undefined}
      >
        {m.roles.map((r) => (
          <Row key={r.id} row={r} to={editable && r.roleId ? `/more/master-cv/roles/${r.roleId}` : undefined} />
        ))}
      </Card>

      <Card title="More">
        {m.more.map((r) => <Row key={r.id} row={r} to={editable ? `/more/master-cv/lists/${r.id}` : undefined} />)}
      </Card>

      <Card title="Notes for the agent">
        <Row row={m.notes} to={editable ? "/more/master-cv/edit/notes" : undefined} />
      </Card>

      <p className="master__contact">{m.contactNote}</p>
    </div>
  );
}
