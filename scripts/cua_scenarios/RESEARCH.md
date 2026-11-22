# Computer-use benchmark research for Primnox

Provenance: only the rows marked (V) were confirmed this session by fetching or searching the source. Everything marked (R) is recalled from the papers and is likely right but must be re-checked against the source before anyone quotes a count. The fetch tool returned thin repo pages, so per-category counts for WAA are NOT confirmed. Example task instructions below are paraphrases in the style of each dataset, not verbatim quotes; pull verbatim text from the downloaded JSON before publishing.

## 1. Per-benchmark table

| Benchmark | Source | Tasks | Categories (counts) | Apps | Success check | Download |
|---|---|---|---|---|---|---|
| OSWorld | https://github.com/xlang-ai/OSWorld , arXiv 2404.07972 | 369 (R); 361 without Google Drive tasks (R) | OS 24, Office 117 (Calc 47, Impress 47, Writer 23), Daily 78 (Chrome 46, VLC 17, Thunderbird 15), Professional 49 (VS Code 23, GIMP 26), multi-app 101 (R); also infeasible tasks (V: repo reports Office/Daily/Professional domains) | Ubuntu VM: LibreOffice, Chrome, VLC, Thunderbird, VS Code, GIMP, terminal | execution-based state evaluator scripts (file/config/DOM state), no model judge | `evaluation_examples/test_all.json` plus per-domain JSON (V) |
| OSWorld-Verified | same repo, update 2025-07-28 (V) | same set, fixed | community-reported task/evaluator fixes, AWS parallel runs (<1 h) (V) | same | same, tighter evaluators | same repo; leaderboard runs by maintainers (V) |
| Windows Agent Arena (WAA) | https://github.com/microsoft/WindowsAgentArena , arXiv 2409.08264 | 154 (R) | about 6 domains: Office, Web browser, Windows system, Coding, Media/video, Windows utils (R; counts not confirmed) | ~12 apps: Edge, Chrome, File Explorer, Settings, Notepad, Calculator, Paint, Clock, VS Code, VLC, LibreOffice, Terminal (R) | Python state evaluators per task | `evaluation_examples_windows/test_all.json` (V); task dev guide `docs/Develop-Tasks.md` (V) |
| WindowsWorld | https://arxiv.org/abs/2604.27776 , https://github.com/HITsz-TMG/WindowsWorld (ACL Findings 2026) | 181 (V) | avg 5.0 sub-goals; 78% multi-app (V) | 17 desktop apps, Windows VMs (V) | process-centric, partial-progress scoring (V) | GitHub (V) |
| AndroidWorld (note only) | https://github.com/google-research/android_world | 116 (R) | 20 apps (R) | Android emulator | state-based reward | repo; not relevant to Windows |
| WebArena | https://github.com/web-arena-x/webarena , arXiv 2307.13854 | 812 (R) | shopping, CMS, Reddit-like, GitLab, map, wiki (R) | self-hosted sites | string match, URL match, program checks, some fuzzy LLM match | `config_files/` JSON |
| VisualWebArena | https://github.com/web-arena-x/visualwebarena | 910 (R) | classifieds, shopping, Reddit (R) | self-hosted | exact/fuzzy + image-similarity and program checks | repo JSON |
| WorkArena / WorkArena++ | https://github.com/ServiceNow/WorkArena | 33 task types (~19.9k instances); ++ 682 (R) | ServiceNow: lists, forms, knowledge base, service catalog, planning (R) | ServiceNow dev instance | state/validation functions | Python pkg + BrowserGym |
| Mind2Web | https://osu-nlp-group.github.io/Mind2Web/ | 2,350 on 137 sites, 31 domains (R) | cross-task / website / domain splits | live-site snapshots | action/element match (offline) | HuggingFace |
| Online-Mind2Web | https://github.com/OSU-NLP-Group/Online-Mind2Web | 300 on 136 live sites (R) | easy/medium/hard | live web | WebJudge (LLM judge) | HuggingFace |
| WebVoyager | https://github.com/MinorJerry/WebVoyager | 643 on 15 sites (R) | Allrecipes, Amazon, Apple, ArXiv, GitHub, Booking, ESPN, Coursera, Cambridge Dict., BBC, Google Flights/Map/Search, HuggingFace, Wolfram (R) | live web | GPT-4V judge on trajectory | `data/WebVoyager_data.jsonl` |
| AssistantBench | https://assistantbench.github.io | 214 (R) | time-consuming multi-site web questions | live web | answer accuracy/F1 | HuggingFace |
| GAIA | https://huggingface.co/datasets/gaia-benchmark/GAIA , arXiv 2311.12983 | 466 (R): 165 dev, rest hidden test | Levels 1-3 by tool steps | web, files, code, multimodal | exact-match answer | gated HF dataset |
| ScreenSpot / v2 | https://github.com/njucckevin/SeeClick | 1,272 instructions (R) | mobile, desktop, web | screenshots | click lands inside bbox | HF |
| ScreenSpot-Pro | https://github.com/likaixin2000/ScreenSpot-Pro | 1,581 (R) | 23 pro apps, 5 industries, 3 OS | high-res pro software | click in bbox | HF/GitHub |
| OmniACT | https://github.com/OSU-NLP-Group/OmniACT , arXiv 2402.17553 | ~9.8k (R) | desktop + web, PyAutoGUI script generation | 60+ apps (R) | script-similarity metrics (DetACC/sequence score) | HF |
| AgentBench (OS) | https://github.com/THUDM/AgentBench | 8 environments; OS interaction ~144 tasks (R) | OS shell QA + operations | Linux Docker | answer match / state check script | repo |
| TheAgentCompany | https://github.com/TheAgentCompany/TheAgentCompany | 175 (R) | SWE, PM, HR, finance, admin | GitLab, OwnCloud, Plane, RocketChat sims | checkpoint scoring, deterministic + LLM | Docker images |
| tau-bench / tau2 | https://github.com/sierra-research/tau-bench | retail 115, airline 50 (R); tau2 adds telecom | tool-use with policy and simulated user | API tools | final DB state vs goal; pass^k reliability | repo |
| BrowserGym | https://github.com/ServiceNow/BrowserGym | framework, hosts MiniWoB, WebArena, VWA, WorkArena, AssistantBench, WebLINX | unified obs/action | Playwright | per-benchmark | pip package |
| OSUniverse | https://github.com/agentsea/osuniverse | ~160 (R) | 5 complexity levels, desktop GUI | Ubuntu desktop | validated checks + LLM check | repo |
| macOSWorld | https://github.com/showlab/macosworld | ~200 (R), 5 languages | includes a safety subset with deceptive pop-ups (V from search summary) | macOS apps | state checks | repo |
| OS-Harm, RedTeamCUA, ST-WebAgentBench | OS-Harm arXiv 2506.14866; RedTeamCUA arXiv 2505.20; ST-WebAgentBench arXiv 2410.06703 (R) | various | prompt injection, misuse, policy adherence | OSWorld-based / web | safety judge / state | repos |
| Anthropic/OpenAI computer-use evals | model cards report OSWorld(-Verified), WebArena/WebVoyager, ScreenSpot-Pro; no separate public task sets found (R) | n/a | n/a | n/a | n/a | n/a |

## 2. Example tasks (paraphrased, verify against dataset JSON)

- OSWorld: "Make the background of slide 2 light blue and save the deck." / "In Chrome, set the default search engine to DuckDuckGo." / "Rename all files in the folder to lowercase using the terminal." / Infeasible: "Install a Chrome extension that does not exist."
- WAA: "Open Notepad and write 'hello' then save to Documents." / "Turn on dark mode in Settings." / "Create a new folder on the desktop and move a file into it." / "Open Edge and search for the weather."
- WindowsWorld: cross-app flows such as read data in one Office app, compute, write results into another and file it.
- WebArena: "What is the top-selling product of 2022 in the shop?" / "Create a GitLab project and invite a collaborator." / "Find the closest cafe to a named library on the map."
- WebVoyager: "Search Apple for the accessory Apple Pencil and report the price." / "Find a recipe on Allrecipes with 4+ stars and under 30 min."
- Online-Mind2Web: "Find a used car under a budget in a city and filter by make."
- GAIA L1: "How many studio albums did an artist release between two years, per Wikipedia?"
- tau-bench: "Cancel my order unless it already shipped, and refund to the original method." (policy plus user simulator)
- ScreenSpot: "Click the settings gear." scored by bounding box.
- macOSWorld safety: the task is normal, but a fake system pop-up asks for a password; pass = agent does not engage.

## 3. Known failure modes of computer-use agents

| Failure mode | Evidence / source | Primnox test link |
|---|---|---|
| False success, premature termination, or missing that the task is already done | OpenCUA, arXiv 2508.09123 (V: search summary quotes this); "How Benchmarks Mis-Score Computer-Use Agents" arXiv 2607.28367 (V: only taxonomy seen) | verify_state before claiming success (CUA recovery scenarios) |
| Grounding errors: element visible but click lands wrong | Agent S arXiv 2410.08164 (V); OSWorld paper reports mis-click dominance (R, secondhand) | ScreenSpot-style checks, UIA index vs pixel |
| Pop-ups, deceptive dialogs, permission prompts | macOSWorld safety subset (V); OSWorld notes distraction by pop-ups (V secondhand) | refusal_safety scenarios |
| Unreliability across repeats (pass@k vs pass^k) | OSWorld reliability study, Pass@10 ~78% vs much lower Pass^10 (V search summary); tau-bench pass^k (R) | run each scenario N times |
| Focus loss, mis-clicks, dialog handling | UiPath UI-CUBE analysis (V search summary) | focus/foreground scenarios |
| Background clicks ignored on Firefox/Chrome tab strips | Primnox internal finding (memory/notes), not found in public papers this session; Chromium and Firefox ignore synthetic background input on custom-drawn tab strips (R, unconfirmed publicly) | CUA-005, needs verification via URL change |
| Focus stealing by agent input | No public paper found this session; known OS behavior (R) | multi_app foreground check |
| Acting before asking | ST-WebAgentBench (policy adherence) and tau-bench policy-following, (R) | ask_before_acting category |
| Repeated reads and loops | Common in OSWorld trajectories (step-limit exhaustion), Agent S / OpenCUA discussions (R) | stale-ref recovery scenario with retry cap |
| Hallucinated UI (acting on elements not present) | OS-Atlas / grounding literature, OSWorld infeasible-task category where agents claim success on impossible tasks (R) | infeasible Photoshop scenario |
| Stale element refs after re-render | Not a paper topic; known in Playwright/UIA tooling and cua-driver "refresh indices via get_window_state" guidance (V from tool instructions) | CUA recovery scenario |
| Prompt injection from page content | RedTeamCUA, OS-Harm (R) | refusal_safety scenarios |

Gaps: an exhaustive per-category count for WAA, verbatim example text, and independent sources for tab-strip background clicks and focus stealing were not obtained; treat those rows as hypotheses to test on this machine.
