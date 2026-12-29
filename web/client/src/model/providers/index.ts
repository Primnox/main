import { Provider, ProviderId } from '../types';
import { makeOpenAICompatProvider } from './openai-compat';
import { anthropicProvider } from './anthropic';
import { geminiProvider } from './gemini';

export const openrouterProvider: Provider = makeOpenAICompatProvider({
  id: 'openrouter',
  defaultBaseUrl: 'https://openrouter.ai/api/v1',
  extraHeaders: () => ({
    // Which app a request comes from (openrouter.ai/docs/app-attribution). The site everybody may know and never the address
    // this page is open at: until 2026-12-29 it was that one, and OpenRouter made a public page for it.
    // The same as the desktop's (backend/primnox2/models/suppliers.py `APP`).
    'http-referer': 'https://primnox.tech',
    'x-openrouter-title': 'Primnox',
  }),
});

export const groqProvider: Provider = makeOpenAICompatProvider({
  id: 'groq',
  defaultBaseUrl: 'https://api.groq.com/openai/v1',
});

export const providers: Record<ProviderId, Provider> = {
  openrouter: openrouterProvider,
  groq: groqProvider,
  anthropic: anthropicProvider,
  gemini: geminiProvider,
};

export { makeOpenAICompatProvider, anthropicProvider, geminiProvider };
