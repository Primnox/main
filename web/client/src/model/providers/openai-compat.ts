/* OpenAI-compatible chat completions streaming.

   Covers OpenRouter and Groq (and, via OpenRouter, OpenAI models — Q6). The
   wire format is identical; only the base URL and a couple of headers differ. */

import { markForCache, needsCacheMarkers, sessionKey, type Wire } from '../promptCache';
import { parseSSE } from '../sse';
import { blankReply, suppliersToSkip } from '../suppliers';
import { isOpenRouter } from '../webSearch';
import {
  ModelRequest,
  Provider,
  ProviderId,
  StreamEvent,
  codeForStatus,
} from '../types';

interface Options {
  id: ProviderId;
  defaultBaseUrl: string;
  extraHeaders?: (req: ModelRequest) => Record<string, string>;
}

type Message = ModelRequest['messages'][number];
const hasPicture = (m: Message | undefined) => !!m?.attachments?.some((a) => a.type === 'image');
const withoutPictures = (m: Message): Message =>
  hasPicture(m)
    ? { ...m, content: `${m.content}\n\n[A picture was attached here. This model reads words only, so it isn't included: never say what it shows.]`, attachments: m.attachments!.filter((a) => a.type !== 'image') }
    : m;
/** OpenRouter: "No endpoints found that support image input". Groq: "content must be a string". */
const refusesPictures = (status: number, why: string) =>
  [400, 404, 415, 422].includes(status) && /image[_ ]?(?:input|url)|support\w*\b[^.]{0,30}(?:image|vision)|(?:image|vision)[^.]{0,40}not support|content must be a string/i.test(why);

export function makeOpenAICompatProvider(opts: Options): Provider {
  return {
    id: opts.id,
    defaultBaseUrl: opts.defaultBaseUrl,
    async *stream(req: ModelRequest): AsyncGenerator<StreamEvent> {
      const base = req.profile.baseUrl ?? opts.defaultBaseUrl;
      // Pictures as image_url parts; PDFs as OpenRouter's `file` part.
      const toWire = (from: ModelRequest['messages']) => from.map((m) =>
        m.attachments?.length
          ? {
              role: m.role,
              content: [
                { type: 'text', text: m.content },
                ...m.attachments.map((a) =>
                  a.type === 'image'
                    ? { type: 'image_url', image_url: { url: `data:${a.mime};base64,${a.data}` } }
                    : { type: 'file', file: { filename: a.name, file_data: `data:application/pdf;base64,${a.data}` } },
                ),
              ],
            }
          : { role: m.role, content: m.content },
      );
      const onOpenRouter = isOpenRouter(base);
      const forNow = req.systemForNow ?? '';
      const asked = (from: ModelRequest['messages']) => {
        const wire = toWire(from);
        const kept = onOpenRouter && needsCacheMarkers(req.profile.model)
          ? markForCache<Wire>(req.system ?? '', forNow, wire)
          : { system: (req.system ?? '') + forNow, conversation: wire };
        return kept.system.length ? [{ role: 'system', content: kept.system }, ...kept.conversation] : kept.conversation;
      };
      let messages = asked(req.messages);
      const session = onOpenRouter && req.conversationId ? await sessionKey(req.conversationId) : undefined;
      const skip = onOpenRouter ? suppliersToSkip(req.profile.model) : [];
      const send = (ignore: string[]) =>
        fetch(`${base}/chat/completions`, {
          method: 'POST',
          signal: req.signal,
          headers: {
            'content-type': 'application/json',
            authorization: `Bearer ${req.profile.apiKey}`,
            // No other service is told which app this is.
            ...(onOpenRouter ? opts.extraHeaders?.(req) ?? {} : {}),
          },
          // Nor does the browser add this page's address by itself.
          referrerPolicy: 'no-referrer',
          body: JSON.stringify({
            model: req.profile.model,
            messages,
            stream: true,
            stream_options: { include_usage: true },
            temperature: req.profile.temperature,
            max_tokens: req.profile.maxOutputTokens,
            ...(ignore.length ? { provider: { ignore } } : {}),
            ...(session ? { session_id: session } : {}),
            ...(req.profile.extraBody ?? {}),
          }),
        });

      let res: Response;
      try {
        res = await send(skip);
        // Passing suppliers over left the model with none: better one of them than no answer.
        if (res.status === 404 && skip.length) res = await send([]);
        if (!res.ok && req.messages.some(hasPicture)) {
          const why = await safeText(res);
          if (refusesPictures(res.status, why)) {
            /* "That model isn't available" was what the person read, and every later message in the chat ended the same way, for the picture
               goes with each (2027-01-01). One sent just now is what is asked about, so that is said. An older one is left out. */
            if (hasPicture(req.messages.filter((m) => m.role === 'user').pop())) {
              yield { type: 'error', code: 'no_pictures', message: why, retryable: false };
              return;
            }
            messages = asked(req.messages.map(withoutPictures));
            res = await send(skip);
          } else {
            const { code, retryable } = codeForStatus(res.status);
            yield { type: 'error', code, message: why, retryable };
            return;
          }
        }
      } catch (e) {
        if ((e as Error).name === 'AbortError') {
          yield { type: 'error', code: 'cancelled_by_user', message: 'cancelled', retryable: false };
          return;
        }
        yield { type: 'error', code: 'provider_unreachable', message: String(e), retryable: true };
        return;
      }

      if (!res.ok || !res.body) {
        const { code, retryable } = codeForStatus(res.status);
        yield { type: 'error', code, message: await safeText(res), retryable };
        return;
      }

      let finish: string | null = null;
      let named = false;
      let supplier: string | null = null;
      let said = false;
      let wrote = 0;
      for await (const msg of parseSSE(res.body, req.signal)) {
        const line = msg.data.trim();
        if (line === '[DONE]') finish ??= 'stop';
        if (!line || line === '[DONE]') continue;
        let json: OACompletionChunk;
        try {
          json = JSON.parse(line);
        } catch {
          continue;
        }
        // OpenRouter reports a provider that fails mid-reply inside the stream, after the 200.
        if (json.error) {
          const { code, retryable } = codeForStatus(Number(json.error.code) || 502);
          yield { type: 'error', code, message: json.error.message ?? 'provider error', retryable };
          return;
        }
        if (!named && typeof json.model === 'string' && json.model) {
          named = true;
          yield { type: 'model', model: json.model };
        }
        if (typeof json.provider === 'string') supplier = json.provider;
        const choice = json.choices?.[0];
        const delta = choice?.delta?.content;
        if (delta) {
          said ||= !!delta.trim();
          yield { type: 'token', text: delta };
        }
        if (choice?.delta?.tool_calls) said = true;
        if (choice?.finish_reason) finish = choice.finish_reason;
        if (json.usage) {
          wrote = json.usage.completion_tokens ?? wrote;
          yield {
            type: 'usage',
            inputTokens: json.usage.prompt_tokens ?? 0,
            outputTokens: json.usage.completion_tokens ?? 0,
            cachedTokens: json.usage.prompt_tokens_details?.cached_tokens ?? undefined,
            webSearches: json.usage.server_tool_use_details?.web_search_requests ?? undefined,
            costUsd: json.usage.cost,
          };
        }
      }
      // Every complete answer says it's done; one that just ends was cut off on the way.
      if (finish === null) {
        yield { type: 'error', code: 'provider_unreachable', message: 'the reply ended early', retryable: true };
        return;
      }
      // Words were written and paid for, and none arrived: ask someone else next time.
      if (onOpenRouter && !said && wrote > 0 && finish === 'stop') blankReply(req.profile.model, supplier);
      yield { type: 'done', finishReason: finish };
    },
  };
}

async function safeText(res: Response): Promise<string> {
  try {
    const t = await res.text();
    return t.slice(0, 500);
  } catch {
    return `HTTP ${res.status}`;
  }
}

interface OACompletionChunk {
  error?: { code?: number | string; message?: string };
  model?: string;
  /** Which of OpenRouter's suppliers answered. */
  provider?: string;
  choices?: Array<{
    delta?: { content?: string; tool_calls?: unknown };
    finish_reason?: string | null;
  }>;
  usage?: {
    prompt_tokens?: number;
    completion_tokens?: number;
    prompt_tokens_details?: { cached_tokens?: number };
    cost?: number;
    /** OpenRouter server tools (web search) this request ran. */
    server_tool_use_details?: { web_search_requests?: number };
  };
}
