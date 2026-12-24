/* Projects in Poured and Liquid: a wall of tiles, each in its project's own colour, the one used last the largest.
 *
 * As drawn for the owner on 2026-12-23. A wall of sixty would be a wall of paint, so the newest are tiles and the rest
 * are listed under them, smaller, with their colour beside them: nothing is left out, and nothing takes long to draw. */
import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Button } from '@fluentui/react-components';
import { INK } from '../desk/colours';
import { seedOf, TileSkin } from '../liquid/Skin';
import { useMinute } from '../../lib/useMinute';
import { Marks, ProjectArt } from './ProjectArt';
import { drawingFor, lengthOf, lineOf, marksOf, plan, TILES, widest, type Project } from './project';
import type { useChatDrop } from './useChatDrop';

/** Listed under the tiles before the rest are asked for. */
const LISTED = 24;
const said = (p: Project, now: number) => [p.name, lineOf(p, now), ...marksOf(p)].join(', ');

export function ProjectWall({ projects, colours, menu, onDrop, onOpen, back }: {
  projects: readonly Project[];
  colours: ReadonlyMap<string, string>;
  menu: (p: Project) => ReactNode;
  onDrop: ReturnType<typeof useChatDrop>;
  /** `tile` is what grows into the project. */
  onOpen: (id: string, tile: HTMLElement) => void;
  /** The project just left, whose tile is gone back to. */
  back: string | null;
}) {
  const now = useMinute();
  const ref = useRef<HTMLDivElement>(null);
  // Asked once, as the wall appears: coming back to it, the tiles are there already.
  const [from] = useState(back);
  const rest = projects.slice(TILES);
  const [all, setAll] = useState(() => rest.slice(LISTED).some((p) => p.id === back));
  const places = plan(Math.min(projects.length, TILES));
  useLayoutEffect(() => {
    if (from) [...(ref.current?.querySelectorAll<HTMLElement>('button[data-thing]') ?? [])].find((b) => b.dataset.thing === from)?.focus();
  }, [from]);
  const open = (p: Project) => ({ 'data-thing': p.id, 'aria-label': said(p, now), title: p.name.length > 40 ? p.name : undefined, onClick: (e: { currentTarget: HTMLElement }) => onOpen(p.id, e.currentTarget) });
  return (
    <div ref={ref} className="pnx-wall-room" data-back={from ? '' : undefined}>
      <ul className="pnx-wall" aria-label="Your projects" data-n={Math.min(projects.length, TILES)}>
        {projects.slice(0, TILES).map((p, i) => {
          const colour = colours.get(p.id)!;
          return (
            <li key={p.id} className="pnx-wall-slot" data-first={i === 0 ? '' : undefined} data-top={i < 6 && places.length < 7 ? '' : i < 5 ? '' : undefined} style={{ '--span': places[i].span, '--rows': places[i].rows, animationDelay: `${Math.min(i, 8) * 45}ms` } as CSSProperties} {...onDrop(p.id)}>
              <button type="button" className="pnx-tile pnx-wall-tile" data-name={lengthOf(p.name)} style={{ backgroundColor: colour, color: INK, '--pnx-thing': colour, '--ems': widest(p.name) } as CSSProperties} {...open(p)}>
                <TileSkin colour={colour} seed={seedOf(p.id)} stirs />
                <span className="pnx-wall-name" dir="auto">{p.name}</span>
                <span className="pnx-wall-line">{lineOf(p, now)}</span>
                <Marks project={p} />
                <ProjectArt id={p.id} drawn={drawingFor(p)} colour={colour} />
              </button>
              <div className="pnx-project-menu">{menu(p)}</div>
            </li>
          );
        })}
      </ul>
      {rest.length > 0 && (
        <>
          <h2 className="pnx-wall-more" id="pnx-wall-earlier">Earlier</h2>
          <ul className="pnx-wall-rest" aria-labelledby="pnx-wall-earlier">
            {(all ? rest : rest.slice(0, LISTED)).map((p) => (
              <li key={p.id} {...onDrop(p.id)}>
                <button type="button" {...open(p)}>
                  <i className="pnx-mini-tile" aria-hidden="true" style={{ backgroundColor: colours.get(p.id) }} />
                  <span>
                    <b dir="auto">{p.name}</b>
                    <small>{[lineOf(p, now), ...marksOf(p)].join(' · ')}</small>
                  </span>
                </button>
                <div className="pnx-project-menu">{menu(p)}</div>
              </li>
            ))}
          </ul>
          {!all && rest.length > LISTED && (
            <Button className="pnx-wall-all" onClick={() => setAll(true)}>
              Show {rest.length - LISTED} more {rest.length - LISTED === 1 ? 'project' : 'projects'}
            </Button>
          )}
        </>
      )}
    </div>
  );
}

/** Where the tiles will be, while they are fetched. */
export function WallComing() {
  return (
    <div className="pnx-wall-room" role="status" aria-label="Loading your projects">
      <ul className="pnx-wall" aria-hidden="true" data-n="5">
        {plan(5).map((p, i) => <li key={i} className="pnx-wall-slot pnx-wall-coming" data-top="" data-first={i === 0 ? '' : undefined} style={{ '--span': p.span, '--rows': p.rows } as CSSProperties} />)}
      </ul>
    </div>
  );
}
