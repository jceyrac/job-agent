import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { historyModel, type HistoryItem } from "./historyView";

// Version history (board S052-History): date, source, one-line summary; restore is "later".
export function HistoryPage() {
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    api.masterCvVersions().then((r) => setItems(r.items as HistoryItem[])).catch(() => setFailed(true));
  }, []);
  if (failed) return <div className="empty">Couldn't load the history. Try again.</div>;
  if (!items) return <div className="loading-row">Loading…</div>;
  const rows = historyModel(items);
  return (
    <div className="master">
      <Link className="master__back" to="/more/master-cv">← Master CV</Link>
      <header className="feed__header"><h1 className="feed__title">History</h1></header>
      <section className="mcard">
        {rows.map((r) => (
          <div key={r.version} className="mrow mrow--history">
            <span className="mrow__text">
              <span className="mrow__label">Version {r.version} · {r.date} · {r.source}{r.current ? " (current)" : ""}</span>
              <span className="mrow__hint mrow__hint--wrap">{r.summary}</span>
            </span>
            <button type="button" disabled aria-disabled="true">{r.restore.label}</button>
          </div>
        ))}
      </section>
    </div>
  );
}
