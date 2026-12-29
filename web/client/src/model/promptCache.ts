/* Paying for a conversation once: what a provider was sent before it reads back for about a tenth of the price, up to the
   first difference. The web asked for none of it until 2026-12-29, so Claude had the whole chat at full price with every
   message, and OpenRouter could hand a chat to another supplier each time, who had kept nothing of it.

   The same rules as the desktop (backend/primnox2/models/gateway.py `needs_cache_markers`, `_mark_for_cache`,
   `_session_key`). OpenAI, DeepSeek, Grok, Moonshot and Groq cache by themselves and are only kept on one supplier. */

const EXPLICIT = ['anthropic/', '~anthropic/', 'google/gemini', 'qwen/qwen3-coder-plus', 'qwen/qwen-plus', 'qwen/qwen-max'];

/** Model families that cache only where a request marks it, through OpenRouter. */
export const needsCacheMarkers = (model: string): boolean => {
  const name = model.toLowerCase().split(':')[0];
  return EXPLICIT.some((p) => name.startsWith(p));
};

/** Below this a provider ignores the mark, and some gateways charge for it. */
const SMALLEST = 1024;
const roughTokens = (text: string) => Math.ceil(text.length / 4);
const MARK = { type: 'ephemeral' } as const;

type Part = { type: string; text?: string; [k: string]: unknown };
export type Wire = { role: string; content: string | Part[] };

const wordsOf = (content: string | Part[]) => (typeof content === 'string' ? content : content.map((p) => p.text ?? '').join(''));

/** With a mark on its last words, or as it is when it has none. */
function marked<T extends Wire>(m: T): T {
  const parts: Part[] = typeof m.content === 'string' ? (m.content ? [{ type: 'text', text: m.content }] : []) : m.content.map((p) => ({ ...p }));
  const at = parts.map((p) => p.type === 'text' && !!p.text).lastIndexOf(true);
  if (at < 0) return m;
  parts[at] = { ...parts[at], cache_control: MARK };
  return { ...m, content: parts };
}

/** Two marks: the end of the instructions, the same with every message, and the end of the conversation so far. The second
 *  only once there is something before it to read back, as writing it costs a quarter more; and not where something is said
 *  for this message only (`forNow`): that stands before the conversation, so the next message couldn't read it back. */
export function markForCache<T extends Wire>(system: string, forNow: string, conversation: T[]): { system: string | Part[]; conversation: T[] } {
  const big = roughTokens(system) >= SMALLEST;
  const all = roughTokens(system) + conversation.reduce((n, m) => n + roughTokens(wordsOf(m.content)), 0);
  const last = conversation.length - 1;
  return {
    system: big ? [{ type: 'text', text: system, cache_control: MARK }, ...(forNow ? [{ type: 'text', text: forNow }] : [])] : system + forNow,
    conversation: !forNow && last >= 1 && all >= SMALLEST ? [...conversation.slice(0, last), marked(conversation[last])] : conversation,
  };
}

/** A chat as OpenRouter's session id, which keeps it on one supplier: a hash, so that no id of ours goes out. */
export async function sessionKey(conversationId: string): Promise<string | undefined> {
  if (!conversationId || !globalThis.crypto?.subtle) return undefined;
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`primnox:${conversationId}`));
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 32);
}
