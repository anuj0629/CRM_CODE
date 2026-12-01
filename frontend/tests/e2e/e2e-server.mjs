// Starts an isolated StoreLink CRM instance for the Playwright suite:
// fresh SQLite file in .tmp/e2e, demo WooCommerce store, rules-based AI (no API key), test-only accounts,
// and the production frontend build served by FastAPI on one port (http://127.0.0.1:8010).
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const frontend = path.resolve(here, "..", "..");
const root = path.resolve(frontend, "..");
const backend = path.join(root, "backend");
const python = path.join(backend, ".venv", "Scripts", "python.exe");
const dataDir = path.join(root, ".tmp", "e2e");

export const E2E = {
  port: 8010,
  admin: { email: "admin@e2e.local", password: "E2e-Admin-Pass-1" }, // test-only, never used outside this suite
  staff: { email: "staff@e2e.local", password: "E2e-Staff-Pass-1" },
};

rmSync(dataDir, { recursive: true, force: true });
mkdirSync(dataDir, { recursive: true });

const env = {
  ...process.env,
  APP_ENV: "test",
  LOG_LEVEL: "WARNING",
  DATABASE_URL: `sqlite:///${path.join(dataDir, "e2e.db").replaceAll("\\", "/")}`,
  SECRET_KEY: "e2e-only-secret-key-not-used-anywhere-else",
  SEED_ADMIN_EMAIL: E2E.admin.email,
  SEED_ADMIN_PASSWORD: E2E.admin.password,
  SEED_STAFF_EMAIL: E2E.staff.email,
  SEED_STAFF_PASSWORD: E2E.staff.password,
  WOO_MODE: "demo",
  WOO_WEBHOOK_SECRET: "e2e-webhook-secret",
  ANTHROPIC_API_KEY: "",
  SERVE_FRONTEND: "true",
};

function run(cmd, args, cwd) {
  const result = spawnSync(cmd, args, { cwd, env, stdio: "inherit" });
  if (result.status !== 0) throw new Error(`${path.basename(cmd)} ${args.join(" ")} failed`);
}

run(process.execPath, [path.join(frontend, "node_modules", "vite", "bin", "vite.js"), "build", "--logLevel", "warn"], frontend);
run(python, ["-m", "alembic", "upgrade", "head"], backend);
run(python, ["-m", "app.seed", "--import"], backend);

const server = spawn(python, ["-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1",
  "--port", String(E2E.port)], { cwd: backend, env, stdio: "inherit" });
const stop = () => server.kill();
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
process.on("exit", stop);
