import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { fireEvent, render, screen } from '@testing-library/react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { CodeTurn, Item } from '../src/app/code/codeFold';
import { pageOf, partOfAPage } from '../src/app/code/turnChanges';
import { TurnBlock } from '../src/app/views/CodeView';

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as unknown as typeof ResizeObserver;
});
const files = (...paths: string[]) => paths.map((path) => ({ path, added: 1, removed: 0 }));

describe('the page to look at', () => {
  it('is the front page, else the one nearest the top, and never a template', () => {
    expect(pageOf(files('about.html', 'index.html', 'app.js'))).toBe('index.html');
    expect(pageOf(files('site/index.html', 'about.html'))).toBe('about.html');
    expect(pageOf(files('site/menu.html', 'site/index.html'))).toBe('site/index.html');
    expect(pageOf(files('app/templates/index.html', 'node_modules/x/demo.html', '.vitepress/a.html'))).toBeNull();
    expect(pageOf(files('app.py', 'style.css'))).toBeNull();
    expect(partOfAPage('css/style.css') && partOfAPage('app.js') && !partOfAPage('server.py')).toBe(true);
  });

  const show = (onSeePage?: () => void) => {
    const items: Item[] = [{ k: 'tool', name: 'code_write', args: { path: 'index.html' }, status: 'success', output: [], summary: 'Created index.html (12 lines)' }];
    const turn: CodeTurn = { id: 't1', userText: 'A page for my shop', status: 'completed', items, error: null, startedAt: 0 };
    render(
      <FluentProvider theme={webLightTheme}>
        <TurnBlock turn={turn} onAnswer={vi.fn(async () => undefined)} onRetry={vi.fn()} onComment={vi.fn()} onOpenFile={vi.fn()} onOpenArtifact={vi.fn()} activeArtifact={null} onReview={vi.fn()} onSeePage={onSeePage} />
      </FluentProvider>,
    );
  };
  it('has a button with the files that changed, where there is one', () => {
    const see = vi.fn();
    show(see);
    fireEvent.click(screen.getByRole('button', { name: 'See the page' }));
    expect(see).toHaveBeenCalledOnce();
  });
  it('and none where there is not', () => {
    show();
    expect(screen.queryByRole('button', { name: 'See the page' })).toBeNull();
  });
});
