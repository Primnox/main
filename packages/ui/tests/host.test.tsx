/* The host contract.
 *
 * This is the seam the extraction rests on: two apps with entirely different
 * backends render the same components, and the only thing keeping a component
 * from importing one app's client is that every capability it needs is named
 * on `UiHost`. So the contract is tested as a contract — every method present,
 * every default harmless, and the provider's host actually reaching a
 * component — rather than by rendering something and hoping.
 */
import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { HostContext, noopHost, useHost, type UiHost } from '../src/host';
import { makeHost } from './fixtures';

/* Named by hand rather than derived from the value under test. `Object.keys(
   noopHost)` would pass no matter what noopHost contained, which is the one
   thing this test exists to check. */
const METHODS: (keyof UiHost)[] = [
  'retry',
  'resolvePermission',
  'workspace',
  'revert',
  'preview',
  'assetVersions',
  'revertAsset',
];

describe('noopHost', () => {
  it('implements every method named on UiHost', () => {
    for (const name of METHODS) {
      expect(typeof noopHost[name], `noopHost.${name}`).toBe('function');
    }
  });

  it('declares an empty apiBase rather than omitting it', () => {
    expect(noopHost.apiBase).toBe('');
  });

  it.each(METHODS)('noopHost.%s resolves without throwing', async name => {
    await expect((noopHost[name] as (...a: any[]) => Promise<unknown>)('id', 1)).resolves.not.toThrow();
  });

  it('returns an empty, non-restorable lineage from assetVersions', async () => {
    /* Shape matters as much as emptiness: AssetVersions reads `.versions` and
       gates its Restore control on `retention === 'keep'`. A host with no
       backend must not offer a control that cannot work. */
    const versions = await noopHost.assetVersions('a1');
    expect(versions.versions).toEqual([]);
    expect(versions.head).toBe('');
    expect(versions.retention).toBe('history');
  });
});

function HostProbe() {
  const host = useHost();
  return (
    <div>
      <span data-testid="base">{host.apiBase || '(none)'}</span>
      <button onClick={() => host.retry('turn-42')}>retry</button>
    </div>
  );
}

describe('useHost', () => {
  it('falls back to noopHost outside a provider', () => {
    render(<HostProbe />);
    expect(screen.getByTestId('base')).toHaveTextContent('(none)');
  });

  it('returns the provided host inside a provider', () => {
    const host = makeHost({ apiBase: 'https://coordination.example' });
    render(
      <HostContext.Provider value={host}>
        <HostProbe />
      </HostContext.Provider>,
    );
    expect(screen.getByTestId('base')).toHaveTextContent('https://coordination.example');
  });

  it('a component calls the host method the provider supplied, not the default', async () => {
    const host = makeHost();
    const fallback = vi.spyOn(noopHost, 'retry');
    render(
      <HostContext.Provider value={host}>
        <HostProbe />
      </HostContext.Provider>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'retry' }));

    expect(host.retry).toHaveBeenCalledTimes(1);
    expect(host.retry).toHaveBeenCalledWith('turn-42');
    expect(fallback).not.toHaveBeenCalled();
  });

  it('pressing a host-backed control with no provider does not throw', async () => {
    render(<HostProbe />);
    await expect(
      userEvent.click(screen.getByRole('button', { name: 'retry' })),
    ).resolves.not.toThrow();
  });
});
