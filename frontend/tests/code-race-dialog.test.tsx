import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { RaceDialog } from '../src/app/code/RaceDialog';
import { api } from '../src/lib/crs';

describe('the race dialog', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('says it could not read the models, instead of asking for two to be set up', async () => {
    vi.spyOn(api, 'models').mockRejectedValue(new Error('offline'));
    vi.spyOn(api, 'codeRaces').mockResolvedValue({ races: [] } as never);
    render(
      <FluentProvider theme={webLightTheme}>
        <RaceDialog open folder="C:/p" onClose={() => undefined} onOpenSession={() => undefined} />
      </FluentProvider>,
    );
    expect(await screen.findByText(/Could not read your models/)).toBeTruthy();
    expect(screen.queryByText(/needs at least two models/)).toBeNull();
  });
});
