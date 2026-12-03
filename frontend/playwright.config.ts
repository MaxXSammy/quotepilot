import { existsSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { defineConfig } from "@playwright/test";

// Runs the built frontend through the real backend, on a throwaway database in demo mode.
// Run `npm run build` first. No browser is downloaded: an installed one is used.
const venv = resolve("../backend/.venv/Scripts/python.exe");
const python = process.env.E2E_PYTHON ?? (existsSync(venv) ? venv : "python");
const database = join(mkdtempSync(join(tmpdir(), "quotepilot-e2e-")), "e2e.db");
const port = 8199;

export default defineConfig({
  testDir: "e2e",
  // All tests share one server and its data.
  workers: 1,
  forbidOnly: !!process.env.CI,
  use: {
    baseURL: `http://localhost:${port}`,
    channel: process.env.E2E_BROWSER ?? (process.platform === "win32" ? "msedge" : "chrome"),
    locale: "de-DE",
    trace: "retain-on-failure",
  },
  webServer: {
    command: `"${python}" -m uvicorn app.main:create_app --factory --port ${port}`,
    cwd: "../backend",
    url: `http://localhost:${port}/api/health`,
    timeout: 120_000,
    env: {
      QP_DEMO_MODE: "true",
      // Builds the database with the sample data at start.
      QP_DEMO_RESET_HOURS: "6",
      QP_DATABASE_URL: `sqlite:///${database.replaceAll("\\", "/")}`,
      QP_STATIC_DIR: resolve("dist"),
    },
  },
});
