import { useEffect, useState } from "react";
import { Routes, Route, Link } from "react-router-dom";
import { api, UnauthorizedError } from "./lib/api";
import { MeContext } from "./lib/me-context";
import { STREAMLIT_BASE } from "./lib/config";
import { BottomNav } from "./components/BottomNav";
import { FeedPage } from "./features/feed/FeedPage";
import { JobPage } from "./features/feed/JobPage";
import { ApplicationsPage } from "./features/applications/ApplicationsPage";
import { PreparePage } from "./features/application/PreparePage";
import { ReviewPage } from "./features/application/ReviewPage";
import { MasterCvPage } from "./features/master-cv/MasterCvPage";
import { EditRolePage } from "./features/master-cv/EditRolePage";
import { EditTextPage } from "./features/master-cv/EditTextPage";
import { EditListPage } from "./features/master-cv/EditListPage";
import { HistoryPage } from "./features/master-cv/HistoryPage";
import { AppearancePage, AppearanceRow } from "./features/more/AppearancePage";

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
  const [cvPrepareEnabled, setCvPrepareEnabled] = useState(false);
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
        setCvPrepareEnabled(r.cv_prepare_enabled === true);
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
    <MeContext.Provider value={{ displayName, activeProfileId, webActionsEnabled, cvPrepareEnabled }}>
      <div className="shell">
        <BottomNav className="rail" />

        <main className="shell__main">
          <Routes>
            <Route path="/" element={<FeedPage />} />
            <Route path="/jobs/:id" element={<JobPage />} />
            <Route path="/jobs/:id/prepare" element={<PreparePage />} />
            <Route path="/jobs/:id/review" element={<ReviewPage />} />
            <Route path="/applications" element={<ApplicationsPage />} />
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
                <>
                  <Placeholder
                    title="More"
                    blurb={`Signed in as ${displayName}. Settings and preferences live in Streamlit today.`}
                    streamlit={`${STREAMLIT_BASE}/settings`}
                  />
                  <p>
                    <Link className="streamlit-link" to="/more/master-cv">
                      Master CV →
                    </Link>
                  </p>
                  <section className="mcard"><AppearanceRow /></section>
                </>
              }
            />
            <Route path="/more/appearance" element={<AppearancePage />} />
            <Route path="/more/master-cv" element={<MasterCvPage />} />
            <Route path="/more/master-cv/roles/:roleId" element={<EditRolePage />} />
            <Route path="/more/master-cv/edit/:section" element={<EditTextPage />} />
            <Route path="/more/master-cv/lists/:key" element={<EditListPage />} />
            <Route path="/more/master-cv/history" element={<HistoryPage />} />
          </Routes>
        </main>

        <BottomNav className="bottom-nav" />
      </div>
    </MeContext.Provider>
  );
}
