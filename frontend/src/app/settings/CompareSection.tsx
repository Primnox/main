import { useEffect, useState } from 'react';
import {
  Caption1,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { CheckmarkRegular, SubtractRegular } from '@fluentui/react-icons';
import { api, type Capability } from '../../lib/crs';
import { Section, useSettingsStyles } from './shared';

function Tri({ value }: { value: 'native' | 'emulated' | 'none' | boolean }) {
  const s = useSettingsStyles();
  if (value === 'native' || value === true) return <CheckmarkRegular className={s.ok} aria-label="yes" />;
  if (value === 'emulated') return <Caption1 className={s.sub}>emulated</Caption1>;
  return <SubtractRegular className={s.sub} aria-label="no" />;
}

const fmtWindow = (n: number) =>
  n >= 1_000_000 ? `${(n / 1_000_000).toFixed(n % 1_000_000 ? 1 : 0)}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n);

/* Which of my providers should I send this to?
 *
 * Facts from the capability registry the gateway reads before every call,
 * plus the one number measured here — observed time to first token, always
 * with its call count, so one lucky request doesn't read as a track record.
 * No quality stars: Primnox hasn't run a benchmark, so it doesn't publish
 * one. A table, because comparing means scanning one attribute down a column.
 */
export function CompareSection({ refreshKey }: { refreshKey: number }) {
  const s = useSettingsStyles();
  const [rows, setRows] = useState<Capability[] | null>(null);

  useEffect(() => {
    api
      .capabilities()
      .then((r) => setRows(r.providers))
      .catch(() => setRows([]));
  }, [refreshKey]);

  return (
    <Section
      title="Compare"
      lead="What each provider can do, from the registry the gateway consults. The only measured column is first-token time."
    >
      {rows === null ? (
        <GooSpinner size="tiny" />
      ) : rows.length === 0 ? (
        <Caption1 className={s.sub}>Add a provider and this fills in.</Caption1>
      ) : (
        <div className={s.tableWrap}>
          <Table size="small" aria-label="Provider capabilities">
            <TableHeader>
              <TableRow>
                {['Provider', 'Model', 'Context', 'Tools', 'Vision', 'JSON', 'On device', 'First token'].map((h) => (
                  <TableHeaderCell key={h}>{h}</TableHeaderCell>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.name}>
                  <TableCell>{r.name}</TableCell>
                  <TableCell>
                    <span className={s.mono}>{r.model}</span>
                  </TableCell>
                  <TableCell>{fmtWindow(r.context_window)}</TableCell>
                  <TableCell>
                    <Tri value={r.tool_calling} />
                  </TableCell>
                  <TableCell>
                    <Tri value={r.vision} />
                  </TableCell>
                  <TableCell>
                    <Tri value={r.json_mode} />
                  </TableCell>
                  <TableCell>
                    <Tri value={r.local} />
                  </TableCell>
                  <TableCell>
                    {r.latency_ms == null ? (
                      <Caption1 className={s.sub}>not measured</Caption1>
                    ) : (
                      `${Math.round(r.latency_ms)} ms · ${r.calls} call${r.calls === 1 ? '' : 's'}`
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </Section>
  );
}
