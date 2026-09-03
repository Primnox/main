/* Model catalog + endpoint probe — the web analogue of the desktop's
   "Discover" and "Test" on a provider row.

   Discovery (`listModels`) and the probe (`probeProvider`) both hit the
   provider's model-list endpoint directly from the browser, the same way the
   turn driver reaches it. Best-effort: discovery returns [] on failure and the
   model field stays free-text. This is the one module where provider wire
   differences for *listing* live (capabilities.ts is the equivalent for the
   runtime path). */

import type { ProviderId } from './types';

/* Shown the instant a provider is chosen, before any key. A live fetch
   replaces this once a key is available. Small on purpose — the desktop keeps
   a five-line catalogue and points at a gateway for the rest; the web has no
   gateway, so this is a short seed, not an inventory to maintain. */
export const KNOWN_MODELS: Record<ProviderId, string[]> = {
  openrouter: [
    'anthropic/claude-sonnet-4.5',
    'anthropic/claude-3.7-sonnet',
    'openai/gpt-4o',
    'openai/gpt-4o-mini',
    'google/gemini-2.0-flash-001',
    'meta-llama/llama-3.3-70b-instruct',
    'deepseek/deepseek-chat',
  ],
  anthropic: ['claude-sonnet-5', 'claude-opus-5', 'claude-3-7-sonnet-latest', 'claude-3-5-haiku-latest'],
  gemini: ['gemini-2.0-flash', 'gemini-1.5-pro', 'gemini-1.5-flash'],
  groq: ['llama-3.3-70b-versatile', 'llama-3.1-8b-instant', 'deepseek-r1-distill-llama-70b'],
};

const DEFAULT_BASE: Record<ProviderId, string> = {
  openrouter: 'https://openrouter.ai/api/v1',
  groq: 'https://api.groq.com/openai/v1',
  anthropic: 'https://api.anthropic.com/v1',
  gemini: 'https://generativelanguage.googleapis.com/v1beta',
};

export interface ModelInfo {
  id: string;
  /** true when the provider lists this model at zero cost */
  free: boolean;
}

interface OAList {
  data?: Array<{
    id?: string;
    pricing?: { prompt?: string; completion?: string };
  }>;
}
interface GeminiList {
  models?: Array<{ name?: string; supportedGenerationMethods?: string[] }>;
}

/** The models-list request for a provider — URL + headers, no body. */
function modelsRequest(
  provider: ProviderId,
  apiKey: string,
  baseUrl?: string,
): { url: string; headers: Record<string, string> } {
  const base = (baseUrl?.trim() || DEFAULT_BASE[provider]).replace(/\/$/, '');
  switch (provider) {
    case 'openrouter':
      return { url: `${base}/models`, headers: {} };
    case 'groq':
      return { url: `${base}/models`, headers: { authorization: `Bearer ${apiKey}` } };
    case 'anthropic':
      return {
        url: `${base}/models?limit=1000`,
        headers: {
          'x-api-key': apiKey,
          'anthropic-version': '2023-06-01',
          'anthropic-dangerous-direct-browser-access': 'true',
        },
      };
    case 'gemini':
      return { url: `${base}/models?pageSize=1000`, headers: { 'x-goog-api-key': apiKey } };
  }
}

const isZero = (s: string | undefined): boolean => s === '0' || s === '0.0' || Number(s) === 0;

function parseInfos(provider: ProviderId, body: unknown): ModelInfo[] {
  if (provider === 'gemini') {
    const j = body as GeminiList;
    return dedupe(
      (j.models ?? [])
        .filter((m) => (m.supportedGenerationMethods ?? []).includes('generateContent'))
        .map((m) => ({ id: String(m.name ?? '').replace(/^models\//, ''), free: false })),
    );
  }
  const j = body as OAList;
  return dedupe(
    (j.data ?? []).map((m) => {
      const id = String(m.id ?? '');
      // OpenRouter marks free models with a `:free` suffix and/or zero pricing.
      const free =
        id.endsWith(':free') || (isZero(m.pricing?.prompt) && isZero(m.pricing?.completion));
      return { id, free };
    }),
  );
}

function dedupe(xs: ModelInfo[]): ModelInfo[] {
  const seen = new Map<string, ModelInfo>();
  for (const x of xs) if (x.id && !seen.has(x.id)) seen.set(x.id, x);
  return [...seen.values()].sort((a, b) => a.id.localeCompare(b.id));
}

/** Discover the provider's models with free/paid detail. [] on any failure. */
export async function listModelsDetailed(
  provider: ProviderId,
  apiKey: string,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<ModelInfo[]> {
  const { url, headers } = modelsRequest(provider, apiKey, baseUrl);
  try {
    const res = await fetch(url, { headers, signal });
    if (!res.ok) return [];
    return parseInfos(provider, await res.json());
  } catch {
    return [];
  }
}

/** Just the ids — the shape stored on a profile. */
export async function listModels(
  provider: ProviderId,
  apiKey: string,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<string[]> {
  return (await listModelsDetailed(provider, apiKey, baseUrl, signal)).map((m) => m.id);
}

export interface Probe {
  ok: boolean;
  reason: 'reachable' | 'rejected' | 'unreachable' | 'no_key';
  /** the provider's own words when it rejects — kept verbatim */
  detail: string;
  latencyMs: number;
  models: string[];
  status: number | null;
}

/** Probe the endpoint with the stored key and report what came back, in the
    provider's terms — reachable, rejected, or unreachable. */
export async function probeProvider(
  provider: ProviderId,
  apiKey: string,
  baseUrl?: string,
  signal?: AbortSignal,
): Promise<Probe> {
  if (provider !== 'openrouter' && !apiKey.trim()) {
    return { ok: false, reason: 'no_key', detail: 'no API key set', latencyMs: 0, models: [], status: null };
  }
  const { url, headers } = modelsRequest(provider, apiKey, baseUrl);
  const t0 = performance.now();
  try {
    const res = await fetch(url, { headers, signal });
    const latencyMs = Math.round(performance.now() - t0);
    const text = await res.text();
    if (res.ok) {
      let models: string[] = [];
      try {
        models = parseInfos(provider, JSON.parse(text)).map((m) => m.id);
      } catch {
        /* endpoint answered but not with a list we know */
      }
      return { ok: true, reason: 'reachable', detail: `${models.length} models`, latencyMs, models, status: res.status };
    }
    return {
      ok: false,
      reason: 'rejected',
      detail: extractError(text) || `HTTP ${res.status}`,
      latencyMs,
      models: [],
      status: res.status,
    };
  } catch (e) {
    return {
      ok: false,
      reason: 'unreachable',
      detail: e instanceof Error ? e.message : String(e),
      latencyMs: Math.round(performance.now() - t0),
      models: [],
      status: null,
    };
  }
}

function extractError(body: string): string {
  try {
    const j = JSON.parse(body) as { error?: { message?: string } | string; message?: string };
    if (typeof j.error === 'string') return j.error;
    return j.error?.message ?? j.message ?? body.slice(0, 200);
  } catch {
    return body.slice(0, 200);
  }
}
