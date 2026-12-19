import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import "./styles/tokens.css";
import "./styles/app.css";
import { applyToDocument, readAppearance } from "./lib/appearance";

// The head script (public/theme-init.js) already applied the saved choice before first paint; this keeps
// the metas and the attribute in step once the app is running.
applyToDocument(readAppearance(() => window.localStorage));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
