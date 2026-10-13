const DEFAULT_DESTINATION = "/learn";

export function resolveLoginDestination(search: string, origin: string): string {
  const candidate = new URLSearchParams(search).get("next");
  if (!candidate?.startsWith("/") || candidate.startsWith("//") || candidate.includes("\\")) {
    return DEFAULT_DESTINATION;
  }

  try {
    const destination = new URL(candidate, origin);
    const normalizedPath = destination.pathname.toLowerCase().replace(/\/+$/, "") || "/";
    if (destination.origin !== origin || normalizedPath === "/login") {
      return DEFAULT_DESTINATION;
    }
    return `${destination.pathname}${destination.search}${destination.hash}`;
  } catch {
    return DEFAULT_DESTINATION;
  }
}
