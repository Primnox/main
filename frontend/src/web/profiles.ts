/* Mapping a desktop provider profile onto web/client's model adapters. */
import type { ModelProfile } from '../../../web/client/src/model';
import type { Profile } from '../../../web/client/src/vault/keys';
import type { ProfileRow } from './store';

export function toModelProfile(p: ProfileRow): ModelProfile {
  const url = p.base_url.toLowerCase();
  const provider: ModelProfile['provider'] =
    p.api_type === 'anthropic' || url.includes('anthropic.com')
      ? 'anthropic'
      : url.includes('generativelanguage.googleapis.com')
        ? 'gemini'
        : url.includes('groq.com')
          ? 'groq'
          : 'openrouter';
  const profile: ModelProfile = { provider, model: p.model, apiKey: p.api_key };
  // Any other OpenAI-compatible host goes through the same adapter at its own address.
  if (provider === 'openrouter' && p.base_url && !url.includes('openrouter.ai')) profile.baseUrl = p.base_url;
  return profile;
}

/** Where each provider's own API lives, for the desktop's profile rows. */
const BASE: Record<Profile['provider'], string> = {
  openrouter: 'https://openrouter.ai/api/v1',
  anthropic: 'https://api.anthropic.com',
  gemini: 'https://generativelanguage.googleapis.com/v1beta/openai',
  groq: 'https://api.groq.com/openai/v1',
};

/** A profile saved by web/client (the v1 key bundle, the beta key) as a desktop row. */
export function rowFromProfile(p: Profile): ProfileRow {
  return {
    name: p.name,
    base_url: p.baseUrl ?? BASE[p.provider] ?? '',
    api_type: p.provider === 'anthropic' ? 'anthropic' : 'openai',
    model: p.model,
    kind: 'cloud',
    api_key: p.apiKey,
    models: p.models ?? [],
  };
}
