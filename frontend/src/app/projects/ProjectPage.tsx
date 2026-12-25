/* A project, open, in Poured and Liquid: its tile become the head of the page, and its chats under it. */
import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Button } from '@fluentui/react-components';
import { PnxAdd, PnxArrowLeft } from '@primnox/ui';
import { INK, knownColour } from '../desk/colours';
import { seedOf, TileSkin } from '../liquid/Skin';
import { shownTitle } from '../RecentsPanel';
import { ago } from '../../lib/ago';
import { useMinute } from '../../lib/useMinute';
import { Marks, ProjectArt } from './ProjectArt';
import { drawingFor, lengthOf, lineOf, widest, type Project } from './project';
import type { useChatDrop } from './useChatDrop';

/** A project can have hundreds: drawn a part at a time, as the sidebar's are. */
const PAGE = 50;

export function ProjectPage({ project: p, colour, menu, onDrop, onBack, onOpenConversation, onNewChat }: {
  project: Project;
  colour: string;
  menu: ReactNode;
  onDrop: ReturnType<typeof useChatDrop>;
  /** `head` is what goes back to being a tile. */
  onBack: (head: HTMLElement | null) => void;
  onOpenConversation: (id: string) => void;
  onNewChat?: (folderId: string) => void;
}) {
  const now = useMinute();
  const [shown, setShown] = useState(PAGE);
  const head = useRef<HTMLDivElement>(null);
  const name = useRef<HTMLHeadingElement>(null);
  // What was pressed is gone: whoever is listening hears where they are, and Tab goes on from here.
  useLayoutEffect(() => name.current?.focus({ preventScroll: true }), []);
  const older = p.chats.length - shown;
  return (
    <div className="pnx-project-page">
      <Button className="pnx-project-back" appearance="subtle" icon={<PnxArrowLeft />} onClick={() => onBack(head.current)}>All projects</Button>
      <div ref={head} className="pnx-project-head" data-name={lengthOf(p.name)} style={{ backgroundColor: colour, color: INK, '--pnx-thing': colour, '--ems': widest(p.name) } as CSSProperties} {...onDrop(p.id)}>
        <TileSkin colour={colour} seed={seedOf(p.id)} />
        <div className="pnx-project-words">
          <h1 ref={name} tabIndex={-1} dir="auto">{p.name}</h1>
          <p>{lineOf(p, now)}</p>
          <Marks project={p} />
          {onNewChat && <Button className="pnx-project-new" icon={<PnxAdd />} onClick={() => onNewChat(p.id)}>New chat in this project</Button>}
        </div>
        <ProjectArt id={p.id} drawn={drawingFor(p)} colour={colour} />
        <div className="pnx-project-menu">{menu}</div>
      </div>
      {p.chats.length === 0 ? (
        <div className="pnx-project-none">
          <h2>Nothing in this project yet</h2>
          <p>To bring in a chat you already have, open its menu in the sidebar and choose Move to project.</p>
        </div>
      ) : (
        <ul className="pnx-project-chats" aria-label="Chats in this project">
          {p.chats.slice(0, shown).map((c) => (
            <li key={c.id}>
              <button type="button" onClick={() => onOpenConversation(c.id)}>
                <i className="pnx-mini-tile" aria-hidden="true" style={knownColour(c.id) ? { backgroundColor: knownColour(c.id) } : undefined} />
                <b dir="auto">{shownTitle(c.title)}</b>
                <small>{ago(c.updated_at, now)}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
      {older > 0 && <Button className="pnx-wall-all" onClick={() => setShown((n) => n + PAGE * 4)}>Show older chats ({older.toLocaleString()})</Button>}
    </div>
  );
}
