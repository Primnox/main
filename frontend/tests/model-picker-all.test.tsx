/* Every model a provider has, in the menu under a message (app/ModelPicker.tsx, AllModels.tsx). 2026-12-29: it showed one
 * model a provider, offered Ollama without any, and went on showing the old one after a switch somewhere else. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, configure, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { api } from '../src/lib/crs';
import { modelChanged } from '../src/lib/modelLabel';
import { ModelPicker } from '../src/app/ModelPicker';
import { PrivacyBadge } from '../src/app/PrivacyBadge';

configure({ defaultHidden: true });          // jsdom and Fluent's dialogs, as in model-picker-credits.test.tsx

const row = (name: string, model: string, models: string[] = [model], over: object = {}) => ({ name, model, models, active: false, kind: '', base_url: 'https://x.test/v1', ...over });
const FEW = ['claude-opus-5.6', 'claude-sonnet-5.6', 'claude-haiku-5.5'];
const MANY = Array.from({ length: 200 }, (_, i) => `maker/model-${i}`);
const has = (...profiles: object[]) => vi.spyOn(api, 'models').mockResolvedValue({ profiles } as never);
const show = (onManage?: () => void) => render(<FluentProvider theme={webLightTheme}><ModelPicker onManage={onManage} /></FluentProvider>);
const button = (name: string | RegExp = /^Model:/) => screen.findByRole('button', { name });
const names = () => screen.getAllByRole('menuitemradio').map((x) => x.textContent);

describe('choosing among every model', () => {
  let use: ReturnType<typeof vi.spyOn>;
  let activate: ReturnType<typeof vi.spyOn>;
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })));
    use = vi.spyOn(api, 'useModel').mockResolvedValue({} as never);
    activate = vi.spyOn(api, 'activateModel').mockResolvedValue({} as never);
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('lists all of a provider that has a few, and one press changes the model', async () => {
    has(row('Claude', FEW[0], FEW, { active: true }), row('Work', 'qwen', ['qwen']));
    show();
    await userEvent.click(await button(`Model: ${FEW[0]}`));
    expect(names()).toEqual([...FEW, 'Workqwen']);
    await userEvent.click(screen.getByRole('menuitemradio', { name: FEW[1] }));
    await waitFor(() => expect(use).toHaveBeenCalledWith('Claude', FEW[1]));
    expect(activate).not.toHaveBeenCalled();       // it is that provider's turn already
  });

  it('switches provider and model in one press', async () => {
    has(row('Claude', FEW[0], FEW), row('Work', 'qwen', ['qwen'], { active: true }));
    show();
    await userEvent.click(await button());
    await userEvent.click(screen.getByRole('menuitemradio', { name: FEW[2] }));
    await waitFor(() => expect(activate).toHaveBeenCalledWith('Claude'));
    expect(use).toHaveBeenCalledWith('Claude', FEW[2]);
  });

  it('finds one of hundreds by typing, and keeps it in the menu afterwards', async () => {
    const models = has(row('OpenRouter', MANY[7], MANY, { active: true }));
    show();
    await userEvent.click(await button('Model: model-7'));
    expect(names()).toEqual([MANY[7]]);
    await userEvent.click(screen.getByRole('menuitem', { name: 'All models…' }));
    const find = await screen.findByRole('combobox', { name: 'Find a model' });
    expect(screen.getAllByRole('option')).toHaveLength(150);
    expect(screen.getByText(/50 more/)).toBeTruthy();
    await userEvent.type(find, 'router 142');
    expect(screen.getAllByRole('option').map((x) => x.textContent)).toEqual([MANY[142]]);
    await userEvent.keyboard('{Enter}');
    await waitFor(() => expect(use).toHaveBeenCalledWith('OpenRouter', MANY[142]));
    models.mockResolvedValue({ profiles: [row('OpenRouter', MANY[142], MANY, { active: true })] } as never);
    act(() => modelChanged());
    await userEvent.click(await button('Model: model-142'));
    expect(names()).toEqual([MANY[142], MANY[7]]);
  });

  it('asks a provider nobody has asked what it has, without touching the model in use', async () => {
    const models = has(row('Never asked', 'one', ['one'], { active: true }));
    const discover = vi.spyOn(api, 'discoverModels').mockImplementation(async () => {
      models.mockResolvedValue({ profiles: [row('Never asked', 'one', ['one', 'two'], { active: true })] } as never);
      return { found: ['one', 'two'] } as never;
    });
    show();
    await userEvent.click(await button());
    await userEvent.click(screen.getByRole('menuitem', { name: 'All models…' }));
    await userEvent.click(await screen.findByRole('option', { name: 'two' }));
    expect(discover).toHaveBeenCalledWith('Never asked', true);
    await waitFor(() => expect(use).toHaveBeenCalledWith('Never asked', 'two'));
  });

  it('never offers a provider without a model as if it worked', async () => {
    const manage = vi.fn();
    has(row('Ollama (local)', '', [], { kind: 'ollama', active: true }), row('Work', 'qwen', ['qwen']));
    show(manage);
    await userEvent.click(await button('Model: choose a model'));
    expect(names()).toEqual(['Workqwen']);
    await userEvent.click(screen.getByRole('menuitem', { name: /Ollama \(local\)/ }));
    expect(manage).toHaveBeenCalled();
    expect(activate).not.toHaveBeenCalled();
  });

  it('shows a switch that was made somewhere else', async () => {
    const models = has(row('A', 'a', ['a'], { active: true }), row('B', 'b', ['b']));
    show();
    await button('Model: A');
    models.mockResolvedValue({ profiles: [row('A', 'a'), row('B', 'b', ['b'], { active: true })] } as never);
    act(() => { window.dispatchEvent(new Event('focus')); });        // on the phone, and then back at the PC
    await button('Model: B');
    models.mockResolvedValue({ profiles: [row('A', 'a', ['a'], { active: true }), row('B', 'b')] } as never);
    act(() => modelChanged());                                       // in Settings
    await button('Model: A');
  });

  it('comes back by itself when the list could not be read', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const models = vi.spyOn(api, 'models').mockRejectedValue(new Error('starting'));
    show(() => undefined);
    expect(await button('Model: choose a model')).toBeTruthy();
    models.mockResolvedValue({ profiles: [row('A', 'a', ['a'], { active: true })] } as never);
    await act(() => vi.advanceTimersByTimeAsync(4100));
    await button('Model: A');
    models.mockRejectedValue(new Error('gone for a moment'));
    act(() => modelChanged());
    await act(() => vi.advanceTimersByTimeAsync(50));
    await button('Model: A');
    vi.useRealTimers();
  });

  it('and the shield beside it says who gets the words now', async () => {
    vi.spyOn(api, 'describeSettings').mockResolvedValue({ stored: {}, status: {} } as never);
    const models = has(row('Ollama', 'a', ['a'], { active: true, kind: 'ollama', base_url: 'http://127.0.0.1:11434/v1' }));
    render(<FluentProvider theme={webLightTheme}><PrivacyBadge /></FluentProvider>);
    expect(await screen.findByText('On device')).toBeTruthy();
    models.mockResolvedValue({ profiles: [row('Work', 'qwen', ['qwen'], { active: true })] } as never);
    act(() => modelChanged('Work'));
    await waitFor(() => expect(screen.queryByText('On device')).toBeNull());
  });
});
