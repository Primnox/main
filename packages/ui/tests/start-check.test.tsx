/* The check that a page's Start starts something (StartCheck.tsx). What it decides is tried in a real browser
 * (qa/web/tests/start-check.spec.ts); here, when it runs, whom it hears and that it goes away. */
import { act, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ARTIFACT_CSP } from '../src/components/ArtifactFrame';
import { StartCheck } from '../src/components/StartCheck';
import { mayStart, stuckMessage } from '../src/lib/startTry';

const GAME = '<canvas></canvas><button>Start</button><script>requestAnimationFrame(f)</script>';
afterEach(() => vi.useRealTimers());

describe('mayStart', () => {
  it('is for pages that run by themselves and have a word to begin with', () => {
    expect(mayStart(GAME)).toBe(true);
    expect(mayStart('<h1>Tea</h1><a>Start here</a>')).toBe(false);
    expect(mayStart('<canvas></canvas><p>A chart</p>')).toBe(false);
  });
});

describe('StartCheck', () => {
  const from = (frame: HTMLIFrameElement, data: unknown, source: unknown = frame.contentWindow) =>
    act(() => { window.dispatchEvent(new MessageEvent('message', { data, source: source as Window })); });

  it('runs the page as sealed as the one on screen, where nobody can see or reach it', () => {
    const { container } = render(<StartCheck html={GAME} onDone={vi.fn()} />);
    const frame = container.querySelector('iframe')!;
    expect(frame.srcdoc.indexOf(ARTIFACT_CSP)).toBeGreaterThan(-1);
    expect(frame.srcdoc.indexOf(ARTIFACT_CSP)).toBeLessThan(frame.srcdoc.indexOf('<canvas>'));
    expect(frame.getAttribute('sandbox')).not.toMatch(/same-origin|popups|top-navigation/);
    expect(frame.hasAttribute('inert') && frame.getAttribute('aria-hidden') === 'true' && frame.tabIndex === -1).toBe(true);
    expect(frame.style.opacity).toBe('0');
  });

  it('says what is wrong, once, and only its own page is heard', () => {
    const done = vi.fn();
    const { container } = render(<StartCheck html={GAME} onDone={done} />);
    const frame = container.querySelector('iframe')!;
    from(frame, { pnxStart: { name: 'Start', drawing: true } }, window);
    from(frame, { pnxStorage: { a: 'b' } });
    expect(done).not.toHaveBeenCalled();
    from(frame, { pnxStart: { name: 'Start', drawing: true } });
    expect(done).toHaveBeenCalledWith(stuckMessage('Start', true));
    expect(stuckMessage('Start', true)).toMatch(/keeps drawing, but nothing in it moves/);
    expect(stuckMessage('Play', false)).toMatch(/Pressing "Play" does nothing/);
  });

  it('is content with a page that is fine, and lets go of one that never answers', () => {
    vi.useFakeTimers();
    const fine = vi.fn();
    const a = render(<StartCheck html={GAME} onDone={fine} />);
    from(a.container.querySelector('iframe')!, { pnxStart: null });
    expect(fine).toHaveBeenCalledWith(null);
    const silent = vi.fn();
    render(<StartCheck html={GAME} onDone={silent} />);
    act(() => { vi.advanceTimersByTime(12_500); });
    expect(silent).toHaveBeenCalledWith(null);
  });
});
