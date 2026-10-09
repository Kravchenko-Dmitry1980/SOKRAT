import { spawn } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const workspaceRoot = resolve(fileURLToPath(new URL("..", import.meta.url)));
const projectRoot = resolve(workspaceRoot, "../..");
const playwrightCli = resolve(projectRoot, "node_modules/@playwright/test/cli.js");
const [command = "test", ...args] = process.argv.slice(2);
const child = spawn(process.execPath, [playwrightCli, command, ...args], {
  cwd: workspaceRoot,
  env: {
    ...process.env,
    PLAYWRIGHT_BROWSERS_PATH:
      process.env.PLAYWRIGHT_BROWSERS_PATH ?? resolve(projectRoot, ".cache/playwright"),
  },
  stdio: "inherit",
});

child.on("error", (error) => {
  process.stderr.write(`Could not start Playwright: ${error.message}\n`);
  process.exitCode = 1;
});

child.on("exit", (code, signal) => {
  process.exitCode = signal ? 1 : (code ?? 1);
});
