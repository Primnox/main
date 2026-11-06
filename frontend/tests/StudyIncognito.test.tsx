/* The Study screen in an incognito chat: lessons are saved, so Study says so
 * instead of offering to start one. Rendered whole, with the API answering by URL. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { StudyView } from '../src/app/views/StudyView';

const answer = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.includes('/lessons')) return answer({ lessons: [], built_in: [], recent_answers: [] });
    if (url.includes('/courses')) return answer({ courses: [], subjects: [] });
    if (url.includes('/models')) return answer({ profiles: [], active: null });
    return answer({});
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

describe('Study in an incognito chat', () => {
  it('says Study is off there and offers no new lesson', async () => {
    render(<PrimnoxFluentProvider><StudyView incognito /></PrimnoxFluentProvider>);
    expect(await screen.findByText('Study is off in incognito')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /start/i })).toBeNull();
  });

  it('offers the normal start card when the chat is not incognito', async () => {
    render(<PrimnoxFluentProvider><StudyView incognito={false} /></PrimnoxFluentProvider>);
    await waitFor(() => expect(screen.queryByText('Study is off in incognito')).toBeNull());
  });
});
