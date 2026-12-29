import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { api } from '../src/lib/crs';
import { MODEL_CHANGED, ModelPicker } from '../src/app/ModelPicker';

const profiles = (active: string) => ({
  profiles: [
    { name: 'Antigravity', model: 'gemini-4-hydrogen-high', active: active === 'Antigravity' },
    { name: 'OpenRouter', model: 'deepseek/deepseek-v4.1-flash-1214', active: active === 'OpenRouter' },
  ],
});

async function choose(name: RegExp) {
  render(
    <FluentProvider theme={webLightTheme}>
      <ModelPicker />
    </FluentProvider>,
  );
  fireEvent.click(await screen.findByRole('button', { name: /Model:/ }));
  fireEvent.click(await screen.findByRole('menuitemradio', { name }));
}

describe('switching the model', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('says so, so what depends on the model can look again', async () => {
    vi.spyOn(api, 'models').mockResolvedValue(profiles('Antigravity') as never);
    vi.spyOn(api, 'activateModel').mockResolvedValue({} as never);
    const heard = vi.fn();
    window.addEventListener(MODEL_CHANGED, heard);
    await choose(/OpenRouter|DeepSeek/i);
    await waitFor(() => expect(heard).toHaveBeenCalledTimes(1));
    window.removeEventListener(MODEL_CHANGED, heard);
  });

  it('reads the list again when the switch fails, and says nothing changed', async () => {
    const models = vi.spyOn(api, 'models').mockResolvedValue(profiles('Antigravity') as never);
    vi.spyOn(api, 'activateModel').mockRejectedValue(new Error('offline'));
    const heard = vi.fn();
    window.addEventListener(MODEL_CHANGED, heard);
    await choose(/OpenRouter|DeepSeek/i);
    // As it appeared, as it was opened, and after the switch that failed.
    await waitFor(() => expect(models).toHaveBeenCalledTimes(3));
    expect(heard).not.toHaveBeenCalled();
    // The menu has closed by then: said nowhere, the next message simply went to the old model.
    expect(await screen.findByRole('dialog', { name: 'The model wasn’t changed' })).toBeTruthy();
    window.removeEventListener(MODEL_CHANGED, heard);
  });
});
