import { render } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { expect, it } from 'vitest';
import { MarkdownMessage } from '../src/app/MarkdownMessage';

/* A model can stream half an emoji, or text cut in the middle of one. The HTML parser under the maths
   and the raw HTML threw on some of those ("Invalid code point 1114112", parse5 before 8.1.1), and an
   error while drawing one message takes the chat with it. */
const BROKEN = ['\ud800\ud800', '\udc00\udc00', '\ud800\udbff', '\ud83d', '\udbff\ue000', '\ud800x'];
const WAYS: [string, (t: string) => string][] = [
  ['plain', (t) => `one ${t} two`],
  ['maths', (t) => `$$\\text{${t}}$$`],
  ['maths that fails', (t) => `$$\\frac{${t}$$`],
  ['raw HTML', (t) => `<b>${t}</b>`],
];

it.each(WAYS)('draws a message with broken characters in it: %s', (_name, way) => {
  for (const bad of BROKEN) {
    const { container, unmount } = render(
      <FluentProvider theme={webDarkTheme}><MarkdownMessage text={`Before.\n\n${way(bad)}\n\nAfter.`} /></FluentProvider>,
    );
    expect(container.textContent).toContain('After.');
    unmount();
  }
});
