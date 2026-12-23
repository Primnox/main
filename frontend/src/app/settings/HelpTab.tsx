import { useCallback, useEffect, useState } from 'react';
import { Caption1, Title2 } from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { api, errorText, type GuideMeta } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { GuideInline } from './GuideInline';
import { useSettingsStyles } from './shared';

/* Every guide in one place.
 *
 * Each also sits beside the control it explains; this list is for the reader
 * who wants to go through them, and for finding one whose control they haven't
 * reached yet. Titles and order come from the backend's index.
 */
export function HelpTab() {
  const s = useSettingsStyles();
  const [guides, setGuides] = useState<GuideMeta[] | null>(null);

  const [unread, setUnread] = useState<string | null>(null);
  const load = useCallback(() => {
    api
      .guides()
      .then((d) => { setGuides([...(d.guides ?? [])].sort((a, b) => a.order - b.order)); setUnread(null); })
      .catch((e) => setUnread(errorText(e)));
  }, []);
  useEffect(load, [load]);

  return (
    <>
      <Title2>Help</Title2>
      <Caption1 className={s.lead}>Guides that ship with Primnox, about how it behaves on this machine.</Caption1>
      {unread && <CouldntLoad what="the guides" error={unread} retry={load} />}
      {guides === null && !unread && <GooSpinner size="small" />}
      {guides?.length === 0 && <Caption1 className={s.sub}>No guides were found. They ship with the backend.</Caption1>}
      {guides?.map((g) => (
        <GuideInline key={g.slug} slug={g.slug} label={g.title} summary={g.summary} />
      ))}
    </>
  );
}
