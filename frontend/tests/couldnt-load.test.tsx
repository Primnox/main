/* While the service is down a screen says it couldn't load. Several showed their empty state, or an endless
 * spinner, and your instructions opened as an empty box whose Save would have replaced them. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { SERVICE_DOWN, api } from '../src/lib/crs';
import { InstructionsSection } from '../src/app/settings/InstructionsSection';
import { TuningTab } from '../src/app/settings/TuningTab';
import { HelpTab } from '../src/app/settings/HelpTab';
import { AdvancedTab } from '../src/app/settings/AdvancedTab';
import { BenchmarkTab } from '../src/app/settings/BenchmarkTab';
import { IntegrationsTab } from '../src/app/settings/IntegrationsTab';
import { DevicesSection } from '../src/app/settings/DevicesSection';
import { ProvidersSection } from '../src/app/settings/ProvidersSection';
import { NotesView } from '../src/app/views/NotesView';
import { LibraryView } from '../src/app/views/LibraryView';
import { CalendarView } from '../src/app/views/CalendarView';
import { StudyView } from '../src/app/views/StudyView';
import { MemoryView } from '../src/app/views/MemoryView';
import { SkillsView } from '../src/app/views/SkillsView';

const no = () => undefined;
const show = (node: React.ReactNode) => render(<PrimnoxFluentProvider>{node}</PrimnoxFluentProvider>);
const down = () => vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));

beforeEach(down);
afterEach(() => vi.unstubAllGlobals());

const SCREENS: [string, React.ReactNode, string][] = [
  ['instructions', <InstructionsSection />, 'your instructions'],
  ['tuning', <TuningTab />, 'the numbers'],
  ['help', <HelpTab />, 'the guides'],
  ['advanced', <AdvancedTab />, 'these settings'],
  ['benchmark', <BenchmarkTab />, 'the benchmark'],
  ['integrations', <IntegrationsTab />, 'integrations'],
  ['devices', <DevicesSection />, 'your devices'],
  ['providers', <ProvidersSection refreshKey={0} onChanged={no} />, 'your providers'],
  ['notes', <NotesView selectedId={null} onSelect={no} />, 'your notes'],
  ['files', <LibraryView />, 'your files'],
  ['calendar', <CalendarView onConnectGoogle={no} />, 'your calendar'],
  ['lessons', <StudyView />, 'your lessons'],
  ['memory', <MemoryView />, 'what Primnox remembers'],
  ['skills', <SkillsView />, 'your skills'],
];

describe('with the service down', () => {
  it.each(SCREENS)('%s says it could not load, in words, and offers to try again', async (_, node, what) => {
    const { container } = show(node);
    expect(await screen.findByText(`Couldn't load ${what}. ${SERVICE_DOWN}`)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
    expect(container.textContent).not.toMatch(/Failed to fetch|Nothing written yet|No files yet|No guides were found|Nothing scheduled|Add a course|Nothing configured|Nothing remembered|0 kept/);
    const before = vi.mocked(fetch).mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.length).toBeGreaterThan(before));
  });

  it('keeps the instructions box shut until what is in it is known', async () => {
    show(<InstructionsSection />);
    await screen.findByText(/Couldn't load your instructions/);
    expect(screen.getByRole('textbox')).toBeDisabled();
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ stored: { 'chat.instructions': 'Be brief.' } }), { status: 200 })));
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(screen.getByRole('textbox')).toHaveValue('Be brief.'));
    expect(screen.getByRole('textbox')).toBeEnabled();
    expect(screen.queryByText(/Couldn't load/)).toBeNull();
  });

  it('every request says so itself, and is still a TypeError', async () => {
    await expect(api.tools()).rejects.toThrow(SERVICE_DOWN);
    await expect(api.tools()).rejects.toBeInstanceOf(TypeError);
  });

  it('an answer with no words of its own gets some', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('<html>', { status: 502, statusText: 'Bad Gateway' })));
    await expect(api.tools()).rejects.toThrow(/background service had a problem/);
  });
});
