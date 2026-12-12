import { useRef, useState } from 'react';
import { Check, ChevronDown, Loader2, SlidersHorizontal } from '../lib/icons';
import { RowMenu } from './RowMenu';

/* One saved provider, as much as this picker needs of it. Mirrors what
   `GET /models` returns for each row in `model_profiles.describe()` — this
   type is deliberately a narrow slice of that, not a re-export of it, so the
   picker does not pull in fields (keys, discovery state) it has no business
   touching. */
export type ModelProfileSummary = {
  name: string;
  model: string;
  active: boolean;
};

/* The composer's "which model am I talking to" readout, made into a picker.
 *
 * BE HONEST ABOUT WHAT THIS IS. Switching a row here still changes the model
 * for every turn, in every conversation, starting now — it is the exact same
 * global switch `POST /models/{name}/activate` makes from Settings → Provider,
 * just reachable without leaving the draft. It is NOT a per-message override:
 * nothing between `create_turn` and `gateway.stream_completion` carries a
 * model parameter, and the model actually used is process-global state
 * (`os.environ`, written by `model_profiles.activate()`), not scoped to a
 * conversation or a turn. See `.primnox/construction/open-questions.md` for
 * the full trace and what a real per-turn override would need — that is
 * bigger than this component and was deliberately left unbuilt.
 *
 * So the two things this picker must never do: claim "for this message" in
 * its copy, and hide which profile is currently live. The subtitle inside the
 * menu and the checkmark on the active row are both load-bearing for that,
 * not decoration.
 */
export function ModelSwitcher({
  label, profiles, busy, onSelect, onManage,
}: {
  /** What the trigger shows right now — e.g. "llama3.1 · local", or
      "connecting…" before the first health read lands. */
  label: string;
  /** Saved profiles, same set and order Settings → Provider lists. Undefined
      or empty while still loading, or if none exist yet — the trigger stays
      clickable either way and the menu falls back to "Manage providers…"
      alone rather than rendering nothing. */
  profiles?: ModelProfileSummary[];
  /** Name of the profile a switch is in flight for. Scopes the spinner to
      that one row instead of freezing the whole list. */
  busy?: string | null;
  onSelect: (name: string) => void;
  onManage: () => void;
}) {
  const btnRef = useRef<HTMLButtonElement>(null);
  const [anchor, setAnchor] = useState<DOMRect | null>(null);

  const open = () => setAnchor(btnRef.current!.getBoundingClientRect());
  const close = () => setAnchor(null);

  return (
    <>
      <button ref={btnRef} type="button" onClick={open}
        aria-haspopup="menu" aria-expanded={anchor !== null}
        title="Switch the model — changes it for every turn from now on, same as Settings → Provider"
        className="px-interactive px-label flex items-center gap-1 rounded px-1
                   hover:text-on-surface hover:bg-on-surface/[0.06] transition duration-150 cursor-pointer">
        {label}
        <ChevronDown size={11} strokeWidth={2.5} aria-hidden="true"
          className={`shrink-0 transition-transform duration-150 ${anchor ? 'rotate-180' : ''}`} />
      </button>

      {anchor && (
        <RowMenu anchor={anchor} onClose={close}>
          {/* The line the honesty comment above is protecting. A picker that
              only said the model names would read as "pick one for this
              message" by pure convention — every message-scoped model picker
              anyone has used elsewhere works that way — so the copy has to
              say otherwise rather than let that assumption stand. */}
          <p className="px-3 pb-1.5 pt-2 text-[11px] leading-snug text-on-surface/50">
            Changes the model for every turn from now on, in every
            conversation — same as Settings, just faster to reach.
          </p>

          {profiles?.length ? profiles.map(p => (
            <button key={p.name} type="button" role="menuitemradio" aria-checked={p.active}
              disabled={busy === p.name || p.active}
              onClick={() => { onSelect(p.name); close(); }}
              className={`px-interactive flex w-full items-center gap-2 px-3 py-1.5 text-left text-[12px]
                         transition-colors duration-150 disabled:cursor-default
                ${p.active ? 'bg-on-surface/[0.05] text-on-surface' : 'text-on-surface/75 hover:bg-on-surface/[0.06]'}`}>
              {p.active
                ? <Check size={13} className="shrink-0 text-primary" aria-hidden="true" />
                : <span className="w-[13px] shrink-0" aria-hidden="true" />}
              <span className="min-w-0 flex-1 truncate">{p.name}</span>
              <span className="shrink-0 px-label normal-case tracking-normal text-on-surface/45">
                {busy === p.name ? <Loader2 size={11} className="px-spin" aria-hidden="true" /> : p.model}
              </span>
            </button>
          )) : (
            <p className="px-3 py-1.5 text-[12px] text-on-surface/50">Nothing configured yet</p>
          )}

          <div className="my-1 h-px bg-on-surface/[0.08]" />
          <button type="button" role="menuitem" onClick={() => { onManage(); close(); }}
            className="px-interactive flex w-full items-center gap-2 px-3 py-1.5 text-left text-[12px]
                       text-on-surface/75 transition-colors duration-150 hover:bg-on-surface/[0.06]">
            <SlidersHorizontal size={13} aria-hidden="true" />
            Manage providers…
          </button>
        </RowMenu>
      )}
    </>
  );
}
