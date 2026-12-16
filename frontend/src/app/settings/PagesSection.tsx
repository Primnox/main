import { useState } from 'react';
import { Switch } from '@fluentui/react-components';
import { fixesPages, setFixesPages } from '../../lib/autoFix';
import { Section } from './shared';

/* A page a reply has just made that breaks as it opens is sent back once (lib/autoFix.ts). */
export function PagesSection() {
  const [on, setOn] = useState(fixesPages);
  return (
    <Section
      title="Fix broken pages"
      lead="If a page Primnox just made breaks as it opens, it asks your model for one fix. You get five seconds to say no."
      control={
        <Switch
          checked={on}
          aria-label="Fix broken pages by itself"
          onChange={(_, d) => {
            setFixesPages(d.checked);
            setOn(d.checked);
          }}
        />
      }
    />
  );
}
