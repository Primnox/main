# Primnox anime trailers: plan and timeline

**Series name:** *PRIMNOX: How the Machine Thinks*. Five anime trailers, each one an epic
mini-documentary about one part of how AI works, told through what Primnox actually does.

**Tone:** a mythic, IMAX-scale trailer, the kind with countdown cuts, sudden silences and
one line before the title card. Explained like a documentary. Drawn like a shōnen finale. Each one
hides a few global memes for people who rewatch.

**Tool:** Higgsfield for the shots (image → video, ~5 s clips), plus voiceover, music and an edit.

---

## 0. Ground rules (read before generating anything)

1. **Only claim what Primnox 2.0 does today.** The last launch video had to re-cut 8 lines
   that described features we don't have yet (`docs/launch-video-feature-gaps.md`). Every
   claim below is checked against the README. Don't add "it speaks", "it releases control when you
   touch the mouse" or "contradiction detected across documents". None of those ship yet.
2. **Epic *like* Oppenheimer / Varanasi means the structure, not the stuff.** Copy the editing grammar
   (countdowns, black-and-white inserts, sound drops, a god-scale reveal) but not
   their footage, score, posters or actors' faces. Write prompts as "epic orchestral, deep
   brass and taiko", never "Oppenheimer theme".
3. **Original characters only.** No Goku, Naruto, Gojo, etc. A meme gets in as a *line,
   pose or situation*, drawn with our own characters. Never as the copyrighted character or a
   real person's photo.
4. **Character consistency.** Lock the cast as Higgsfield character/reference images on day 3
   and reuse the same references in every prompt.

---

## 1. The cast (keep the same in all five)

| Character | Look | Role |
|---|---|---|
| **NOX** | Primnox's spirit: a tall figure of flowing periwinkle light (`#8E95E1`), with a calm face and a hood made of ribbons of text. It never shouts. | The AI. It narrates in the first person in some cuts. |
| **Aru** | A 20-something dev in a hoodie, working late, with a cracked phone and an energy drink. | The person. Every trailer is really about *her* control. |
| **The Cloud** | A huge city in the sky made of server towers. It's beautiful, hungry and always watching. | Not a villain, just *somewhere else*. |
| **The Sandbox** | A glowing cube prison/forge. Anything dangerous gets built inside it. | Safety. |
| **The Archivist** | An old, kind librarian-spirit who files memories into lanterns. | Memory. |

**Palette:** a near-black night (`#0B0B12`) and periwinkle light, with one warm accent (marigold/ember)
for human moments. It's dark-first, the same as the app.

---

## 2. The five trailers

| # | Title | How AI works (the documentary part) | What Primnox does (the true claim) | Epic reference *energy* |
|---|---|---|---|---|
| 1 | **TOKENS** | A model reads in pieces and predicts the next word, one at a time, billions of times. | It runs any model: cloud, or **local** through Ollama/LlamaCpp, on your own machine. | Oppenheimer: a countdown, a flash, then silence. |
| 2 | **MEMORY** | Models forget everything between chats unless something remembers for them. | Its memory lasts across chats, and it forgets softly. It never keeps card numbers, passwords or IDs. It catches a reply that falsely says "saved". | Varanasi: river ghats, lanterns, a mythic scale. |
| 3 | **THE MIRROR** | Cloud AIs see what you send them. | The **Privacy Mirror** swaps your names, emails, phones and keys for placeholders *before* anything leaves, then swaps them back. The database is encrypted with a 12-word phrase only you hold. | A spy thriller and a heist. |
| 4 | **THE SANDBOX** | AI can write code, and code can do damage. | Code runs in a real OS sandbox (AppContainer / bubblewrap). Where there's no sandbox, the code is refused, never run unprotected. | Kaiju containment, *Pacific-Rim scale* (original mechs). |
| 5 | **THE HAND** | Agents can now use a computer like a person does. | Desktop control (experimental): the screen edge glows, and **holding Esc takes control back**. Every file change is shown in full and approved first. | A shōnen final battle that ends in a calm handshake. |

Release order: 1 → 2 → 3 → 4 → 5. Each one ends on a hint of the next.

---

## 3. The 20 scripts (4 per trailer)

Each trailer gets four cuts made from the same shots, so one round of generation feeds all four:

- **A. Hero trailer** (90–120 s, 16:9): the full epic.
- **B. Teaser** (30 s, 16:9): the cold open plus one reveal and the title.
- **C. Short** (15–20 s, 9:16): for Reels/Shorts/TikTok, built around the meme.
- **D. Docu cut** (60 s, 16:9): the same visuals with more "how AI works" narration. It's for people
  who actually want to learn.

| # | Script | Logline | Easter eggs hidden in it |
|---|---|---|---|
| 1 | TOKENS · Hero | *"In the beginning, there was the next word."* A countdown from 10 to the first token. NOX is born from a storm of text fragments. Aru unplugs the Wi-Fi and NOX keeps talking, because it's local. | The token counter reads **"It's over 9000"** as the scene goes nuclear. A blackboard has *"Now I am become autocomplete"* scribbled on it. |
| 2 | TOKENS · Teaser | A black screen. One word appears. Then a prediction. Then a flood. | Aru: *"Bro really predicted my whole sentence."* |
| 3 | TOKENS · Short | Aru types "I'm going to" and NOX fills in 50 different endings in 3 seconds. | The last ending is *"…touch grass"*, and NOX looks away. |
| 4 | TOKENS · Docu | A narrated walk through tokens → probabilities → sampling, drawn as a mythic loom. | A loom thread labelled "temperature 2.0" goes fully unhinged: **"Ohio mode"**. |
| 5 | MEMORY · Hero | The Archivist lights a lantern for every memory on a river at night. One lantern holds a card number, and it refuses to float. *"Some things are not mine to keep."* | Lanterns spell out **"Rasode mein kaun tha?"** for one frame. An old memory says *"Binod"*. |
| 6 | MEMORY · Teaser | *"Every AI you've met forgot you the moment you left."* A pause. *"This one didn't."* | NOX at a train window, the "you remembered" moment, played as anime tears. |
| 7 | MEMORY · Short | A model says "Saved to your calendar ✅" and Primnox steps in: *"It didn't. Fixed."* | The **"Task failed successfully"** window pops up, then shatters. |
| 8 | MEMORY · Docu | Context windows vs. memory: why chats forget, and how retrieval works. Drawn as the river and the library. | A goldfish keeps showing up and forgetting the plot every 3 seconds. |
| 9 | MIRROR · Hero | A heist through the Cloud city. Aru's secrets travel inside a mirror that turns every name into a mask (`§FIRSTNAME_1§`). The guards see only masks. Back home, the mask comes off. | A guard stares at the masks: *"Nani?!"* A heist-crew line-up gets a **"Sigma"** slow-walk. |
| 10 | MIRROR · Teaser | *"Everything you type goes somewhere."* The mirror flips. *"Not anymore."* | One frame shows a placeholder for a famous meme dog, its face masked as `§DOG_1§`. |
| 11 | MIRROR · Short | Aru pastes a message full of phone numbers. Each one turns into a mask mid-air. | **"Emotional damage"** when the Cloud gets nothing usable. |
| 12 | MIRROR · Docu | What cloud AI providers see, what PII is, and how redaction + rehydration work. Include the honest line: *"It isn't perfect yet, and we publish where it fails."* | A **"Distracted boyfriend"** layout: the Cloud looking at your data, and your data looking at Primnox. |
| 13 | SANDBOX · Hero | NOX writes code that glows red, dangerous. The Sandbox cube slams shut around it, the code rages inside like a kaiju, and nothing escapes. *"I don't run what I can't contain."* | The monitoring room is literally on fire and someone says *"this is fine."* (original characters, our own room). |
| 14 | SANDBOX · Teaser | A countdown alarm. Doors seal. *"It wrote the code. It did not get the keys."* | A screen reads **"Mission failed, we'll get 'em next time"** (from the malware's side). |
| 15 | SANDBOX · Short | `rm -rf /` hits the cube's wall and bounces back as confetti. | The cube says **"Skill issue."** |
| 16 | SANDBOX · Docu | Why AI-written code is risky, what an OS sandbox is, and why "refuse" beats "run unprotected". | A charts screen shows **"Stonks"**: the bug count goes down. |
| 17 | HAND · Hero | The finale. NOX reaches out of the screen and moves the cursor: windows open, the work gets done, the screen edge burns periwinkle. Aru holds **Esc** and everything stops. NOX bows. *"Your machine. Your call."* | Aru: **"Omae wa mou… approved."** NOX powers down with an *"Ight, imma head out"* shrug. |
| 18 | HAND · Teaser | One hand on a mouse. One hand of light. *"It can use your computer."* A beat. *"You can always take it back."* | A **"Moye moye"** sad-violin moment when NOX gets interrupted. |
| 19 | HAND · Short | NOX tries to rename 400 files. The full diff pops up. Aru: "approve". Satisfying cascade. | Before/after, **GigaChad**-silhouette style (our own character, no photo). |
| 20 | **SERIES FINALE · All five** (2:30) | A supercut. The countdown, the river, the mirror, the cube and the hand all join into one line: *"An AI that remembers you, protects you, and answers to you."* Title: **PRIMNOX**. | Every earlier easter egg flashes back for one frame each. The last frame is a hidden 9000 on the clock. |

**Meme bank to swap in** (all global, tagged by region): "touch grass", "skill issue", "sigma",
"Ohio", "rizz", "Nobody: / Me:", "It's free real estate", "Ight imma head out", "Task failed
successfully", "Emotional damage" (global), "Nani?!", "Omae wa mou" (anime), "Binod",
"Rasode mein kaun tha", "Moye moye", "Paisa hi paisa hoga" (India), "Stonks", "This is fine",
"Distracted boyfriend" (layout only). The rule: **at most 2 per cut**, and never over the true claim.
The joke rides alongside the claim, not instead of it.

---

## 4. Production math (Higgsfield)

- About **5 s per clip**. A 120 s hero trailer is around **24–30 shots**.
- Generate **3 takes per shot** and keep the best: about 90 generations per trailer, **~450 for all five**,
  plus ~60 for the finale supercut's new shots.
- The B/C/D cuts reuse hero shots, with **~6 extra shots each** (vertical framing for the shorts).
- Workflow per shot: style frame (image) → image-to-video with a camera move (dolly in, crash zoom,
  orbit) → upscale.
- **VO:** one narrator voice for the documentary lines (deep and calm) and a separate voice for NOX (soft,
  slightly synthetic). Keep the VO on its own track so lines can be re-cut cheaply.
- **Music:** original or properly licensed epic orchestral music with taiko, plus tabla/shehnai for MEMORY.
  No temp-tracking with the real film scores.

---

## 5. Timeline (~3 weeks, flexible)

| When | What | Done when |
|---|---|---|
| **Day 1–2** | Lock the cast, palette and series look. Write the **full** Hero script for TOKENS as the tone sample. | You approve the tone. |
| **Day 3** | Higgsfield: character sheets for NOX, Aru, the Archivist, the Cloud and the Sandbox. 10 style frames. | The same character looks the same in 5 different shots. |
| **Day 4–5** | Write the remaining 19 scripts in full: shot list + prompt + VO + on-screen text for each shot. Claims check against the README. | 20 scripts, every claim true. |
| **Day 6–8** | **TOKENS**: generate the shots, VO, music and edit for A/B/C/D. | 4 TOKENS cuts exported. |
| **Day 9–10** | **MEMORY**: shots + edit. TOKENS teaser **goes live**. | |
| **Day 11–12** | **MIRROR**: shots + edit. MEMORY teaser goes live. | |
| **Day 13–14** | **SANDBOX**: shots + edit. MIRROR teaser goes live. | |
| **Day 15–16** | **HAND**: shots + edit. SANDBOX teaser goes live. | |
| **Day 17–18** | **Series finale** supercut (#20), a final claims check, captions in English + Hindi. | |
| **Day 19–21** | Release: one hero trailer every 2–3 days, with shorts daily in between, and the finale last. | All 20 live. |

---

## 6. Next step

Write **Script #1 (TOKENS · Hero)** in full, shot by shot with Higgsfield prompts, then use it to lock
the tone before writing the other 19.
