import { describe, expect, it } from 'vitest';
import { isLocalUrl, onDeviceFor } from '../src/lib/on-device';

/* These mirror backend/primnox2/models/gateway.py's on_device_for(). If the
 * two ever disagree, the badge claims protection for turns the gateway did
 * not scrub — the one failure this control must never have. */
describe('onDeviceFor', () => {
  it('treats a local runtime as on device', () => {
    expect(onDeviceFor('ollama', 'http://127.0.0.1:11434/v1')).toBe(true);
    expect(onDeviceFor('local', 'http://localhost:8080')).toBe(true);
  });

  it('treats cloud as off device', () => {
    expect(onDeviceFor('cloud', 'https://capi.aerolink.lat')).toBe(false);
  });

  /* The case the shared helper exists for: a gateway listens on loopback and
     forwards to a cloud provider, so the address says local and the
     destination is not. Kind wins. */
  it('treats a loopback gateway as off device', () => {
    expect(onDeviceFor('gateway', 'http://127.0.0.1:20128/v1')).toBe(false);
  });

  it('falls back to the address when the kind is unknown', () => {
    expect(onDeviceFor('', 'http://127.0.0.1:1234/v1')).toBe(true);
    expect(onDeviceFor(undefined, 'https://api.example.com')).toBe(false);
    expect(onDeviceFor('something-new', 'http://localhost:9/v1')).toBe(true);
  });

  it('is not fooled by a hostname that merely starts with localhost', () => {
    expect(isLocalUrl('https://localhost.evil.com/v1')).toBe(false);
  });

  it('recognises the loopback forms the backend does', () => {
    for (const u of ['http://localhost/v1', 'http://127.0.0.1:11434/v1', 'http://0.0.0.0:8000', 'http://[::1]:3000/v1']) {
      expect(isLocalUrl(u), u).toBe(true);
    }
  });
});
