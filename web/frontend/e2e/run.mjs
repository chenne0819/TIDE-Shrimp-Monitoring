import { spawnSync } from "node:child_process";
import { cp, mkdtemp, mkdir, rm, symlink } from "node:fs/promises";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const frontend = fileURLToPath(new URL("../", import.meta.url));
const root = await mkdtemp(path.join(tmpdir(), "tide-e2e-"));

async function reservePort() {
  const server = createServer();
  await new Promise((resolve, reject) => server.once("error", reject).listen(0, "127.0.0.1", resolve));
  return server;
}

try {
  // Next writes build output and type declarations. An isolated app directory
  // also keeps a developer's .env.local and running dev server out of the test.
  const app = path.join(root, "frontend");
  await mkdir(app);
  for (const name of ["src", "public", "next.config.ts", "tsconfig.json", "next-env.d.ts", "package.json"]) {
    await cp(path.join(frontend, name), path.join(app, name), { recursive: true });
  }
  await symlink(path.join(frontend, "node_modules"), path.join(app, "node_modules"), "junction");
  const [web, api] = await Promise.all([reservePort(), reservePort()]);
  const env = {
    ...process.env,
    NEXT_TELEMETRY_DISABLED: "1",
    TIDE_E2E_WEB_DIR: app,
    TIDE_E2E_WEB_PORT: String(web.address().port),
    TIDE_E2E_API_PORT: String(api.address().port),
    NEXT_PUBLIC_API_URL: `http://127.0.0.1:${api.address().port}`,
  };
  await Promise.all([web, api].map((server) => new Promise((resolve) => server.close(resolve))));
  for (const mode of ["local", "login"]) {
    const data = path.join(root, mode);
    await mkdir(data);
    const result = spawnSync(process.execPath, [
      require.resolve("@playwright/test/cli"), "test", "--config=e2e/playwright.config.ts", ...process.argv.slice(2),
    ], { cwd: frontend, env: { ...env, TIDE_E2E_DATA: data, TIDE_E2E_MODE: mode }, stdio: "inherit" });
    if (result.error) throw result.error;
    process.exitCode = result.status ?? 1;
    if (process.exitCode) break;
  }
} finally {
  if (path.dirname(root) === path.resolve(tmpdir())) await rm(root, { recursive: true, force: true });
}
