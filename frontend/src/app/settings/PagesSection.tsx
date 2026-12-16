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
      lead="When a page Primnox has just made breaks as it opens, it asks for one fix by itself, after five seconds in which you can say no. The fix is a message like any other, so it uses your model."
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
