import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const webDir = resolve(here, "..");
const repoRoot = resolve(webDir, "../..");
const serverDir = resolve(repoRoot, "apps/server");
const outputFile = resolve(webDir, "src/api/schema.d.ts");

const inputArgIdx = process.argv.indexOf("--input");
let tempDir = null;
let openApiFile = inputArgIdx >= 0 ? resolve(process.argv[inputArgIdx + 1]) : null;

try {
  if (!openApiFile) {
    tempDir = mkdtempSync(join(tmpdir(), "insight-openapi-"));
    openApiFile = join(tempDir, "openapi.json");
    execFileSync(
      "uv",
      ["run", "python", "-m", "insight.cli", "export-openapi", "--output", openApiFile],
      { cwd: serverDir, stdio: "inherit" },
    );
  }

  execFileSync(
    process.platform === "win32" ? "pnpm.cmd" : "pnpm",
    ["exec", "openapi-typescript", openApiFile, "-o", outputFile],
    { cwd: webDir, stdio: "inherit" },
  );
  console.log(`Generated OpenAPI TypeScript schema at ${outputFile}`);
} finally {
  if (tempDir) {
    rmSync(tempDir, { recursive: true, force: true });
  }
}
