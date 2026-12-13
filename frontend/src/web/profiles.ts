/* Mapping a desktop provider profile onto web/client's model adapters. */
import type { ModelProfile } from '../../../web/client/src/model';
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
