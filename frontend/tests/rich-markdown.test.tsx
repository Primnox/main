import { render, waitFor } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { expect, it } from 'vitest';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { wantsRich } from '../src/app/richMarkdown';

const show = (text: string) => render(<FluentProvider theme={webDarkTheme}><MarkdownMessage text={text} /></FluentProvider>).container;

/* First in this file: nothing has fetched them yet, as on a page just opened. */
it('a reply with maths and HTML is safe before the two readers are here, and drawn once they are', async () => {
  const at = show('**Area** is $\\pi r^2$, <sub>always</sub> <img src=x onerror="window.pwned=1"><script>window.pwned=1</script>');
  expect(at.querySelector('strong')?.textContent).toBe('Area');
  expect(at.querySelector('.katex')).toBeNull();
  expect(at.innerHTML).not.toMatch(/onerror|<script/);
  await waitFor(() => expect(at.querySelector('.katex')).not.toBeNull());
  expect(at.querySelector('sub')?.textContent).toBe('always');
  expect(at.innerHTML).not.toMatch(/onerror|<script/);
});

it('what has maths or HTML asks for them, plain words do not', () => {
  expect(['$x$', '\\(x\\)', '\\[x\\]', 'a<br>b'].map(wantsRich)).toEqual([true, true, true, true]);
  expect(['Dentist, Friday 10:00.', '- one\n- **two**', '[a link](https://example.com)'].map(wantsRich)).toEqual([false, false, false]);
});
