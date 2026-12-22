# Primnox anime documentary: plan and timeline

**Series:** *PRIMNOX: How the Machine Thinks*. A five-part anime documentary about how AI
works: where it came from, what it really does, and what it means for the person using it.
Each episode gets its own trailer, and each ends on what Primnox does about the problem it explains.

**Format:** an anthology. All five are documentaries drawn in anime, but **each episode is a
different kind of documentary**: a history epic, a nature documentary, an investigation, a disaster
reconstruction and a sports docuseries. The shared look, characters and fact-first voice hold them
together as one series. None of them should feel like an ad.

**Tool:** Higgsfield for the shots (image → video, ~5 s clips), plus voiceover, music and an edit.

---

## 0. Ground rules

1. **True history, true product.** Every date and name below is real and checkable. Every
   Primnox claim is something 2.0 does today (checked against the README). Don't use the 8 lines
   in `docs/launch-video-feature-gaps.md`: no voice, no "contradiction detected", no
   "releases control when you touch the mouse".
2. **Real people appear as silhouettes or ink-wash figures**, named by the narrator but never
   drawn as a portrait likeness. It looks more cinematic, and it keeps us clear of likeness issues.
3. **Epic in grammar, not in borrowed material.** Use black-and-white for the past and colour for the
   present, year stamps, sound drops and slow reveals. Don't use other films' footage, scores or posters.
4. **Memes stay quiet.** The documentary tone comes first. Easter eggs live only in the
   background (a sticky note, a screen, a whiteboard) for people who pause the video. At most one per scene.

---

## 1. The visual language

| Element | How it looks |
|---|---|
| **The past** | Black-and-white ink-wash anime with film grain. Rooms full of paper, chalk and vacuum tubes. |
| **The present** | Full colour: a near-black night (`#0B0B12`) and periwinkle light (`#8E95E1`), the same as the app. |
| **Inside the model** | Abstract: words as glowing tiles, probabilities as rivers, attention as threads of light between tiles. |
| **Chapter cards** | White serif text on black: `1950 · MANCHESTER`. Held for 2 seconds in silence. |
| **Fact cards** | One number per scene, large and still: `175,000,000,000 parameters`. |
| **The guide** | **Aru**, a present-day developer (original character). She's the viewer's stand-in: she asks the questions the narrator answers. |
| **NOX** | Primnox's form, a quiet figure of periwinkle light. It appears only in each episode's last act, as the answer. |

**NOX's voice:** soft, slightly synthetic, rare. The narrator changes with each episode's style (below).

### One documentary style per episode

| # | Episode | Documentary style | What that looks like on screen | Narrator | Music |
|---|---|---|---|---|---|
| 1 | The Next Word | **History epic** | Black-and-white ink-wash flashbacks, year cards (`1950 · MANCHESTER`), chalkboards and vacuum tubes, slow push-ins on silhouettes. Colour arrives only in 2017. | Deep, grave, unhurried. | Minimal piano and strings, swelling to full orchestra at the transformer reveal. |
| 2 | The Forgetting | **Nature documentary** | The model is observed like a wild creature in its habitat: a glowing being that wakes in a laptop at night, meets Aru, and loses her at dawn. Macro shots, time-lapse, long patient holds. | Soft and hushed, a wildlife narrator: *"Here, in the glow of a screen, it wakes. It does not know it has met her before."* | Tanpura drone, bansuri, and night sounds. |
| 3 | Where Your Words Go | **Investigation / true crime** | Follow one message from Aru's keyboard to a data centre. Evidence boards with red string, case-file cards (`EXHIBIT A: ONE MESSAGE`), silhouetted "witnesses" (a router, a cable, a server) talking to camera. | Low, clipped, suspicious. Asks questions out loud. | Ticking clock, pulsing bass, a single cello. |
| 4 | The Code That Writes Itself | **Disaster reconstruction** | Air-crash-investigation grammar: a minute-by-minute reconstruction of a *hypothetical* incident (labelled on screen as a reconstruction, not a real event), a control room, a timeline bar, then the same events replayed inside a sandbox, where nothing happens. | Calm and procedural: *"At 02:14, the code was run. Nobody had read it."* | Alarm tones and drones that cut to silence when the sandbox closes. |
| 5 | The Hand on the Mouse | **Sports docuseries** | Legendary matches as history (1997 chess, 2016 Go, Move 37), slow-motion replays, player-cam on Aru, a match clock. The AI is the new player on the field, and **Esc is the referee's whistle**. | Energetic play-by-play over the action, then quiet sit-down "interviews" with Aru. | Building drums and a stadium-roar swell, cut dead on the whistle. |
| 20 | Series trailer | **Anthology montage** | One shot from each style back to back, each in its own look, joined by the series line. | All five narrators, one line each. | All five themes overlaid, ending on one held note. |

---

## 2. The five episodes

| # | Episode (style) | The documentary story | The real history it covers | Where Primnox comes in (true today) |
|---|---|---|---|---|
| 1 | **The Next Word** (history epic) | How a machine learned to write by guessing one word at a time. | 1950 Turing asks "Can machines think?" · 1956 Dartmouth names "artificial intelligence" · 1958 the perceptron · the AI winters · 2012 AlexNet · 2017 "Attention Is All You Need" · Nov 2022 ChatGPT. | Primnox runs any model, including **local models** (Ollama, LlamaCpp) that never leave your computer. |
| 2 | **The Forgetting** (nature doc) | Every AI conversation starts from zero. Why models are stateless, what a context window is, and what "memory" really means. | Context windows grew from about 2,000 tokens in 2020 to millions today, but the model still remembers nothing once the chat ends. | Memory that lasts across chats and can be searched, with soft forgetting. It **never keeps** card numbers, passwords or IDs, and it catches a reply that says "saved" when nothing was. |
| 3 | **Where Your Words Go** (investigation) | What happens to a message after you press Enter: it travels to a data centre, gets processed and may be logged. | The rise of cloud AI, and why a typed message is data. | The **Privacy Mirror** swaps names, emails, phone numbers and keys for placeholders before anything leaves, then restores them. The database is encrypted with a 12-word phrase only you hold. **Include the honest line:** it misses some PII, and we publish where it fails. |
| 4 | **The Code That Writes Itself** (disaster reconstruction) | AI now writes software, and software can delete, leak and break things. | From autocomplete in editors to models that write whole programs, and the new risk of running code nobody read. | Code runs in a real OS sandbox (Windows AppContainer, or bubblewrap on Linux). Where there's no sandbox, code is **refused**, never run unprotected. |
| 5 | **The Hand on the Mouse** (sports docuseries) | Machines that don't just talk, but act: clicking, typing and opening apps. | 1997 Deep Blue · 2016 AlphaGo's Move 37 · 2024 AI agents begin operating real computers. | Desktop control (experimental): the screen edge glows while it acts, and **holding Esc takes control back**. Every file change is shown in full and approved first. |

**The line that ties the series together:** *"The question was never whether machines could think. It was who they would answer to."*

---

## 3. The 20 scripts

Four cuts per episode, all built from the same shots:

- **A. Trailer** (2 min, 16:9): the documentary's story in miniature.
- **B. Teaser** (30 s, 16:9): one chapter card, one question, the title.
- **C. Short** (30–45 s, 9:16): one fact explained well, for Reels/Shorts/TikTok.
- **D. Explainer** (90 s, 16:9): the "how it works" scene at full length, with diagrams.

| # | Script | Opening line / logline | Background easter egg |
|---|---|---|---|
| 1 | Next Word · Trailer | `1950 · MANCHESTER`. *"A mathematician asked a question nobody could answer. Seventy years later, a machine answered it, one word at a time."* | Chalkboard in 1956: "Summer project: solve intelligence. ETA 2 months." (it's real-ish history, and funny) |
| 2 | Next Word · Teaser | Black. One word appears. *"Everything you've ever read from an AI began like this."* | |
| 3 | Next Word · Short | *"AI doesn't know what it's going to say. Here's what it does instead."* Next-word prediction in 40 seconds. | The candidate words include "touch grass" at 0.01% probability. |
| 4 | Next Word · Explainer | Tokens → numbers → attention → probabilities → one word. Drawn as glowing tiles and threads. | |
| 5 | Forgetting · Trailer | Nature doc. Night falls on a city; one laptop glows. *"Here, it wakes. It will learn her name, her work, her fears. And at dawn, as every one of its kind does, it will forget."* | |
| 6 | Forgetting · Teaser | Time-lapse of a day: the creature wakes, bonds with Aru, fades at dawn. Aru: *"Do you remember me?"* Silence. Title. | |
| 7 | Forgetting · Short | *"Why ChatGPT-style models forget you, in 30 seconds: the context window."* | A goldfish in a bowl on Aru's desk. |
| 8 | Forgetting · Explainer | Context window vs. memory vs. retrieval, drawn as a desk that gets wiped vs. a library that lasts. | |
| 9 | Your Words · Trailer | Investigation. `EXHIBIT A: ONE MESSAGE`. *"At 11:42 p.m. she pressed Enter. We followed her words across an ocean, to a building with no windows."* | |
| 10 | Your Words · Teaser | An evidence board, red string from a keyboard to a data centre. *"Where does it go?"* | |
| 11 | Your Words · Short | *"What a cloud AI actually sees when you paste your bank email."* Then the same message after the Mirror. | |
| 12 | Your Words · Explainer | What PII is, how redaction and restoration work, and where it still fails today. | A sticky note: "This is fine" on a server rack. |
| 13 | Code · Trailer | Disaster reconstruction (labelled as hypothetical). *"At 02:14, the code was run. Nobody had read it."* The timeline replays, and this time it runs inside the sandbox. | |
| 14 | Code · Teaser | Lines of code writing themselves in the dark. One line glows red. Title. | |
| 15 | Code · Short | *"What a sandbox is, explained with a glass box."* | The rejected command reads `rm -rf /`. |
| 16 | Code · Explainer | Why AI-written code is risky, how an OS sandbox contains it, and why refusing beats running unprotected. | |
| 17 | Hand · Trailer | Sports docuseries. `1997 · NEW YORK`: a chess piece, slow-mo. `2016 · SEOUL`: Move 37, the crowd goes silent. `TODAY · YOUR DESK`: the cursor moves on its own, play-by-play rising, until Aru holds Esc and the whistle blows. | |
| 18 | Hand · Teaser | A hand on a mouse. A hand of light beside it. *"It can use your computer. Can you stop it?"* Esc held. Stillness. | |
| 19 | Hand · Short | *"How an AI uses a computer: it looks at a screenshot, decides, then clicks."* | |
| 20 | **Series trailer** (2:30) | All five chapter cards in sequence, from 1950 to today, ending on the series line and **PRIMNOX**. | Every earlier easter egg, one frame each. |

---

## 4. Production math (Higgsfield)

- About **5 s per clip**. A 2 min trailer is around **25–30 shots**, held longer than an ad would hold them.
- **3 takes per shot**: about 90 generations per episode, **~450 in all**, plus ~60 new shots for the series trailer.
- The B/C/D cuts reuse trailer shots, with ~6 extra each (vertical framing for shorts, diagram shots for explainers).
- Workflow per shot: style frame (image) → image-to-video with a slow camera move (push-in, pan,
  drift; documentaries rarely crash-zoom) → upscale.
- Record **VO on its own track** so a line can be fixed without re-generating shots.
- **Fact-check pass** on every date, name and number before export. List the sources in the video description.

---

## 5. Timeline (~3 weeks, flexible)

| When | What | Done when |
|---|---|---|
| **Day 1–2** | Lock the shared look and the five styles. Write one sample scene in each style (5 × ~20 s). | You approve all five tones. |
| **Day 3** | Higgsfield: Aru and NOX character sheets, plus 2 style frames per documentary style (10 in all). | Aru looks like Aru in every shot. |
| **Day 4–5** | Write the other 19 scripts in full: shot list, prompt, narration and on-screen text for each shot. Fact-check pass. | 20 scripts, every fact sourced. |
| **Day 6–8** | **Episode 1**: shots, VO, music, edit for A/B/C/D. | 4 cuts exported. |
| **Day 9–10** | **Episode 2**. Episode 1 teaser **goes live**. | |
| **Day 11–12** | **Episode 3**. Episode 2 teaser goes live. | |
| **Day 13–14** | **Episode 4**. Episode 3 teaser goes live. | |
| **Day 15–16** | **Episode 5**. Episode 4 teaser goes live. | |
| **Day 17–18** | **Series trailer** (#20), final fact-check, captions in English and Hindi. | |
| **Day 19–21** | Release: one trailer every 2–3 days, with shorts and explainers in between. | All 20 live. |
