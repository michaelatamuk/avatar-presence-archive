import { spawn } from "node:child_process";
import { existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
const root = resolve(here, "..", "..");
const isWindows = process.platform === "win32";
const candidate = isWindows ? join(root, ".venv", "Scripts", "python.exe") : join(root, ".venv", "bin", "python");
const python = process.env.AVATAR_PYTHON || (existsSync(candidate) ? candidate : "python");
const home = process.env.AVATAR_E2E_HOME || join(tmpdir(), `avatar-e2e-home-${process.pid}`);
const port = process.env.AVATAR_E2E_PORT || "8790";

rmSync(home, { recursive: true, force: true });

const child = spawn(
  python,
  ["-m", "avatar.interfaces.cli.main", "serve", "--port", port, "--home", home, "--log-level", "warning", "--no-access-log"],
  { cwd: root, stdio: ["ignore", "inherit", "inherit"], env: { ...process.env } },
);

let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  try {
    child.kill();
  } catch {
    // The child may already be gone.
  }
  rmSync(home, { recursive: true, force: true });
  process.exit(code);
}

process.on("SIGTERM", () => stop(0));
process.on("SIGINT", () => stop(0));
child.on("exit", (code) => {
  rmSync(home, { recursive: true, force: true });
  process.exit(code ?? 0);
});
