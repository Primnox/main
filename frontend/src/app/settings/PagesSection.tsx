import { useState } from 'react';
import { Switch } from '@fluentui/react-components';
import { fixesPages, setFixesPages } from '../../lib/autoFix';
import { Section } from './shared';

/* A page a reply has just made that breaks as it opens, or whose Start starts nothing, is sent back once
 * (lib/autoFix.ts, packages/ui StartCheck). */
export function PagesSection() {
  const [on, setOn] = useState(fixesPages);
  return (
    <Section
      title="Fix broken pages"
      lead="If a page Primnox just made breaks as it opens, or its Start button starts nothing, it asks your model for one fix. You have five seconds to cancel."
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
