import { useEffect, useState } from 'react';
import { Switch, Text } from '@fluentui/react-components';
import { api, errorText } from '../../lib/crs';
import { Section, useSettingsStyles } from './shared';

const KEY = 'chat.smart_titles';

/* Whether a chat's model names it by itself (backend chat/titles.py, web/naming.ts). "Auto rename" in a chat's menu works either way. */
export function NamesSection() {
  const s = useSettingsStyles();
  const [on, setOn] = useState<boolean | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api.tunables()
      .then((d) => live && setOn(Number(d.tunables.find((t) => t.key === KEY)?.value ?? 1) === 1))
      .catch((e) => live && setFailed(errorText(e, 'Could not read this setting.')));
    return () => {
      live = false;
    };
  }, []);
  return (
    <Section
      title="Name chats automatically"
      lead="A chat gets a short name soon after it begins, and a new one if it turns to something else. A name you gave it stays. Off, it keeps the first words you wrote."
      control={
        <Switch
          checked={on ?? true}
          disabled={on === null}
          aria-label="Name chats automatically"
          onChange={(_, d) => {
            setOn(d.checked);
            setFailed(null);
            api.setTunables({ [KEY]: d.checked ? 1 : 0 }).catch((e) => {
              setOn(!d.checked);
              setFailed(errorText(e, 'Could not change that.'));
            });
          }}
        />
      }
    >
      {failed && <Text className={s.bad}>{failed}</Text>}
    </Section>
  );
}
