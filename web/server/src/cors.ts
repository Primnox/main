/* CLIENT_ORIGIN may list several sites, comma-separated (the Render address
   and a custom domain). Browsers accept only one origin in
   access-control-allow-origin, so answer with the caller's own origin when it
   is listed. '*' still allows any site. */

export function parseOrigins(value: string): string[] {
  return value
    .split(',')
    .map((o) => o.trim().replace(/\/+$/, ''))
    .filter(Boolean);
}

/** The allow-origin value for a request, or null to send none. */
export function allowOrigin(allowed: string[], requestOrigin: string | undefined): string | null {
  if (allowed.includes('*')) return '*';
  if (!requestOrigin) return null;
  return allowed.includes(requestOrigin) ? requestOrigin : null;
}
