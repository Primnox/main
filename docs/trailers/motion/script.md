# "Put it on your desk": the launch film

53 seconds, 1920x1080, 60 fps, 120 bpm. No voice: the words on screen are the script.
The look is the app's own: pitch black, five solid colours, DM Sans, and tiles that open to fill the window.

| Time | On screen | Words |
|---|---|---|
| 0:00 | The composer on black. Someone types, pauses, gives in. | I'm opening a bakery on Saturday. / Help. |
| 0:04 | One colour a beat, each with the app's own line drawing. | Slides. The costs. An app. The code. Done. |
| 0:06 | The five colours settle into the desk, then fold into the mark. | Primnox / A personal AI that lives on your own computer. |
| 0:10 | The real chat, then the real slides, then the slides full screen. | Ask for slides. / Get slides. |
| 0:16 | The real sheet. Flour goes from 4 to 6, and ₹19,960 becomes ₹22,260. | Change a number. / The total follows. |
| 0:21 | The real order counter, tapped on the beat. | Need an app? / It makes the app. / And it runs right there. |
| 0:25 | A real Code session. The pointer presses Run. | It writes the code. / You say when it runs. / Both tests pass. |
| 0:31 | June's mill is struck out. | Tell it once. / It remembers, and notices when things change. |
| 0:35 | Names, addresses and streets flip to placeholders. | What you type / What leaves / Not perfect yet. In our own hard tests, about 1 detail in 5 still got through. |
| 0:40 | The house. | Or use a model on your own computer. / Then the chat stays there too. |
| 0:43 | Pull back from one tile to the whole desk. | Everything you're working on, on one desk. |
| 0:48 | The mark. | Primnox / Put it on your desk. / primnox.tech / Free while it's in testing. Windows 10 and 11. |

Meera and the bakery are made up. The screens are the real app, photographed at 3x; a scripted stand-in
gave the model's replies so every take matched. The till's bug, its fix and its passing tests are real.
The music and effects are written in `score.py`; nothing is sampled.

Preview: `python3 -m http.server` here, then open `launch.html`. Render: `node render.mjs out.mp4`.
