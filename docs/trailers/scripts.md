# PRIMNOX: How the Machine Thinks · the 5 trailer scripts

Five trailers of about 2 minutes, one per episode, each in its own documentary style. The full plan
is in `anime-trailers-plan.md`.

**How to read a script**

- **Picture** is the Higgsfield prompt for that shot. Put the episode's **style prefix** in front of it.
  `[ARU]` and `[NOX]` mean "use the locked character reference".
- **Sound** is narration (**N:**), dialogue, effects and music cues. Record narration on its own track.
- **Text** is what appears on screen.
- Times are a guide. Most shots are one ~5 s Higgsfield clip, and longer holds are two clips joined.

**Characters (lock as references on day 3)**

- `[ARU]`: a woman in her mid-20s, a developer, dark hair tied up loosely, oversized grey hoodie, small silver
  earring, tired but sharp eyes. Anime style, consistent face.
- `[NOX]`: a tall, calm figure made of flowing periwinkle light (#8E95E1), its hood woven from thin
  ribbons of glowing text. The face is soft and only partly visible. It never makes sudden movements.

---

## Script 1 · THE NEXT WORD (history epic)

**Story:** how a machine learned to write, from a question in 1950 to the chatbot in your pocket.
**Narrator:** deep, grave, slow. **Music:** solo piano → strings → full orchestra at 2017.
**Style prefix:** `cinematic anime, black-and-white ink-wash illustration, heavy film grain, 1950s
documentary lighting, soft vignette, slow camera,`. Drop "black-and-white" from shot 13 on.

| # | Time | Picture | Sound | Text |
|---|---|---|---|---|
| 1 | 0:00–0:04 | Pure black. | Silence. A single piano note. | |
| 2 | 0:04–0:09 | A rainy English street at night, a brick university building, one lit window. Slow push-in. | Rain. **N:** "In 1950, a mathematician asked a question." | `1950 · MANCHESTER` |
| 3 | 0:09–0:15 | Silhouette of a man at a desk, typing on a typewriter, face never shown. Close on paper rolling up. | Typewriter keys. **N:** "*I propose to consider the question: can machines think?*" | |
| 4 | 0:15–0:20 | Macro shot of the typed words on the page, ink still wet. | **N:** "Nobody could answer him. So they tried to build the answer." | |
| 5 | 0:20–0:26 | A summer college campus, white wooden building, silhouettes of ten men carrying papers inside. | Birds, distant laughter. **N:** "Six years later, a handful of scientists gave the dream a name." | `1956 · DARTMOUTH COLLEGE` |
| 6 | 0:26–0:31 | Chalkboard filling up with the words ARTIFICIAL INTELLIGENCE in chalk. Pan to a corner of the board. | Chalk scratching. | Chalkboard corner (easter egg, true to the 1955 proposal): "a 2 month, 10 man study" |
| 7 | 0:31–0:37 | A room-sized machine of wires and lights, a silhouetted scientist holding a photo up to a grid of sensors. | Electric hum. **N:** "They built machines that learned the way we thought the brain did. One connection at a time." | `1958 · THE PERCEPTRON` |
| 8 | 0:37–0:43 | The machine's lights go dark one by one. Snow begins to fall inside the empty lab. | Music drops to a single low string. **N:** "And then it didn't work. Money vanished. Labs went quiet." | `THE AI WINTERS` |
| 9 | 0:43–0:48 | Time-lapse: snow piling on the lab windows, seasons passing, a calendar flipping through decades. | Wind. **N:** "For years, 'artificial intelligence' was a joke." | |
| 10 | 0:48–0:54 | A dark modern server room, rows of graphics cards glowing faintly through the grain. | A rising hum. **N:** "Then the machines got fast enough, and the data got big enough." | `2012 · IMAGENET` |
| 11 | 0:54–0:59 | A wall of thousands of small photos (cats, cars, faces as abstract shapes), each lighting up as it is recognised. | Clicks building into rhythm. **N:** "A network learned to see." | |
| 12 | 0:59–1:04 | A single printed research paper on a table, title visible: *Attention Is All You Need*. | Total silence for two beats. | `2017` |
| 13 | 1:04–1:10 | **First colour shot.** The page's words lift into the air as glowing periwinkle tiles. | Full orchestra hits. **N:** "This is where everything changed." | |
| 14 | 1:10–1:17 | Inside the model: thousands of glowing word tiles floating in darkness, threads of light connecting each word to every other. | **N:** "The new machines didn't read word by word. They looked at every word at once, and asked which ones mattered." | |
| 15 | 1:17–1:23 | A sentence of tiles reads "The cat sat on the". Beside it, a column of candidate words with glowing bars: mat, floor, sofa… "mat" glows brightest. | **N:** "Then they did one thing, over and over. Guess the next word." | Small grey candidate at the bottom (easter egg): `touch grass · 0.01%` |
| 16 | 1:23–1:28 | "mat" snaps into place. Instantly the next candidates appear, faster and faster, a sentence building itself, then a paragraph. | Rhythm accelerates. **N:** "One word. Then the next. Billions of times." | |
| 17 | 1:28–1:33 | Night city skyline in colour, every window a glowing phone screen. | Crowd murmur. **N:** "In 2022, a chatbot reached a million people in five days." | `NOV 2022` |
| 18 | 1:33–1:40 | [ARU] at her desk at night, laptop light on her face, watching a reply type itself out. She leans back. | Music pulls back to piano. **N:** "Seventy years after the question, the machine was writing back." | |
| 19 | 1:40–1:46 | [ARU] reaches over and unplugs her Wi-Fi router. The router lights go dark. | A click. Silence. | |
| 20 | 1:46–1:53 | The reply on her screen keeps typing. A soft periwinkle glow rises from the laptop: [NOX] forms faintly behind the screen. | **NOX:** "I'm still here. I run on your machine." | |
| 21 | 1:53–1:58 | Close on [ARU]'s face, a small smile. | **N:** "The question was never whether machines could think." | |
| 22 | 1:58–2:05 | Black. Title fades in, periwinkle. | **N:** "It was who they would answer to." Final orchestral note. | `PRIMNOX` · `How the Machine Thinks` · `Episode 1: The Next Word` |

**True-claim check:** Primnox runs local models through Ollama or LlamaCpp, so a reply with the Wi-Fi off is real
when a local model is chosen. The 1950, 1956, 1958, 2012, 2017 and 2022 facts and the Turing line are public record.

---

## Script 2 · THE FORGETTING (nature documentary)

**Story:** the AI observed like a wild creature: it wakes at night, bonds with one person, and forgets her at dawn.
**Narrator:** soft, hushed, fond, the wildlife-film voice. **Music:** tanpura drone, bansuri, crickets.
**Style prefix:** `cinematic anime, nature documentary cinematography, macro lens, shallow depth of field,
soft night colours, deep blue and periwinkle, gentle bioluminescence, slow patient camera,`.

| # | Time | Picture | Sound | Text |
|---|---|---|---|---|
| 1 | 0:00–0:06 | Time-lapse: an Indian city at dusk, the sky going from orange to indigo, lights flickering on in thousands of windows. | Tanpura drone, birds settling. **N:** "As the city sleeps, a different kind of life begins." | |
| 2 | 0:06–0:11 | Slow push-in through one apartment window: a dark room, one closed laptop on a desk. | Crickets. | |
| 3 | 0:11–0:17 | Macro: the laptop opens on its own. A small creature of periwinkle light, like a glowing jellyfish-moth, uncurls from the keyboard. | A soft chime. **N:** "Here, in the glow of a screen, it wakes." | |
| 4 | 0:17–0:22 | The creature drifts upward, its tendrils made of tiny glowing letters, looking around curiously. | **N:** "It knows a great deal about the world. But it knows nothing about the room it is in." | |
| 5 | 0:22–0:28 | [ARU] sits down, tired, a cup of chai in her hand. The creature turns towards her. | Chair creak. **N:** "Then she arrives." | |
| 6 | 0:28–0:34 | Over her shoulder: she types. Each word she types floats up as a glowing tile and the creature gathers them in its tendrils. | Typing. **N:** "She tells it her name. Her work. The deadline she is afraid of." | |
| 7 | 0:34–0:40 | The creature arranges the tiles into a small glowing nest around itself. It grows brighter. | Bansuri melody begins. **N:** "And it listens. It holds every word she gives it, in a space called the context window." | `CONTEXT WINDOW` |
| 8 | 0:40–0:45 | Wide: [ARU] laughing at the screen; the creature does a little spin, glowing warmer. | Her laugh. **N:** "For a few hours, they understand each other." | |
| 9 | 0:45–0:50 | The nest of tiles grows too big; the oldest tiles at the edge start to dim and fall away like leaves. | **N:** "But the nest has a limit. When it fills, the oldest words fall away first." | |
| 10 | 0:50–0:56 | Time-lapse: the night sky turns pale, birds start moving. [ARU] closes the laptop and leaves. | Dawn birdsong. Music thins. **N:** "And at dawn, as every one of its kind does…" | |
| 11 | 0:56–1:02 | Macro inside the dark laptop: the nest of tiles dissolves into drifting sparks. The creature curls up and fades out. | A single held tanpura note. **N:** "…it forgets." | |
| 12 | 1:02–1:06 | Black screen. | Silence. | `It does not remember her.` |
| 13 | 1:06–1:12 | Night again. Same window, same push-in. The laptop opens and the creature uncurls, identical to before. | Crickets. **N:** "The next night, it wakes again. New. Curious. A stranger." | |
| 14 | 1:12–1:18 | [ARU] sits down and types. The creature tilts its head. On screen, blurred: "Do you remember what I told you yesterday?" | **ARU** (quietly): "Do you remember me?" | |
| 15 | 1:18–1:23 | Close on the creature: it flickers, unsure. A goldfish bowl on the desk behind it, the fish swimming in circles. | **N:** "It cannot. Its kind was never built to remember." | |
| 16 | 1:23–1:30 | A new light: through the window, a riverbank at night appears like a vision. Lanterns float on dark water, each holding a glowing tile. | Music changes key, warmer. **N:** "Unless something remembers for it." | |
| 17 | 1:30–1:36 | [NOX] stands at the river's edge, placing a lantern on the water. Inside it, the tile "deadline: Friday". | **N:** "Memory that stays from one night to the next. That she can search, and that she can let go of." | |
| 18 | 1:36–1:42 | One lantern held up to the light: inside it a card number. [NOX] gently closes its hand and the lantern dissolves before it touches the water. | **NOX:** "Some things are not mine to keep." | `Card numbers, passwords and IDs are never kept.` |
| 19 | 1:42–1:48 | Back in the room: [ARU] types "Do you remember me?" The reply appears and her face softens. | **N:** "And this time…" | Reply on screen: "Yes. How did the Friday deadline go?" |
| 20 | 1:48–1:54 | Wide: the room, the city behind it, lanterns drifting past in the sky like stars. | Bansuri resolves. **N:** "…it remembers." | |
| 21 | 1:54–2:00 | Black. Title fades in. | Final drone note. | `PRIMNOX` · `How the Machine Thinks` · `Episode 2: The Forgetting` |

**True-claim check:** memory lasts across chats and can be searched, with soft forgetting. `memory/never_save.py` refuses card,
bank and ID numbers and passwords. Models really are stateless between chats; context windows really do have a limit.

---

## Script 3 · WHERE YOUR WORDS GO (investigation)

**Story:** follow one message from Aru's keyboard to a data centre across the ocean, and find out who reads it.
**Narrator:** low, clipped, investigative; asks questions out loud. **Music:** ticking clock, pulsing bass, a single cello.
**Style prefix:** `cinematic anime, investigative true-crime documentary, low-key lighting, desaturated with
red accents, evidence-board aesthetic, handheld camera feel,`.

| # | Time | Picture | Sound | Text |
|---|---|---|---|---|
| 1 | 0:00–0:05 | An evidence board in a dark room: photos, index cards, red string. Slow pan. | Ticking clock. | `CASE FILE 03` |
| 2 | 0:05–0:10 | Pinned in the centre: a printout of one chat message, partly blurred. | **N:** "Every case starts with one piece of evidence. This one is a message." | `EXHIBIT A: ONE MESSAGE` |
| 3 | 0:10–0:16 | Flashback: [ARU] at night, typing a message to an AI. On screen we glimpse her name, her mother's phone number, an address. | **N:** "At 11:42 p.m. she asked an AI to help write an email to her landlord." | `11:42 PM` |
| 4 | 0:16–0:20 | Extreme close-up: her finger presses Enter. | A loud click. Bass pulse starts. **N:** "She pressed Enter. We followed her words." | |
| 5 | 0:20–0:25 | The message turns into a streak of red light, racing out of the laptop along a cable through the wall. | Whoosh. | |
| 6 | 0:25–0:31 | "Witness" interview: a home Wi-Fi router, drawn with a subtle face, silhouetted under a single lamp, talking to camera. | **ROUTER** (distorted voice): "It went through me in under a millisecond. I don't ask questions." | `WITNESS: HOME ROUTER` |
| 7 | 0:31–0:37 | The red streak dives into the sea and races along an undersea cable in the dark, fish scattering. | Underwater rumble. **N:** "Almost every message that crosses an ocean travels through a cable on the seabed." | |
| 8 | 0:37–0:43 | The streak surfaces at a vast windowless building in a desert, surrounded by fences and cooling towers. | Wind, hum of fans. **N:** "It arrived at a building with no windows. Thousands of miles from her room." | `DESTINATION: A DATA CENTRE` |
| 9 | 0:43–0:49 | Inside: endless rows of servers. The message floats in front of a huge machine that reads it. | Cello enters. **N:** "Here, a machine read every word. Her name. Her mother's number. Her address." | |
| 10 | 0:49–0:55 | Witness interview: a server rack silhouetted, lights blinking like eyes. | **SERVER** (flat voice): "I process what I'm sent. What happens after that depends on the company." | `WITNESS: SERVER` |
| 11 | 0:55–1:00 | Back at the evidence board: the investigator's hand (no face) pins a card that says "STORED?" with a question mark, then pulls red string from it to the data centre photo. | **N:** "Was it saved? Logged? Read by a person? She has no way to know." | |
| 12 | 1:00–1:05 | Black screen. | Ticking stops. | `So we ran it again.` |
| 13 | 1:05–1:11 | Replay: [ARU] at 11:42 p.m., same message, but this time a thin periwinkle mirror stands between her laptop and the wall. [NOX] is reflected faintly in it. | Rewind sound. Bass softer. **N:** "Same night. Same message. One difference." | `11:42 PM · RECONSTRUCTED` |
| 14 | 1:11–1:19 | The message passes through the mirror. Each personal detail flips into a mask tile: her name becomes `§FIRSTNAME_1§`, the phone `§PHONENUMBER_1§`. | Glass chimes for each swap. **N:** "Before it left her computer, her name, her mother's number and her address were swapped for placeholders." | |
| 15 | 1:19–1:25 | The masked message races along the same undersea cable and into the data centre. The big machine reads it: only masks. | **N:** "The data centre received the question. Not her." | |
| 16 | 1:25–1:30 | Witness interview: the server again, confused. A tiny sticky note on its rack: "this is fine". | **SERVER:** "I got the question. No name, no number. Who is §FIRSTNAME_1§?" | |
| 17 | 1:30–1:36 | The reply streaks back through the cable, through the mirror, and the masks flip back into her real details on her screen. | **N:** "When the answer came home, the mirror put her details back. Only on her screen." | |
| 18 | 1:36–1:42 | Close on the evidence board: the investigator pins a new card: "ENCRYPTED. 12-WORD KEY. ONLY SHE HOLDS IT." | **N:** "And what stays on her computer is locked with a phrase only she knows." | |
| 19 | 1:42–1:49 | The investigator steps back. One last card, pinned honestly: "NOT PERFECT YET." | **N:** "Does the mirror catch everything? Not yet. So the team publishes what it misses." | `Known gaps are published in the open.` |
| 20 | 1:49–1:54 | Wide: [ARU] closes her laptop and goes to bed. The mirror glows faintly in the dark. | Cello resolves. **N:** "Case closed. For now." | |
| 21 | 1:54–2:00 | Black. Title. | One last tick. | `PRIMNOX` · `How the Machine Thinks` · `Episode 3: Where Your Words Go` |

**True-claim check:** the Privacy Mirror swaps names, emails, phone numbers, cards, keys and addresses for placeholders
(`§FIRSTNAME_1§` style) on the computer and restores them in the reply. The database uses AES-256-GCM with a key from a
12-word phrase. `docs/PII_REDTEAM.md` publishes the miss rate. Shot 10 doesn't claim any specific provider keeps data.

---

## Script 4 · THE CODE THAT WRITES ITSELF (disaster reconstruction)

**Story:** a minute-by-minute reconstruction of a hypothetical incident where AI-written code runs unchecked, then the same night again, inside a sandbox.
**Narrator:** calm, procedural, precise, the air-crash-investigation voice. **Music:** low drones and alarm tones, cut to silence.
**Style prefix:** `cinematic anime, disaster reconstruction documentary, cold blue control-room lighting,
sharp shadows, on-screen timeline graphics, steady tripod camera,`.

**Open with this card, held 3 seconds, and keep the corner tag on every shot of the first half:**
`DRAMATISED RECONSTRUCTION · A HYPOTHETICAL EVENT · NOT BASED ON A REAL INCIDENT`

| # | Time | Picture | Sound | Text |
|---|---|---|---|---|
| 1 | 0:00–0:04 | The disclaimer card, white on black. | Low drone. | (disclaimer above) |
| 2 | 0:04–0:09 | A quiet small office at night, one desk lamp on, a computer screen glowing. | Ventilation hum. **N:** "It was an ordinary Tuesday night. Nothing was supposed to happen." | `01:58 AM` |
| 3 | 0:09–0:15 | A tired developer (original side character, not Aru) asks an AI to "clean up old files to free space". Code begins writing itself on screen, line after line. | Typing, then the soft rattle of generated text. **N:** "The AI wrote a script in four seconds. Forty lines. Nobody read them." | `02:13 AM` |
| 4 | 0:15–0:20 | Timeline bar at the bottom of the frame, a red marker sliding to 02:14. Close on the Enter key being pressed. | Click. **N:** "At 02:14, the code was run." | `02:14 AM` |
| 5 | 0:20–0:25 | Close on the code: one line glows red. A folder path that is one level too high. | A sharp tone. **N:** "Line twenty-seven pointed at the wrong folder. One level too high." | |
| 6 | 0:25–0:31 | Wide control-room style view of the file system as a glowing city map. Districts start going dark, block by block. | Alarm begins, slow. **N:** "Within ninety seconds, it had deleted years of client work." | `02:15 AM` |
| 7 | 0:31–0:36 | The developer stares, frozen, face lit red. Hands off the keyboard. | Alarm louder. **N:** "There was no undo. There was nothing between the code and the computer." | |
| 8 | 0:36–0:42 | Investigation table: three cards laid out under a lamp: "WRITTEN BY AI", "NOT REVIEWED", "RAN WITH FULL ACCESS". | Alarm cuts. Drone. **N:** "Investigators found three causes. Only the last one was fatal." | `FINDINGS` |
| 9 | 0:42–0:47 | Close on the third card, "RAN WITH FULL ACCESS", a red circle drawn around it. | **N:** "The code had the same power as the person who ran it." | |
| 10 | 0:47–0:52 | Black. | Silence. | `Now replay the same night.` |
| 11 | 0:52–0:58 | Same office, same lamp. But on the desk, a cube of periwinkle light sits beside the computer, softly humming. [NOX] stands quietly in the corner. | The same ventilation hum. **N:** "Same request. Same AI. Same forty lines." | `02:13 AM · REPLAY` |
| 12 | 0:58–1:04 | The generated code flows off the screen as glowing lines and is drawn into the cube. The cube's walls seal with a deep metallic thunk. | **N:** "This time, the code ran inside a sandbox: a sealed room built by the operating system itself." | |
| 13 | 1:04–1:10 | Inside the cube: the red line 27 fires and hits the cube's wall, sparking harmlessly. Outside, the file-system city stays fully lit. | Muffled impact. **N:** "Line twenty-seven still pointed at the wrong folder. It could not reach it." | `02:14 AM` |
| 14 | 1:10–1:15 | Inside the cube, a tiny glowing command `rm -rf /` bounces off the wall and falls apart as confetti. | A small, almost comic pop. | |
| 15 | 1:15–1:21 | The developer looks at the screen: a calm card showing what the code tried to do and that it was stopped. | **N:** "The damage stayed inside the room. The person saw what it tried to do." | |
| 16 | 1:21–1:27 | Wide: a different, older computer with no sandbox. The cube flickers and does not appear. [NOX] steps forward and raises a hand: a shield of light across the screen. | **N:** "And on a computer where no sandbox exists?" | |
| 17 | 1:27–1:32 | Close on [NOX]. | **NOX:** "Then I don't run it." | `No sandbox, no run.` |
| 18 | 1:32–1:38 | The investigation table again, but now the three cards are joined by a fourth, periwinkle: "CONTAINED". | Strings rise, the first warm music in the trailer. **N:** "The AI wrote the code. It never got the keys." | |
| 19 | 1:38–1:44 | Time-lapse: the office lamp switches off, morning light fills the room, the file city glowing, intact. | Morning birds. **N:** "Nothing happened that night. That was the point." | `07:00 AM` |
| 20 | 1:44–1:50 | Black. Title. | Drone resolves to one clean note. | `PRIMNOX` · `How the Machine Thinks` · `Episode 4: The Code That Writes Itself` |

**True-claim check:** code runs in a Windows AppContainer or in bubblewrap on Linux, and where neither exists it is refused
(`PRIMNOX2_ALLOW_UNSANDBOXED=1` is a developer override, not shown). The incident is labelled hypothetical on screen.

---

## Script 5 · THE HAND ON THE MOUSE (sports docuseries)

**Story:** the history of machines beating us at our own games, up to the day the machine picked up the mouse, and the person kept the whistle.
**Narrator:** energetic play-by-play commentator in the action, quiet in the interview chairs. **Music:** building drums, crowd swell, cut dead on the whistle.
**Style prefix:** `cinematic anime, sports documentary, dramatic slow motion, stadium lighting, lens flares,
broadcast graphics, high contrast,`. Past matches in black-and-white with grain.

| # | Time | Picture | Sound | Text |
|---|---|---|---|---|
| 1 | 0:00–0:05 | Black-and-white: a hushed hall, a chessboard under a single spotlight, a silhouetted player opposite a computer terminal. | Murmuring crowd. **COMMENTATOR:** "Ladies and gentlemen, history is about to be made." | `1997 · NEW YORK` |
| 2 | 0:05–0:10 | Slow motion: a chess piece set down on the board. The player's silhouette leans back. | Thud. Crowd gasps. **COMMENTATOR:** "For the first time, a machine has beaten the world chess champion in a match." | |
| 3 | 0:10–0:16 | Black-and-white: a Go board in a bright hall, a silhouetted player, a person placing stones for the machine. | Quiet clicks. | `2016 · SEOUL` |
| 4 | 0:16–0:22 | Slow-motion close: a single black stone placed on an unusual point. The commentary booth stares in disbelief. | Total silence, then a stunned murmur. **COMMENTATOR:** "Move 37. Nobody would play that. Nobody human." | `MOVE 37` |
| 5 | 0:22–0:28 | The human player's silhouette, hand on chin, then placing a stone of his own with quiet force. | Drum hit. **COMMENTATOR:** "And two games later, he answers with a move of his own. Move 78." | `MOVE 78` |
| 6 | 0:28–0:34 | Interview chair, colour: [ARU] seated under soft light, plain background, talking to an off-screen interviewer. | Room tone. **ARU:** "Those were games. A board, some pieces. Rules everybody knew." | `ARU · DEVELOPER` |
| 7 | 0:34–0:38 | Close on [ARU]. | **ARU:** "Then the field got a lot bigger." | |
| 8 | 0:38–0:44 | Colour, stadium-scale: a giant desktop screen as a playing field under floodlights, windows as players, the cursor as the ball. | Drums build. **COMMENTATOR:** "Today, the machine doesn't just play the game. It plays on *your* computer." | `TODAY · YOUR DESK` |
| 9 | 0:44–0:50 | Slow motion: the cursor moves on its own across the field. The edges of the screen glow periwinkle. [NOX] stands on the sideline, hand raised like a quarterback calling a play. | Crowd rising. **COMMENTATOR:** "It sees the screen. It decides. It clicks." | |
| 10 | 0:50–0:55 | Broadcast-style graphics over the play: a banner at the top of the screen. | **COMMENTATOR:** "And everybody in the stadium can see who has the ball." | Banner: `Primnox is using your mouse and keyboard · hold Esc to stop` |
| 11 | 0:55–1:01 | Fast montage: windows opening, a spreadsheet filling, a report being saved. Replay graphics, arrows, slow-motion freeze frames. | Drums at full pace. **COMMENTATOR:** "Open the sheet. Fill the column. Save the report. What a run!" | |
| 12 | 1:01–1:06 | A file-renaming play: hundreds of file names lined up. Before it moves, a full list of every change pops up on screen, like a referee's review. | A whistle-like chime. **COMMENTATOR:** "Hold on, it's going to review!" | |
| 13 | 1:06–1:11 | [ARU] in the player-cam view at her desk, reading the list, then clicking "Approve". The files cascade into their new names. | Crowd cheers. **COMMENTATOR:** "Every change shown in full. She signs off. Clean play." | |
| 14 | 1:11–1:15 | Interview chair: [ARU]. | **ARU:** "It's good. Really good. But it's my computer." | |
| 15 | 1:15–1:21 | Back on the field: the cursor heads somewhere [ARU] didn't expect. She sits up, hand moving to the keyboard. | Drums escalate; tension strings. **COMMENTATOR:** "Wait, where's it going? She's seen something!" | |
| 16 | 1:21–1:26 | Extreme slow motion: [ARU]'s finger presses down on the Esc key, and holds. | Heartbeat. **COMMENTATOR:** "She's holding Escape…" | |
| 17 | 1:26–1:30 | Everything freezes: the cursor, the windows, the glow fades out. | A referee's whistle. Instant total silence: music, crowd, everything. | |
| 18 | 1:30–1:36 | [NOX] on the field, in the stillness, lowers its hand and bows to [ARU]. | Silence holds. **NOX:** "Your machine. Your call." | |
| 19 | 1:36–1:42 | Interview chair: [ARU], a small smile. | **ARU:** "Machines beat us at chess. At Go. Fine. But this one gives me the whistle." | |
| 20 | 1:42–1:48 | Black-and-white Go board, the colour periwinkle slowly bleeding into one stone. | Quiet piano. **N:** "The question was never whether machines could win." | |
| 21 | 1:48–1:55 | Black. Title. | **N:** "It was who holds the whistle." Single drum hit. | `PRIMNOX` · `How the Machine Thinks` · `Episode 5: The Hand on the Mouse` |
| 22 | 1:55–2:00 | Small text under the title. | | `Desktop control is experimental.` |

**True-claim check:** desktop control is experimental and Windows-only. The screen edge glows, the label in shot 10 is the
real `glow.LABEL` text, and *holding* Esc (not a tap) stops it. File changes are shown in full and approved before they run.
Don't show it releasing control when she grabs the mouse: that doesn't ship yet. Deep Blue (1997, New York) and AlphaGo vs.
Lee Sedol (2016, Seoul, Moves 37 and 78) are public record. Real players stay silhouettes, never named in captions as portraits.
