import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import path from "node:path";

const frontend = path.resolve(__dirname, "..");
const web = `http://127.0.0.1:${process.env.TIDE_E2E_WEB_PORT}`;
const backend = process.env.NEXT_PUBLIC_API_URL;
const data = process.env.TIDE_E2E_DATA;
if (!data || !backend) throw new Error("Start the isolated servers with npm run test:e2e.");
const venv = path.resolve(frontend, "..", ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = process.env.TIDE_BACKEND_PYTHON || (existsSync(venv) ? venv : "python");
process.env.TIDE_BACKEND_PYTHON = python;

export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.ts",
  outputDir: path.join(data, "results"),
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 30_000 },
  reporter: "list",
  projects: [{ name: process.env.TIDE_E2E_MODE }],
  use: { baseURL: web, browserName: "chromium", channel: "chromium", contextOptions: { reducedMotion: "reduce" } },
  webServer: [
    {
      command: `"${python}" -B e2e/serve.py`,
      cwd: frontend,
      url: `${backend}/api/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `node node_modules/next/dist/bin/next dev --webpack --hostname 127.0.0.1 --port ${process.env.TIDE_E2E_WEB_PORT}`,
      cwd: process.env.TIDE_E2E_WEB_DIR, url: web, reuseExistingServer: false, timeout: 180_000,
    },
  ],
});
