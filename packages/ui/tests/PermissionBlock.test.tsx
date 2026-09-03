/* PermissionBlock: the one component where getting it wrong means something
   ran that the user did not agree to, or a record that misrepresents who
   agreed. Both halves of that are asserted here — the argument that goes to
   the host, and what a settled request says about itself afterwards. */
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PermissionBlock, RESOLUTION_COPY } from '../src/components/PermissionBlock';
import { HostContext } from '../src/host';
import { makeHost, makePermission, type MockHost } from './fixtures';

function renderBlock(p = makePermission(), host: MockHost = makeHost()) {
  render(
    <HostContext.Provider value={host}>
      <PermissionBlock p={p} />
    </HostContext.Provider>,
  );
  return host;
}

describe('PermissionBlock — an open request', () => {
  it('shows the prompt, the detail and one button per option', () => {
    renderBlock();
    expect(screen.getByText('Permission needed')).toBeInTheDocument();
    expect(screen.getByText('Run `pytest -q` inside the sandbox.')).toBeInTheDocument();
    expect(screen.getAllByRole('button')).toHaveLength(3);
  });

  it('calls resolvePermission with the request id and the chosen option id', async () => {
    const host = renderBlock();
    await userEvent.click(screen.getByRole('button', { name: 'Allow once' }));
    expect(host.resolvePermission).toHaveBeenCalledTimes(1);
    expect(host.resolvePermission).toHaveBeenCalledWith('p1', 'allow_once');
  });

  it('sends the option id, not its label', async () => {
    /* The label is prose and will be rewritten; the id is the protocol value.
       Sending the label would deny a request the user approved. */
    const host = renderBlock();
    await userEvent.click(screen.getByRole('button', { name: 'Decline' }));
    expect(host.resolvePermission).toHaveBeenCalledTimes(1);
    expect(host.resolvePermission).toHaveBeenCalledWith('p1', 'deny');
  });

  it('resolves against the request that was pressed, not the first one rendered', async () => {
    const host = makeHost();
    render(
      <HostContext.Provider value={host}>
        <PermissionBlock p={makePermission({ id: 'first', detail: 'first request' })} />
        <PermissionBlock
          p={makePermission({
            id: 'second',
            detail: 'second request',
            options: [{ id: 'allow_once', label: 'Allow the second' }],
          })}
        />
      </HostContext.Provider>,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Allow the second' }));
    expect(host.resolvePermission).toHaveBeenCalledTimes(1);
    expect(host.resolvePermission).toHaveBeenCalledWith('second', 'allow_once');
  });

  it('does not resolve anything until an option is pressed', () => {
    const host = renderBlock();
    expect(host.resolvePermission).not.toHaveBeenCalled();
  });

  it('renders an open request with no options without offering a choice', () => {
    /* A request the backend sent with an empty option list must not silently
       render a dead prompt with no way out — it still states what is needed. */
    renderBlock(makePermission({ options: [] }));
    expect(screen.getByText('Permission needed')).toBeInTheDocument();
    expect(screen.queryAllByRole('button')).toHaveLength(0);
  });
});

describe('PermissionBlock — a settled request', () => {
  it('renders a resolved request as a record, with no buttons to press', () => {
    renderBlock(makePermission({ resolved: 'allow_once' }));
    expect(screen.queryByText('Permission needed')).not.toBeInTheDocument();
    expect(screen.queryAllByRole('button')).toHaveLength(0);
  });

  it('names the action on the settled record', () => {
    renderBlock(makePermission({ resolved: 'allow_once' }));
    expect(screen.getByText('shell.run')).toBeInTheDocument();
  });

  it.each(Object.entries(RESOLUTION_COPY))(
    'reads back %s as its own wording',
    (resolution, copy) => {
      renderBlock(makePermission({ resolved: resolution }));
      expect(screen.getByText(copy)).toBeInTheDocument();
    },
  );

  it('does not let a hand-given approval read back as an automatic one', () => {
    /* The distinction the component exists to preserve: a record, not a
       reassurance. */
    renderBlock(makePermission({ resolved: 'allow_once' }));
    expect(screen.getByText(RESOLUTION_COPY.allow_once)).toBeInTheDocument();
    expect(screen.queryByText('approved automatically')).not.toBeInTheDocument();
  });

  it('falls back to the raw resolution string for a value it has no copy for', () => {
    renderBlock(makePermission({ resolved: 'allow_forever' }));
    expect(screen.getByText('allow_forever')).toBeInTheDocument();
  });

  it('shows an auto-approved request rather than hiding it', () => {
    /* Auto-approval is exactly the case the user was not interrupted for, so
       the afterwards record is the only chance to see what ran. */
    renderBlock(makePermission({ auto: true, resolved: null }));
    expect(screen.getByText('shell.run')).toBeInTheDocument();
    expect(screen.getByText('approved automatically')).toBeInTheDocument();
    expect(screen.queryAllByRole('button')).toHaveLength(0);
  });

  it('prefers the recorded resolution over the auto flag when both are set', () => {
    renderBlock(makePermission({ auto: true, resolved: 'deny' }));
    expect(screen.getByText(RESOLUTION_COPY.deny)).toBeInTheDocument();
  });
});
