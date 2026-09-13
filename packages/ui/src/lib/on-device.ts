/* Is a provider on this device, and therefore not scrubbed?
 *
 * A mirror of backend/primnox2/models/gateway.py's on_device_for(). The
 * gateway skips the Privacy Mirror for on-device candidates
 * (`if not cand.is_local` in _stream_with_failover), so any badge claiming
 * protection has to answer this the same way the thing doing the scrubbing
 * does, or it will claim protection for a turn that was never scrubbed.
 *
 * The subtlety this exists for: a localhost ADDRESS is not a localhost
 * DESTINATION. OmniRoute, LiteLLM and gateways of that shape listen on
 * 127.0.0.1 and forward to a cloud provider immediately after — so the URL
 * heuristic alone would answer "on device" for a prompt that is about to
 * leave the machine. The catalogue's `kind` is the authority when known; the
 * URL is only the fallback for an endpoint nobody has classified.
 */

const ON_DEVICE_KINDS = new Set(['ollama', 'local']);
const OFF_DEVICE_KINDS = new Set(['cloud', 'gateway']);

const LOCAL_URL = /^https?:\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(:\d+)?(\/|$)/i;

export function isLocalUrl(baseUrl: string | undefined): boolean {
  return LOCAL_URL.test(baseUrl ?? '');
}

export function onDeviceFor(kind: string | undefined, baseUrl: string | undefined): boolean {
  const k = (kind ?? '').toLowerCase();
  if (ON_DEVICE_KINDS.has(k)) return true;
  if (OFF_DEVICE_KINDS.has(k)) return false;
  return isLocalUrl(baseUrl);
}
