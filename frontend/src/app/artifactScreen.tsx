import { Suspense, type ComponentProps } from 'react';
import { screen } from '../lib/screen';

/* The panel a document opens in, with its four editors: 700 KB that every chat waited for before a document was
 * opened in it. App fetches it once nothing else is going on. Its own Suspense: without one, opening a document
 * before then would blank the whole chat. */
const Panel = screen(() => import('./ArtifactPanel').then((m) => m.ArtifactPanel));

export const ArtifactPanel = Object.assign(
  (props: ComponentProps<typeof Panel>) => (
    <Suspense fallback={null}>
      <Panel {...props} />
    </Suspense>
  ),
  { preload: Panel.preload },
);
