/* What paid models cost today and the most they may (backend models/spend.py), and the button
 * that goes past it for today. On 2026-12-17 $0.30 went and nothing in the app said on what. */
import { useEffect, useState } from 'react';
import { Button, Caption1, Input, MessageBar, MessageBarBody, Switch } from '@fluentui/react-components';
import { api, friendlyError, type Spend } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { Section } from './shared';

const dollars = (n: number) => `$${n > 0 && n < 0.1 ? n.toFixed(3) : n.toFixed(2)}`;

/** Only shown where a reply was refused for it, so it costs no request elsewhere. */
export function AllowMore({ onAllowed }: { onAllowed: () => void }) {
  const [more, setMore] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.spend().then((s) => setMore(s.limit), () => undefined);
  }, []);
  return (
    <Button
      size="small"
      disabled={busy}
      onClick={() => {
        setBusy(true);
        void api.allowMoreSpend().then(onAllowed, () => setBusy(false));
      }}
    >
      {more ? `Allow ${dollars(more)} more today` : 'Allow more today'}
    </Button>
  );
}

export function SpendSection() {
  const [now, setNow] = useState<Spend | null>(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState<string | null>(null);
  const show = (s: Spend) => {
    setNow(s);
    setDraft(s.limit ? String(s.limit) : '');
    setError(null);
  };
  useEffect(() => {
    api.spend().then(show, () => undefined);
  }, []);
  if (!now) return null;
  const change = (to: { limit?: number; strong?: boolean }) => api.changeSpend(to).then(show, (e) => setError(friendlyError(e, 'That could not be saved. Try again.')));
  const keep = () => {
    const typed = draft.trim().replace(/^\$/, '').replace(',', '.');
    const limit = typed ? Number(typed) : 0;
    if (Number.isNaN(limit)) setError('Give the limit as a number, like 0.25. Leave it empty for no limit.');
    else if (limit !== now.limit) void change({ limit });
  };
  return (
    <>
      <Section
        title="Daily limit"
        lead={
          <>
            Spent today: <b>{dollars(now.spent)}</b>
            {now.allowed > 0 ? ` of ${dollars(now.allowed)}` : ''}, in {now.requests} {now.requests === 1 ? 'request' : 'requests'}. At the limit Primnox stops and asks you. Empty means no limit. {IS_WEB ? 'This is for your own keys: beta credit has limits of its own.' : 'Models on this computer are free and never stopped.'}
            {now.unpriced > 0 && ` ${now.unpriced} of today’s requests came with no price from the provider, so they are not in this.`}
          </>
        }
        control={
          <Input
            value={draft}
            onChange={(_, d) => setDraft(d.value)}
            onBlur={keep}
            onKeyDown={(e) => e.key === 'Enter' && keep()}
            contentBefore="$"
            contentAfter={<Caption1 style={{ whiteSpace: 'nowrap' }}>a day</Caption1>}
            inputMode="decimal"
            placeholder="No limit"
            aria-label="Daily limit in dollars"
            style={{ width: 170 }}
          />
        }
      >
        {error && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{error}</MessageBarBody>
          </MessageBar>
        )}
      </Section>
      {!IS_WEB && <Section
        title="Stronger model for hard questions"
        lead="When the model is Jev, let it give hard questions to a model that costs about ten times more. Off, every question goes to the cheap one."
        control={<Switch checked={now.strong} onChange={(_, d) => void change({ strong: d.checked })} aria-label="Stronger model for hard questions" />}
      />}
    </>
  );
}
