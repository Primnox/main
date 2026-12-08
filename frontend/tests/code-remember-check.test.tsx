import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { CodeComposer } from '../src/app/code/CodeComposer';
import { CheckDialog } from '../src/app/code/CheckDialog';
import { api } from '../src/lib/crs';

const composer = (value: string, onSend = vi.fn(() => true), onRemember = vi.fn()) => {
  render(
    <FluentProvider theme={webLightTheme}>
      <CodeComposer
        sessionId={null}
        value={value}
        onChange={() => {}}
        onSend={onSend}
        onRemember={onRemember}
        mode={'ask' as never}
        onMode={() => {}}
        placeholder="Ask"
      />
    </FluentProvider>,
  );
  return { onSend, onRemember, box: screen.getByRole('textbox', { name: 'Message' }) };
};

describe('# in the Code box', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('adds the line to the instructions instead of sending it', async () => {
    const { box, onSend, onRemember } = composer('# use pnpm, not npm');
    expect(screen.getByText(/Enter adds this line to the project's instructions/)).toBeInTheDocument();
    fireEvent.keyDown(box, { key: 'Enter' });
    await vi.waitFor(() => expect(onRemember).toHaveBeenCalledWith('use pnpm, not npm'));
    expect(onSend).not.toHaveBeenCalled();
  });

  it('leaves headings, issue numbers and longer text alone', async () => {
    for (const text of ['## Plan', '#123 is broken', '# title\nand more']) {
      const { box, onSend, onRemember } = composer(text);
      expect(screen.queryByText(/Enter adds this line/)).not.toBeInTheDocument();
      fireEvent.keyDown(box, { key: 'Enter' });
      await vi.waitFor(() => expect(onSend).toHaveBeenCalled());
      expect(onRemember).not.toHaveBeenCalled();
      cleanup();
    }
  });
});

describe('Check after changes', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("offers the project's own commands and saves the one picked", async () => {
    vi.spyOn(api, 'codeCheck').mockResolvedValue({ command: null, suggestions: ['npm run lint', 'npm test'] });
    const set = vi.spyOn(api, 'codeSetCheck').mockResolvedValue({ command: 'npm test' });
    const onSaved = vi.fn();
    const onClose = vi.fn();
    render(
      <FluentProvider theme={webLightTheme}>
        <CheckDialog sessionId="s" open onClose={onClose} onSaved={onSaved} />
      </FluentProvider>,
    );
    const input = await screen.findByDisplayValue('npm run lint');
    expect(screen.queryByRole('button', { name: 'Turn off' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'npm test' }));
    expect(input).toHaveValue('npm test');
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await vi.waitFor(() => expect(onSaved).toHaveBeenCalledWith('npm test'));
    expect(set).toHaveBeenCalledWith('s', 'npm test');
    expect(onClose).toHaveBeenCalled();
  });

  it('can be turned off once set', async () => {
    vi.spyOn(api, 'codeCheck').mockResolvedValue({ command: 'ruff check .', suggestions: [] });
    const set = vi.spyOn(api, 'codeSetCheck').mockResolvedValue({ command: null });
    render(
      <FluentProvider theme={webLightTheme}>
        <CheckDialog sessionId="s" open onClose={() => {}} />
      </FluentProvider>,
    );
    await screen.findByDisplayValue('ruff check .');
    fireEvent.click(screen.getByRole('button', { name: 'Turn off' }));
    await vi.waitFor(() => expect(set).toHaveBeenCalledWith('s', ''));
  });
});
