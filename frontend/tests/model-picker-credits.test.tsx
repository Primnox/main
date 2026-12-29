/* AI credits in the model picker under a message (app/ModelPicker.tsx). They were offered in Settings › Account alone,
 * so nobody with a model of their own came across them. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { configure, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { api } from '../src/lib/crs';
import { MODEL_CHANGED, ModelPicker } from '../src/app/ModelPicker';

/* In jsdom, which has no layout, Fluent can leave an open dialog aria-hidden when the machine is busy (as in bulkDelete.test.tsx):
   it was there, and not found, about once in three runs of the whole suite. */
configure({ defaultHidden: true });

const NAME = 'Primnox AI credits';
const own = (active = true) => ({ name: 'OpenRouter', model: 'some/model', active });
const saved = (active: boolean) => ({ name: NAME, model: 'deepseek/deepseek-v4.1-flash-1214', active });
const credits = (over: object = {}) => ({ has: true, paused_until: null, request: null, can_ask: false, in_use: false, ...over });
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

/** The backend: what credits it says there are, and its answers to "use them here", in turn. */
function serve(mine: object, uses: Response[] = []) {
  const asked: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: any, init?: RequestInit) => {
    if (!String(url).includes('/web/beta-credit')) return reply({ detail: 'nothing here' }, 404);
    if (init?.method !== 'POST') return reply(mine);
    asked.push(JSON.parse(String(init.body)));
    return uses.shift()!;
  }));
  return asked;
}
const open = async (onManage?: () => void) => {
  render(<FluentProvider theme={webLightTheme}><ModelPicker onManage={onManage} /></FluentProvider>);
  await userEvent.click(await screen.findByRole('button', { name: /Model:/ }));
};

describe('AI credits in the model picker', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('are one press for somebody who has them and a model of their own', async () => {
    const asked = serve(credits(), [reply(credits({ in_use: true }))]);
    const models = vi.spyOn(api, 'models').mockResolvedValue({ profiles: [own()] } as never);
    const activate = vi.spyOn(api, 'activateModel').mockResolvedValue({} as never);
    const heard = vi.fn();
    window.addEventListener(MODEL_CHANGED, heard);
    await open();
    models.mockResolvedValue({ profiles: [own(false), saved(true)] } as never);
    await userEvent.click(await screen.findByRole('menuitemradio', { name: new RegExp(NAME) }));
    expect(await screen.findByRole('button', { name: `Model: ${NAME}` })).toBeVisible();
    expect(asked).toEqual([{ replace: false }]);
    expect(activate).not.toHaveBeenCalled();
    expect(heard).toHaveBeenCalledTimes(1);
    window.removeEventListener(MODEL_CHANGED, heard);
  });

  it('are offered when there is no model at all', async () => {
    serve(credits());
    vi.spyOn(api, 'models').mockResolvedValue({ profiles: [] } as never);
    await open();
    expect(await screen.findByRole('menuitemradio', { name: new RegExp(NAME) })).toBeVisible();
  });

  it('are listed once when they are set up here', async () => {
    serve(credits({ in_use: true }));
    vi.spyOn(api, 'models').mockResolvedValue({ profiles: [own(false), saved(true)] } as never);
    await open();
    await waitFor(() => expect(screen.getAllByRole('menuitemradio', { name: new RegExp(NAME) })).toHaveLength(1));
  });

  it('on another PC are taken over only after a yes', async () => {
    const said = 'Your AI credits are set up on another PC, or were on this one before. Use them here instead, and any other PC stops.';
    const asked = serve(credits(), [reply({ detail: said }, 409), reply(credits({ in_use: true }))]);
    // Chosen already, and stopped working when the other PC took them: choosing them again has to do something.
    vi.spyOn(api, 'models').mockResolvedValue({ profiles: [own(false), saved(true)] } as never);
    await open();
    await userEvent.click(await screen.findByRole('menuitemradio', { name: new RegExp(NAME) }));
    const dialog = await screen.findByRole('dialog', { name: 'Use your AI credits here?' });
    expect(within(dialog).getByText(said)).toBeVisible();
    expect(asked).toEqual([{ replace: false }]);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Use them here' }));
    await waitFor(() => expect(asked).toEqual([{ replace: false }, { replace: true }]));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('that couldn’t be set up say why', async () => {
    serve(credits(), [reply({ detail: 'Primnox’s server sent no key. Try again in a minute.' }, 502)]);
    vi.spyOn(api, 'models').mockResolvedValue({ profiles: [own()] } as never);
    await open();
    await userEvent.click(await screen.findByRole('menuitemradio', { name: new RegExp(NAME) }));
    const dialog = await screen.findByRole('dialog', { name: 'Your AI credits couldn’t be used' });
    expect(within(dialog).getByText(/sent no key/)).toBeVisible();
    expect(within(dialog).queryByRole('button', { name: 'Use them here' })).toBeNull();
  });

  it('can be asked for by somebody without them, and are not listed as a model', async () => {
    serve(credits({ has: false, can_ask: true }));
    vi.spyOn(api, 'models').mockResolvedValue({ profiles: [own()] } as never);
    const manage = vi.fn();
    await open(manage);
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Ask for AI credits…' }));
    expect(manage).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('menuitemradio', { name: new RegExp(NAME) })).toBeNull();
  });
});
