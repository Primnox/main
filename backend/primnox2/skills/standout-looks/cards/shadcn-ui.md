---
triggers: shadcn, shadcn/ui, ui component library, components.json, radix ui, tailwind components
---
# shadcn/ui: an app out of known, solid parts

After the skill in github.com/shadcn-ui/ui (MIT).

**Take it for** apps people use daily: settings, tables, forms, dashboards. It is the bones, not the character: that comes from its
tokens, the type and one drawing that is yours. Left as it comes, it is the look of every other app.

## In a Code session

`components.json` present means it is in use. `npx shadcn@latest info` says how the project is set up, `npx shadcn@latest docs <part>` shows
the real API, `npx shadcn@latest add button dialog` brings the source. Look for a part before writing one. Then:

- Built-in variants first (`variant="outline"`, `size="sm"`). `className` is for layout, never for a part's colours or type.
- Colours by meaning (`bg-primary`, `text-muted-foreground`), never `bg-blue-500` and no `dark:` by hand. To change the look, change the
  tokens in the global CSS: that is where the character goes.
- `gap-*`, not `space-y-*`. `size-10`, not `w-10 h-10`. `cn()` for conditions. No `z-index` on overlays.
- Forms: `FieldGroup` and `Field`; an error is `data-invalid` on the field and `aria-invalid` on the control.
- Items inside their group (`SelectItem` in `SelectGroup`). Dialog, Sheet and Drawer always have a Title (`sr-only` if unseen).
  A full `Card`: header, title, content, footer. `Avatar` has its `AvatarFallback`.
- Two to five choices: `ToggleGroup`. Notes: `Alert`. Nothing there: `Empty`. Waiting: `Skeleton`. Labels: `Badge`. Lines: `Separator`.
- A button that is busy: `Spinner`, `data-icon` and `disabled`; there is no `isLoading`.
- `asChild` with Radix, `render` with Base UI: `info` says which the project has.

## In an artifact

Its CLI can't run there. Keep its ideas: tokens by meaning, native parts (`<dialog>`, `<details>`, `<select>`), one height.

```html
<style>
  .kit { --bg: #fbfbf9; --fg: #1b1d1a; --card: #fff; --muted: #5d625b; --line: #dfe1da; --primary: #24523f; --on-primary: #fff; --danger: #b3261e; --ring: #24523f66; --r: 10px;
    background: var(--bg); color: var(--fg); font: 15px/1.5 system-ui, sans-serif; padding: 24px; }
  .kit .card { background: var(--card); border: 1px solid var(--line); border-radius: calc(var(--r) + 6px); padding: 24px; display: grid; gap: 20px; max-width: 420px; }
  .kit h2 { margin: 0; font-size: 18px; } .kit p { margin: 4px 0 0; color: var(--muted); }
  .kit .field { display: grid; gap: 6px; } .kit label { font-weight: 500; }
  .kit input { height: 40px; padding: 0 12px; border: 1px solid #8a8f86; border-radius: var(--r); font: inherit; background: var(--card); color: inherit; }
  .kit button { height: 40px; padding: 0 16px; border-radius: var(--r); border: 1px solid var(--line); background: var(--card); color: inherit; font: inherit; font-weight: 500; cursor: pointer; }
  .kit button.primary { background: var(--primary); border-color: var(--primary); color: var(--on-primary); }
  .kit :is(input, button):focus-visible { outline: 3px solid var(--ring); outline-offset: 1px; }
  .kit .error { color: var(--danger); font-size: 13px; margin: 0; } .kit [aria-invalid="true"] { border-color: var(--danger); }
  .kit .row { display: flex; gap: 8px; justify-content: flex-end; }
</style>
<div class="kit"><form class="card" id="invite" novalidate>
  <header><h2>Invite to the allotment</h2><p>They can see the watering rota and swap days.</p></header>
  <div class="field"><label for="mail">Email</label><input id="mail" type="email" autocomplete="email" aria-describedby="mail-error"><p class="error" id="mail-error" role="alert" hidden></p></div>
  <div class="row"><button type="reset">Clear</button><button class="primary">Send invite</button></div>
</form></div>
<script>
{
  const form = document.getElementById('invite'), mail = document.getElementById('mail'), error = document.getElementById('mail-error');
  const say = (words) => { error.textContent = words; error.hidden = !words; mail.setAttribute('aria-invalid', String(!!words)); };
  form.onsubmit = (e) => { e.preventDefault(); const ok = mail.value && mail.checkValidity(); say(ok ? '' : 'That address is missing something. Try name@example.com.'); ok ? form.querySelector('.primary').textContent = 'Invite sent' : mail.focus(); };
  form.onreset = () => { say(''); form.querySelector('.primary').textContent = 'Send invite'; };
}
</script>
```
