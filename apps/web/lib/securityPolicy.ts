export function createContentSecurityPolicy(nonce: string, isDevelopment: boolean): string {
  const developmentDirectives = isDevelopment ? " 'unsafe-eval'" : "";
  const developmentConnections = isDevelopment ? " ws: wss:" : "";

  return [
    "default-src 'self'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self'",
    "object-src 'none'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${developmentDirectives}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src 'self'${developmentConnections}`,
    "media-src 'self' blob:",
    "frame-src 'self' blob:",
    "worker-src 'self' blob:",
  ].join("; ");
}
