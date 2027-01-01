/* Web search for models on OpenRouter: the openrouter:web_search server tool
 * (openrouter.ai/docs/guides/features/server-tools/web-search, December 2026).
 *
 * A server tool, not the `web` plugin: the plugin searches on every request,
 * while the tool lets the model decide, so "hi" costs nothing extra. OpenRouter
 * runs the search itself, so Primnox needs no tool loop and no page fetching.
 *
 * Engine: Parallel "fast", about half a second and $0.001 a search (Exa is
 * $0.007). Naming an engine also makes OpenRouter check a key's spending cap
 * before each paid search, which a tester's capped key relies on. At most 3
 * searches and 10 results a message keep one question from running up cost. */

export const WEB_SEARCH_TOOL = {
  type: 'openrouter:web_search',
  parameters: { engine: 'parallel', mode: 'fast', max_results: 5, max_total_results: 10, max_uses: 3 },
} as const;

/** Only OpenRouter runs this tool; other providers would reject it. */
export function isOpenRouter(baseUrl: string): boolean {
  try {
    const h = new URL(baseUrl).hostname.toLowerCase();
    return h === 'openrouter.ai' || h.endsWith('.openrouter.ai');
  } catch {
    return false;
  }
}

/** The request's extra fields with the search tool added. */
export function withWebSearch(extra?: Record<string, unknown>): Record<string, unknown> {
  const tools = Array.isArray(extra?.tools) ? (extra!.tools as unknown[]) : [];
  return { ...(extra ?? {}), tools: [...tools, WEB_SEARCH_TOOL] };
}

/** Added to the system prompt when search is on. `opensPages`: the chat can look at a page itself (frontend/src/web/pages/look.ts). */
export function webSearchPrompt(now: Date, opensPages = false): string {
  const day = now.toISOString().slice(0, 10);
  return `\n\nToday is ${day}. You can search the web: do it for anything recent or time-sensitive, for facts you are unsure of${opensPages ? '. A link the person gives you is opened, not searched for' : ', and when the person pastes a link (search for that page; you cannot open links directly)'}. Do not search for things you already know well. When you use search results, cite them as Markdown links named by the site, like [bbc.com](https://www.bbc.com/...).`;
}
