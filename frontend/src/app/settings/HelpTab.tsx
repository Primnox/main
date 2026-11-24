import { useEffect, useState } from 'react';
import { Caption1, Title2 } from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { api, type GuideMeta } from '../../lib/crs';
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

  useEffect(() => {
    api
      .guides()
      .then((d) => setGuides([...(d.guides ?? [])].sort((a, b) => a.order - b.order)))
      .catch(() => setGuides([]));
  }, []);

  return (
    <>
      <Title2>Help</Title2>
      <Caption1 className={s.lead}>Guides that ship with Primnox, about how it behaves on this machine.</Caption1>
      {guides === null && <GooSpinner size="small" />}
      {guides?.length === 0 && <Caption1 className={s.sub}>No guides were found. They ship with the backend.</Caption1>}
      {guides?.map((g) => (
        <div key={g.slug}>
          <GuideInline slug={g.slug} label={g.title} />
          <Caption1 className={s.sub}>{g.summary}</Caption1>
        </div>
      ))}
    </>
  );
}
