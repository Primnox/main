# "From a line": the cinematic launch film (Higgsfield)

About 60 seconds, 16:9. Reference: OpenAI's "Introducing OpenAI Voyager".

**What we take from it:** a drawing becomes the real thing without a cut; few words, set still while the
picture moves; every shot hands its shape to the next; a wide pull-back at the end.
**What stays ours:** no graph paper, no blueprints, no landscapes. One heavy black line on a flat Primnox
colour, the app's own tile art, becomes a real bakery on its opening day. One line runs through the whole film.

## Script

| # | Time | Tile | The line becomes | Words |
|---|---|---|---|---|
| 1 | 0:00 | Black, off-white line | A shuttered shop on a street before dawn | Every idea starts as a line. |
| 2 | 0:06 | Periwinkle | The shutter rolls up and light pours out | Introducing Primnox |
| 3 | 0:12 | Bone | A rising line of steps: flour sacks, stacked. Cut to the real sheet | Ask for the costs. |
| 4 | 0:18 | Teal | An envelope: a real invitation, opened by hand | Ask for the invitation. |
| 5 | 0:24 | Amber | A rectangle: a tablet on the counter, the real order counter on it | Ask for an app. |
| 6 | 0:30 | Clay | A circle: a brass counter bell, a finger waiting above it, then pressing | It asks before it runs a command. |
| 7 | 0:36 | Bone | Handwriting: a recipe card dusted with flour | Tell it once. |
| 8 | 0:41 | Black | A house: the shop at night, one laptop glowing inside | Run it on your own computer. |
| 9 | 0:47 | Amber | A round loaf, torn open, steam rising. The door opens on a queue | Saturday. |
| 10 | 0:53 | All five | The shots shrink into five tiles, then the real desk, then the mark | Everything you're working on, on one desk. / Primnox. Put it on your desk. |

End card: primnox.tech. Free while it's in testing. Windows 10 and 11.

## How each shot is made

1. **Real still first** (image model). The prompts are below.
2. **Drawn still from it** (image edit), so both frames line up exactly.
3. **Video between them** (a model that takes a first and a last frame): drawn first, real last, 5 seconds.
4. **Edit here:** words in DM Sans, real app screens, score and cuts are added in `../motion/`, never by the
   video model. It garbles text and would invent an interface we don't have.

Make shot 9 first. If the loaf works, the film works. Keep its real still as the style reference for the rest.

### Added to every real still
> Cinematic film still, 35mm, shallow depth of field, soft early-morning window light, deep shadows, natural
> skin and flour texture, small independent bakery in Bengaluru, restrained palette, one clear subject, empty
> space on the left third. No text, no letters, no logos, no screens with content.

### Drawn still (edit of the real still; change the colour per shot)
> Redraw this exact composition as a minimal flat illustration: a single heavy, even black line (#0C0C14) with
> round ends tracing only the main subject, a few faint thin lines behind it, on one solid flat background of
> [COLOUR]. Same position, same size, same camera angle. No shading, no gradients, no texture, no grid, no text.

Periwinkle #8E95E1, teal #3FB8AE, bone #E4E2DC, amber #E0A85C, clay #D9826C. Shot 1: off-white line (#F4F4F7) on black.

### Video (first frame drawn, last frame real)
> The black line finishes drawing itself, then swells into the real object: colour, weight, texture and light
> spread outward from the line until the whole frame is real. One continuous shot, slow push in, calm and
> precise, no cuts, no flashes, no camera shake, no text.

### Real stills, with each shot's extra movement

1. A narrow old shopfront with its metal shutter down, wet street, blue hour, one street lamp. *A bicycle passes, out of focus.*
2. The same shopfront, shutter half raised, warm light spilling across the wet pavement. *The shutter keeps rising until light fills the frame.*
3. Cloth flour sacks stacked like a staircase against a plaster wall, flour hanging in a beam of light. *One more sack lands on top and flour blooms.*
4. Hands opening a plain cream envelope on a floured wooden table, a blank card half out. *The card slides out and turns to camera, blank.*
5. A tablet on a stand on a wooden bakery counter, screen plain dark and switched off, pastries out of focus behind. *Push in until the dark screen fills the frame.*
6. Macro of a brass counter bell, a fingertip held just above it. *The finger waits, then presses once.*
7. A handwritten recipe card, too soft to read, on a floured board, a pencil beside it. *A hand brushes the flour away.*
8. The bakery at night from across the street, dark but for one laptop's glow on an empty table. *Slow push toward the window.*
9. A round sourdough loaf on dark wood, being torn open by two hands, steam in hard side light. *It tears, steam rises, and focus moves to a door opening on a morning queue.*

The people, the bakery and the food are invented. Don't prompt with real people's names, brands or film titles.
