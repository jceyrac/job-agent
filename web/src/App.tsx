import { useEffect, useState } from "react";
import { Routes, Route, NavLink } from "react-router-dom";
import { Newspaper, FileText, Network, Menu } from "lucide-react";
import { api, UnauthorizedError } from "./lib/api";
import { MeContext } from "./lib/me-context";
import { STREAMLIT_BASE } from "./lib/config";
import { FeedPage } from "./features/feed/FeedPage";
import { JobPage } from "./features/feed/JobPage";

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
      <p className="placeholder-blurb">{blurb}</p>
      <a className="streamlit-link" href={streamlit}>
        Open in Streamlit →
      </a>
    </div>
  );
}

export function App() {
  const [displayName, setDisplayName] = useState<string | null>(null);
  const [activeProfileId, setActiveProfileId] = useState<string | null>(null);
  const [unauthorized, setUnauthorized] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .me()
      .then((r) => {
        setDisplayName(
          typeof r.user?.display_name === "string" ? r.user.display_name : null,
        );
        setActiveProfileId(
          typeof r.active_profile_id === "string" ? r.active_profile_id : null,
        );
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

  if (unauthorized || !displayName) {
    return (
      <div className="auth-state">
        <h1>This device isn't allowed</h1>
        <p>Ask Jean Claude to add this Tailscale login to the allowed list.</p>
      </div>
    );
  }

  return (
    <MeContext.Provider value={{ displayName, activeProfileId }}>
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
            <Route path="/" element={<FeedPage />} />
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
                  blurb={`Signed in as ${displayName}. Settings and preferences live in Streamlit today.`}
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
    </MeContext.Provider>
  );
}
