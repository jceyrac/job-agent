/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The front is served at the tailnet origin root (`/`); the API lives at `/api`
// on the same origin (spec 046, FR-001). Build output is static, no Node server
// at runtime (FR-011).
export default defineConfig({
  plugins: [react()],
  // The a11y audit reads the stylesheets as text (spec 052 T030, page-header spacing tests), so keep their content in tests.
  test: { css: true },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
