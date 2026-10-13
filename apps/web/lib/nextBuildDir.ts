const VERIFICATION_DIST_DIR = /^\.next-verify-[a-f0-9]{32}$/;

export function resolveNextDistDir(configuredDir: string | undefined): string {
  if (configuredDir === undefined || configuredDir === "") {
    return ".next";
  }

  if (!VERIFICATION_DIST_DIR.test(configuredDir)) {
    throw new Error("SOKRAT_NEXT_DIST_DIR must be a generated .next-verify directory name");
  }

  return configuredDir;
}
