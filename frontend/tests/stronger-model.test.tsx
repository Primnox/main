import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, expect, it, vi } from 'vitest';
import { StrongerModel } from '../src/app/code/StrongerModel';
import { emptyCode, foldCode } from '../src/app/code/codeFold';
import { api, type CrsEvent, type ModelProfiles } from '../src/lib/crs';

afterEach(() => vi.restoreAllMocks());

const show = async (...profiles: [name: string, active: boolean][]) => {
  const models = vi.spyOn(api, 'models').mockResolvedValue({ profiles: profiles.map(([name, active]) => ({ name, active, model: `${name}-1` })) } as unknown as ModelProfiles);
  const onChoose = vi.fn();
  render(<PrimnoxFluentProvider><StrongerModel onChoose={onChoose} /></PrimnoxFluentProvider>);
  await waitFor(() => expect(models).toHaveBeenCalled());
  return onChoose;
};

it('names the one other model, and asks nothing of it until it is pressed', async () => {
  const chosen = await show(['Fast', true], ['Careful', false]);
  const button = await screen.findByRole('button', { name: 'Try with Careful' });
  expect(chosen).not.toHaveBeenCalled();
  await userEvent.click(button);
  expect(chosen).toHaveBeenCalledWith('Careful');
});

it('lists them when there are more', async () => {
  const chosen = await show(['Fast', true], ['Careful', false], ['Local', false]);
  await userEvent.click(await screen.findByRole('button', { name: 'Try another model' }));
  await userEvent.click(await screen.findByRole('menuitem', { name: /Local/ }));
  expect(chosen).toHaveBeenCalledWith('Local');
});

it('offers nothing with no other model', async () => {
  await show(['Fast', true]);
  expect(screen.queryByRole('button')).toBeNull();
});

it('a notice keeps its code, which is what the offer hangs on', () => {
  const e = (kind: string, payload: object) => ({ kind, payload, conversation_id: 'c', turn_id: 't', sequence: 1 }) as unknown as CrsEvent;
  let s = foldCode(emptyCode(), e('turn.created', { user_message: { text: 'go' } }));
  s = foldCode(s, e('turn.notice', { code: 'check_failing', message: 'It still fails.' }));
  expect(s.turns[0]!.items).toContainEqual({ k: 'notice', text: 'It still fails.', code: 'check_failing' });
});
