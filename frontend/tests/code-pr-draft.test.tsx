import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { GitActions } from '../src/app/code/SessionPanes';

/* The pull request form fills itself from the branch (tracker 9.8). A draft
   only goes into fields the person hasn't written in, and a branch with
   nothing to describe says why instead of failing. */

type Answer = { status: number; body: object };
let prAnswers: Answer[];
let prCalls: number;

beforeEach(() => {
  prCalls = 0;
  prAnswers = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.endsWith('/git/branches')) return new Response(JSON.stringify({ branches: [], current: 'feature', gh: true, git: true }));
    if (url.endsWith('/git/draft-pr')) {
      prCalls += 1;
      const a = prAnswers.shift() ?? { status: 200, body: { title: 'Again', body: 'b', base: 'main' } };
      return new Response(JSON.stringify(a.body), { status: a.status });
    }
    return new Response('{}');
  }));
});
afterEach(() => vi.unstubAllGlobals());

const git = { repo: true as const, branch: 'feature', ahead: 2, behind: 0, files: [], truncated: false };
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

async function openForm() {
  render(
    <FluentProvider theme={webLightTheme}>
      <GitActions sessionId="s1" git={git} selected={new Set()} onDone={() => undefined} />
    </FluentProvider>,
  );
  await settle();
  fireEvent.click(screen.getByRole('button', { name: 'Open a pull request' }));
  await settle();
  await settle();
}
const title = () => screen.getByLabelText('Pull request title') as HTMLInputElement;
const body = () => screen.getByLabelText('Pull request description') as HTMLTextAreaElement;

describe('PR title and description drafted from the branch (tracker 9.8)', () => {
  it('fills both fields when the form opens, and says where they came from', async () => {
    prAnswers = [{ status: 200, body: { title: 'Fix login', body: '- Stop double submit', base: 'origin/main' } }];
    await openForm();
    expect(title().value).toBe('Fix login');
    expect(body().value).toBe('- Stop double submit');
    expect(screen.getByText('Drafted from the commits feature adds to main. Edit it, or open it as it is.')).toBeTruthy();
  });

  it('nothing is drafted until the form is opened', async () => {
    render(
      <FluentProvider theme={webLightTheme}>
        <GitActions sessionId="s1" git={git} selected={new Set()} onDone={() => undefined} />
      </FluentProvider>,
    );
    await settle();
    expect(prCalls).toBe(0);
  });

  it('an edited title is the person’s: Redraft is the only way to replace it, and the note goes', async () => {
    prAnswers = [{ status: 200, body: { title: 'Fix login', body: 'x', base: 'main' } }];
    await openForm();
    fireEvent.change(title(), { target: { value: 'My own title' } });
    expect(screen.queryByText(/Drafted from the commits/)).toBeNull();
    expect(title().value).toBe('My own title');
  });

  it('Redraft asks again and replaces the draft', async () => {
    prAnswers = [
      { status: 200, body: { title: 'First', body: 'one', base: 'main' } },
      { status: 200, body: { title: 'Second', body: 'two', base: 'main' } },
    ];
    await openForm();
    fireEvent.click(screen.getByRole('button', { name: 'Redraft' }));
    await settle();
    await settle();
    expect(prCalls).toBe(2);
    expect(title().value).toBe('Second');
    expect(body().value).toBe('two');
  });

  it('a model that does not answer leaves the fields empty, with Try again and the reason on hover', async () => {
    prAnswers = [{ status: 200, body: { title: '', body: '', base: 'main', reason: 'timed out' } }];
    await openForm();
    expect(title().value).toBe('');
    const note = screen.getByText("Couldn't draft it: the model didn't answer. Write one, or try again.");
    expect(note.getAttribute('title')).toBe('timed out');
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
  });

  it('a branch with nothing to describe says why, with no Try again', async () => {
    prAnswers = [{ status: 400, body: { detail: "feature has no commits that main doesn't have." } }];
    await openForm();
    expect(screen.getByText(/feature has no commits that main doesn't have/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
    expect(title().value).toBe('');
  });

  it('closing and reopening an untouched draft asks again; a typed one is left alone', async () => {
    prAnswers = [{ status: 200, body: { title: 'First', body: 'one', base: 'main' } }];
    await openForm();
    fireEvent.change(body(), { target: { value: 'typed by me' } });
    const toggle = screen.getByRole('button', { name: 'Open a pull request' });
    fireEvent.click(toggle);
    await settle();
    fireEvent.click(toggle);
    await settle();
    await settle();
    expect(prCalls).toBe(1);
    expect(body().value).toBe('typed by me');
  });
});
