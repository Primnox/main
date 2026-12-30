import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { SkillsSection } from '../src/app/settings/SkillsSection';
import { api } from '../src/lib/crs';

describe('Skills on the Tools page', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('shows the full text before adding, and lists what you added with Remove', async () => {
    const skills = vi
      .spyOn(api, 'skills')
      .mockResolvedValueOnce({ skills: [{ name: 'pptx', description: 'decks' }], downloaded: [], collections: ['acme/skills'] })
      .mockResolvedValue({
        skills: [{ name: 'pptx', description: 'decks' }],
        downloaded: [{ name: 'status-updates', description: 'Weekly updates', source: 'https://raw.githubusercontent.com/acme/skills/main/s/SKILL.md', installed: '2026-12-08', chars: 40 }],
        collections: ['acme/skills'],
      });
    vi.spyOn(api, 'searchSkills').mockResolvedValue({
      results: [{ name: 'status-updates', description: 'Weekly updates', url: 'u1', source: 'acme/skills', files: 1, chars: 40 }],
      skipped: 2,
      refused: [{ name: 'gif-maker', source: 'acme/skills', why: ['a packed file, which nobody can read before adding it'] }],
      errors: [],
    });
    vi.spyOn(api, 'previewSkill').mockResolvedValue({ name: 'status-updates', description: 'Weekly updates', body: 'Keep it short.', source: 'acme/skills', url: 'u1', files: ['a.md', 'scripts/sum.py'], scripts: [{ name: 'scripts/sum.py', text: 'print(1 + 1)' }] });
    const install = vi.spyOn(api, 'installSkill').mockResolvedValue({ name: 'status-updates', files: 0, source: 'acme/skills' });
    const remove = vi.spyOn(api, 'removeSkill').mockResolvedValue({ ok: true });
    render(
      <FluentProvider theme={webLightTheme}>
        <SkillsSection />
      </FluentProvider>,
    );
    expect(await screen.findByText('pptx')).toBeInTheDocument();
    fireEvent.change(screen.getByRole('searchbox', { name: 'Find a skill' }), { target: { value: 'status' } });
    fireEvent.click(screen.getByRole('button', { name: 'Find' }));
    expect(await screen.findByText(/gif-maker \(needs a packed file.*and others/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Look at it' }));
    // The scripts are read before the yes as well.
    expect(await screen.findByLabelText('The text of status-updates')).toHaveTextContent(/Keep it short\..*scripts\/sum\.py.*print\(1 \+ 1\)/);
    expect(screen.getByText(/1 more file comes with it\. It brings 1 script, shown below\./)).toBeInTheDocument();
    expect(install).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Add skill' }));
    await vi.waitFor(() => expect(install).toHaveBeenCalledWith('u1'));
    fireEvent.click(await screen.findByRole('button', { name: 'Remove status-updates' }));
    await vi.waitFor(() => expect(remove).toHaveBeenCalledWith('status-updates'));
    expect(skills).toHaveBeenCalled();
  });
});
