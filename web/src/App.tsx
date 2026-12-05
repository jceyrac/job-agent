import { useEffect, useState } from "react";
import { Routes, Route, NavLink } from "react-router-dom";
import { Newspaper, FileText, Network, Menu } from "lucide-react";
import { api, MeUser, UnauthorizedError } from "./lib/api";
import { FeedPage } from "./features/feed/FeedPage";
import { JobPage } from "./features/feed/JobPage";

export const STREAMLIT_BASE = "http://verva.taild1340b.ts.net:8501";

const NAV = [
  { to: "/", label: "Feed", icon: Newspaper, end: true },
  { to: "/applications", label: "Applications", icon: FileText, end: false },
  { to: "/network", label: "Network", icon: Network, end: false },
  { to: "/more", label: "More", icon: Menu, end: false },
];

function Placeholder({
  title,
  blurb,
  streamlit,
}: {
  title: string;
  blurb: string;
  streamlit: string;
}) {
  return (
    <div>
      <h1 className="feed__title">{title}</h1>
      <p style={{ color: "var(--text-2)" }}>{blurb}</p>
      <a className="streamlit-link" href={streamlit}>
        Open in Streamlit →
      </a>
    </div>
  );
}

export function App() {
  const [me, setMe] = useState<MeUser | null>(null);
  const [unauthorized, setUnauthorized] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .me()
      .then((r) => {
        setMe(r.user);
        setLoading(false);
      })
      .catch((e) => {
        setUnauthorized(e instanceof UnauthorizedError);
        setLoading(false);
      });
  }, []);

  if (loading) {
    return <div className="loading-row">Loading…</div>;
  }

  if (unauthorized || !me) {
    return (
      <div className="auth-state">
        <h1>This device isn't allowed</h1>
        <p>Ask Jean Claude to add this Tailscale login to the allowed list.</p>
      </div>
    );
  }

  return (
    <div className="shell">
      <nav className="rail" aria-label="Primary">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => (isActive ? "active" : "")}>
            <Icon size={20} strokeWidth={1.75} aria-hidden />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <main className="shell__main">
        <Routes>
          <Route path="/" element={<FeedPage name={me.display_name} />} />
          <Route path="/jobs/:id" element={<JobPage />} />
          <Route
            path="/applications"
            element={
              <Placeholder
                title="Applications"
                blurb="Track applications and interviews here. Today they live in Streamlit."
                streamlit={`${STREAMLIT_BASE}/jobs`}
              />
            }
          />
          <Route
            path="/network"
            element={
              <Placeholder
                title="Network"
                blurb="Companies and contacts. Today they live in Streamlit."
                streamlit={`${STREAMLIT_BASE}/companies`}
              />
            }
          />
          <Route
            path="/more"
            element={
              <Placeholder
                title="More"
                blurb="Settings and preferences. Today they live in Streamlit."
                streamlit={`${STREAMLIT_BASE}/settings`}
              />
            }
          />
        </Routes>
      </main>

      <nav className="bottom-nav" aria-label="Primary">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => (isActive ? "active" : "")}>
            <Icon size={20} strokeWidth={1.75} aria-hidden />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
