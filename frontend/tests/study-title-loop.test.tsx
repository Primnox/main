/* Study hands its title-bar content up to the app, which stores it and
 * re-renders — passing a fresh search callback each time, as App.tsx does.
 * The effect that hands it up ran on every render (a new style object and a
 * new callback each time), so each hand-up caused the next: "Maximum update
 * depth exceeded", seen on a phone-width window. It now settles. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { useCallback, useState, type ReactNode } from 'react';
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
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

let handUps = 0;
function Host() {
  const [title, setTitle] = useState<ReactNode>(null);
  // Stable, like App's setStudyTitle.
  const onTitle = useCallback((t: ReactNode) => { handUps++; setTitle(t); }, []);
  return (
    <>
      <div data-testid="bar">{title}</div>
      {/* A new function every render, like App's openSearch. */}
      <StudyView onTitle={onTitle} onSearch={() => {}} />
    </>
  );
}

describe('Study title bar', () => {
  it('hands its title up a bounded number of times', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    handUps = 0;
    render(<PrimnoxFluentProvider><Host /></PrimnoxFluentProvider>);
    await waitFor(() => expect(screen.getByTestId('bar').querySelector('button')).not.toBeNull());
    await new Promise((r) => setTimeout(r, 300));
    const settled = handUps;
    await new Promise((r) => setTimeout(r, 300));
    expect(handUps).toBe(settled);
    expect(handUps).toBeLessThan(15);
    expect(err.mock.calls.some((c) => String(c[0]).includes('Maximum update depth'))).toBe(false);
  });
});
