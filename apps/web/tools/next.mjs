import { spawn } from "node:child_process";
import { resolve } from "node:path";

const nextCli = resolve(process.cwd(), "../../node_modules/next/dist/bin/next");
const child = spawn(process.execPath, [nextCli, ...process.argv.slice(2)], {
  cwd: process.cwd(),
  env: { ...process.env, NEXT_TELEMETRY_DISABLED: "1" },
  stdio: "inherit",
});

child.on("error", (error) => {
  process.stderr.write(`Could not start Next.js: ${error.message}\n`);
  process.exitCode = 1;
});

child.on("exit", (code, signal) => {
  process.exitCode = signal ? 1 : (code ?? 1);
});
