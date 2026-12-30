/* Library › Skills: the model drafts, the person decides. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, type Skill } from '../src/lib/crs';
import { SkillsView } from '../src/app/views/SkillsView';

const skill = (name: string, extra: Partial<Skill> = {}): Skill => ({ name, title: name, description: `about ${name}`, example: `try ${name}`, kind: 'primnox', everyday: false, on: true, ...extra });
const draft = { title: 'My captions', description: 'How I talk', triggers: ['caption for', 'insta caption'], example: 'Caption for my cat', body: 'Write three captions.' };
let list: Skill[];
const show = (onTry = vi.fn()) => {
  render(<PrimnoxFluentProvider><SkillsView onTry={onTry} /></PrimnoxFluentProvider>);
  return onTry;
};
const design = async (text = 'captions how I talk') => {
  fireEvent.change(await screen.findByLabelText('What should Primnox get good at?'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Design it' }));
};

beforeEach(() => {
  list = [skill('Trips', { everyday: true }), skill('PowerPoint')];
  vi.spyOn(api, 'skills').mockImplementation(async () => ({ all: list, skills: [], downloaded: [], collections: [] }));
  vi.spyOn(api, 'saveSkill').mockResolvedValue({ ...draft, name: 'my-captions' });
});
afterEach(() => vi.restoreAllMocks());

it('puts the skills for code in a group of their own', async () => {
  list = [skill('Trips', { everyday: true }), skill('PowerPoint'), skill('Tests first', { topic: 'code' })];
  show();
  const code = await screen.findByRole('region', { name: 'For code' });
  expect(within(code).getByText('Tests first')).toBeTruthy();
  expect(within(code).queryByText('Trips')).toBeNull();
});

describe('making one', () => {
  it('shows the draft, takes your changes, and keeps nothing before Save', async () => {
    vi.spyOn(api, 'designSkill').mockResolvedValue(draft);
    show();
    await design();
    fireEvent.change(await screen.findByLabelText('Skill name'), { target: { value: 'Captions' } });
    fireEvent.click(screen.getByRole('button', { name: 'Remove “insta caption”' }));
    expect(api.saveSkill).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Save skill' }));
    await waitFor(() => expect(api.saveSkill).toHaveBeenCalledWith({ ...draft, title: 'Captions', triggers: ['caption for'] }, undefined));
  });

  it('asks for a change with the draft as you left it', async () => {
    const call = vi.spyOn(api, 'designSkill').mockResolvedValue(draft);
    show();
    await design();
    fireEvent.change(await screen.findByLabelText('What Primnox will follow'), { target: { value: 'Write two.' } });
    fireEvent.change(screen.getByLabelText('Ask for a change'), { target: { value: 'funnier' } });
    fireEvent.click(screen.getByRole('button', { name: 'Change it' }));
    await waitFor(() => expect(call).toHaveBeenLastCalledWith('funnier', { ...draft, body: 'Write two.' }));
  });

  it('a draft you stopped waiting for does not appear', async () => {
    let finish: (d: typeof draft) => void = () => undefined;
    vi.spyOn(api, 'designSkill').mockReturnValue(new Promise((r) => { finish = r; }));
    show();
    await design();
    fireEvent.click(await screen.findByRole('button', { name: 'Stop' }));
    finish(draft);
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByLabelText('Skill name')).toBeNull();
    expect(screen.getByLabelText('What should Primnox get good at?')).toHaveValue('captions how I talk');
  });

  it('says what went wrong and keeps what you typed', async () => {
    vi.spyOn(api, 'designSkill').mockRejectedValue(new Error('Choose a model in Settings › Models first, then ask again.'));
    show();
    await design();
    expect(await screen.findByText(/Choose a model/)).toBeInTheDocument();
    expect(screen.getByLabelText('What should Primnox get good at?')).toHaveValue('captions how I talk');
  });
});

describe('the ones there are', () => {
  it('groups them, tries one, and only removes yours', async () => {
    list = [skill('Mine', { kind: 'yours' }), ...list];
    vi.spyOn(api, 'skill').mockImplementation(async (name) => ({ ...list.find((s) => s.name === name)!, triggers: ['a'], body: 'Do it well.', source: '' }));
    const onTry = show();
    expect(await screen.findByRole('region', { name: 'Yours' })).toHaveTextContent('Mine');
    expect(screen.getByRole('region', { name: 'Everyday' })).toHaveTextContent('Trips');
    fireEvent.click(screen.getByRole('button', { name: /^PowerPoint/ }));
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Try it' }));
    expect(onTry).toHaveBeenCalledWith('try PowerPoint');
  });

  it('a switch that fails goes back', async () => {
    vi.spyOn(api, 'skill').mockResolvedValue({ ...list[0], triggers: [], body: 'x', source: '' });
    vi.spyOn(api, 'switchSkill').mockRejectedValue(new Error('no'));
    show();
    fireEvent.click(await screen.findByRole('button', { name: /^Trips/ }));
    const sw = await screen.findByRole('switch');
    fireEvent.click(sw);
    await waitFor(() => expect(api.switchSkill).toHaveBeenCalledWith('Trips', false));
    await waitFor(() => expect(sw).toBeChecked());
  });
});

describe('the ones by other people', () => {
  const others = [
    skill('grill-me', { title: 'Grill me', kind: 'others', by: 'Matt Pocock', licence: 'MIT', example: 'Use the grill-me skill', description: 'Questions about a plan' }),
    skill('semgrep', { title: 'Semgrep', kind: 'others', by: 'Trail of Bits', licence: 'CC BY-SA 4.0', description: 'A security scan' }),
  ];

  it('are lines by author, closed until you look for one', async () => {
    list = [...list, ...others];
    show();
    const part = await screen.findByRole('region', { name: 'By other people' });
    expect(part).toHaveTextContent('2 skills, as their authors wrote them');
    expect([...part.querySelectorAll('details')].map((d) => [d.querySelector('summary')!.textContent, d.open])).toEqual([['Matt Pocock 1', false], ['Trail of Bits 1', false]]);
    fireEvent.change(within(part).getByLabelText('Find a skill by other people'), { target: { value: 'security' } });
    await waitFor(() => expect(part.querySelectorAll('details')).toHaveLength(1));
    expect(part.querySelector('details')!.open).toBe(true);
    fireEvent.change(within(part).getByLabelText('Find a skill by other people'), { target: { value: 'sourdough' } });
    expect(await within(part).findByText('None of them fits that.')).toBeInTheDocument();
  });

  it('say who wrote one, and can be tried and switched off but not removed', async () => {
    list = [...list, ...others];
    vi.spyOn(api, 'skill').mockResolvedValue({ ...others[1], triggers: ['semgrep'], body: 'Scan.', source: 'https://github.com/trailofbits/skills', scripts: 3 });
    show();
    fireEvent.click(await screen.findByText('Semgrep'));
    const box = await screen.findByRole('dialog');
    expect(box).toHaveTextContent('By Trail of Bits, under CC BY-SA 4.0. See it on GitHub. It has 3 scripts: in a Code session Primnox asks each time before it runs one.');
    expect(within(box).getByRole('switch')).toBeChecked();
    expect(within(box).queryByRole('button', { name: 'Remove' })).toBeNull();
    expect(within(box).getByRole('button', { name: 'Try it' })).toBeEnabled();
  });

  it('are not there on a server that has none', async () => {
    show();
    await screen.findByRole('region', { name: 'Everyday' });
    expect(screen.queryByRole('region', { name: 'By other people' })).toBeNull();
  });
});
