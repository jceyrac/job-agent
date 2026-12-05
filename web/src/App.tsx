import { useEffect, useState } from "react";
import { Routes, Route } from "react-router-dom";
import { api, UnauthorizedError } from "./lib/api";
import { MeContext } from "./lib/me-context";
import { STREAMLIT_BASE } from "./lib/config";
import { BottomNav } from "./components/BottomNav";
import { FeedPage } from "./features/feed/FeedPage";
import { JobPage } from "./features/feed/JobPage";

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
  const [webActionsEnabled, setWebActionsEnabled] = useState(false);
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
        setWebActionsEnabled(r.web_actions_enabled === true);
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
    <MeContext.Provider value={{ displayName, activeProfileId, webActionsEnabled }}>
      <div className="shell">
        <BottomNav className="rail" />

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

        <BottomNav className="bottom-nav" />
      </div>
    </MeContext.Provider>
  );
}
