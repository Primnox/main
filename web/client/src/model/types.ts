/* Model Router types (CRS/1.0-W §5, §10).

   The router runs in the browser and calls providers directly. One normalized
   `StreamEvent` shape regardless of provider wire format — the runtime owns the
   contract, providers adapt to it (CRS §13.1). */

export type Role = 'system' | 'user' | 'assistant' | 'tool';

/** A picture or PDF sent with a user message, as base64. */
export type Attachment = { type: 'image'; mime: string; data: string } | { type: 'pdf'; name: string; data: string };

export interface ChatMessage {
  role: Role;
  content: string;
  /** Pictures and PDFs with this (user) message; each provider sends them its own way. */
  attachments?: Attachment[];
  /** set on role: 'tool' — which call this result answers */
  toolCallId?: string;
  name?: string;
}

export type ProviderId = 'openrouter' | 'anthropic' | 'gemini' | 'groq';

export interface ModelProfile {
  provider: ProviderId;
  model: string;
  apiKey: string;
  /** override the provider's default base URL */
  baseUrl?: string;
  maxOutputTokens?: number;
  temperature?: number;
  /** Provider-specific request fields (OpenRouter's `models` backups, its web search). */
  extraBody?: Record<string, unknown>;
}

export interface ModelRequest {
  /** What is the same with every message of a chat, so that a provider can keep it (promptCache.ts). */
  system?: string;
  /** What is said for this message only, after it. */
  systemForNow?: string;
  messages: ChatMessage[];
  profile: ModelProfile;
  signal?: AbortSignal;
  /** The chat this belongs to: never sent, only a hash of it to OpenRouter (promptCache.ts). */
  conversationId?: string;
}

export type StreamEvent =
  | { type: 'token'; text: string }
  | { type: 'usage'; inputTokens: number; outputTokens: number; /** Of the input, what the provider had kept from before */ cachedTokens?: number; /** OpenRouter's web search tool, this request */ webSearches?: number; /** In dollars, when the provider says (OpenRouter does) */ costUsd?: number }
  /** The model that actually answered, when a router picked it (OpenRouter's chunk `model`). */
  | { type: 'model'; model: string }
  | { type: 'done'; finishReason: string }
  | { type: 'error'; code: ErrorCode; message: string; retryable: boolean };

/** Aligned with CRS §10.2 error codes. */
export type ErrorCode =
  | 'provider_unreachable'
  | 'provider_rate_limited'
  | 'provider_auth'
  | 'provider_quota'
  | 'model_unavailable'
  /** There is a picture with the message, and the model reads words only. */
  | 'no_pictures'
  | 'context_overflow'
  | 'cancelled_by_user'
  | 'internal';

export interface Provider {
  id: ProviderId;
  defaultBaseUrl: string;
  stream(req: ModelRequest): AsyncGenerator<StreamEvent>;
}

/** Map an HTTP status from a provider to a CRS error code. */
export function codeForStatus(status: number): { code: ErrorCode; retryable: boolean } {
  if (status === 401 || status === 403) return { code: 'provider_auth', retryable: false };
  if (status === 402) return { code: 'provider_quota', retryable: false };
  if (status === 404) return { code: 'model_unavailable', retryable: false };
  if (status === 429) return { code: 'provider_rate_limited', retryable: true };
  if (status >= 500) return { code: 'provider_unreachable', retryable: true };
  return { code: 'internal', retryable: false };
}
