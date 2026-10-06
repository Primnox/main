# The 43 UI / design resources, checked (2026-09-23)

Purpose: decide what a "design reference DB" for the deck builder can actually be built from. Each resource was checked online for four things: does it exist, what licence, what size, and whether it has anything usable for slides. **Nothing has been downloaded.**

Primnox is a product (BSL licence), so "non-commercial only" rules a source out.

## Summary

| Verdict | Count | Resources |
|---|---|---|
| Real, permissive, small: **worth downloading** | 12 | UICrit, Enrico, Screen Annotation, RICO Semantics, ScreenQA, Widget Caption, UICaption, Figma SDS, Astryx, Uiverse (galaxy), shadcn/ui, Magic UI |
| Real, but huge (≥ 6 GB) or awkward terms: sample only, if at all | 12 | RICO full (6 GB screens + 6 GB traces + 214 GB animations), WebSight (317 GB), WebUI (550 GB), MobileViews (600K–1.2M screens), AMEX (104K hi-res), ShowUI-web, Unified GUI detection, Grida ui-dataset, Top App Bar, EGFE (300 public samples; training set on request), Screen2Words (no licence stated) |
| **Excluded: non-commercial licence** | 1 (2 names) | MoGUI and MoCon (CC BY-NC-SA 4.0), including #39's navigation graphs |
| Real, but tools or specs, not data | 9 | Monet registry (licence not stated), BuildY UI, UI Lab, Aurora (several unrelated projects share the name), UI Toolkit MCP, Nerio, OpenUI (several projects share the name), OpenUI Platform (openui.live), WebGenerator (a dataset generator) |
| **Not found, likely invented by the chatbot** | 6 (+1 weak) | "xlelords WebUI", "GUI-Datasets" (as named), "Magic Patterns Catalog", "Better Design", "Layout Context", "Prescriptive"; "AtomBlock-WebUI" only appears in one aggregator blurb |

The list's own header said "37 resources". Counting its numbered entries gives 43, of which **about 36 are real**.

## Detail

| # | Resource | Real? | Licence | Size | Slide-relevant content |
|---|---|---|---|---|---|
| 1 | RICO | yes | Custom terms: user indemnifies UIUC; screenshots may be copyrighted | screens+hierarchies 6 GB; traces 6 GB; animations 214 GB; semantic screenshots 150 MB; layout vectors 8 MB | Layout geometry of 66k mobile screens. Weak for slides (portrait phone UI) |
| 2 | Enrico | yes | MIT (repo); images are RICO's | ~120 MB (1,460 screens, wireframes, hierarchies) | 20 design topics and clean wireframes; a good small layout-pattern set |
| 3 | Grida ui-dataset | yes | not stated | 20k+ screenshots | Button detection; not slides |
| 4 | WebSight | yes | CC BY 4.0 | 317 GB (823k–2M synthetic pages) | Synthetic HTML landing pages; sections resemble slides. Only a streamed sample is practical |
| 5 | WebUI | yes | Custom (CMU): indemnify; screenshots may be copyrighted | 550 GB | Real web layouts; terms too heavy for a product |
| 6 | MobileViews | yes | MIT | 600K–1.2M screens + hierarchies | Mobile; not slides |
| 7 | AMEX | yes | CC BY 4.0 | 104K hi-res screenshots (split zips) | Agent grounding; not slides |
| 8 | MoGUI / MoCon | yes | **CC BY-NC-SA 4.0: non-commercial, excluded** | 2.6M screens | n/a |
| 9 | ShowUI-web | yes | Apache 2.0 | 22K screenshots | Grounding; not slides |
| 10 | AtomBlock-WebUI | unverified | ? | ~9.7k (per one aggregator) | Detection |
| 11 | xlelords WebUI | **not found** | | | |
| 12 | GUI-Datasets | **not found as named** | | | Similar lists exist (awesome-ai-for-gui-agents, Computer-Browser-Phone-Use-Agent-Datasets) |
| 13 | EGFE | yes | repo MIT; data licence not stated | 300 public samples (Zenodo 8022996); 4.6k on request | Designer-made Sketch/Figma layer trees: the closest thing to real design files |
| 14 | Screen Annotation | yes | CC BY 4.0 | text annotations (images are RICO's) | Element type, position, text |
| 15 | RICO Semantics | yes | CC BY-SA 4.0 (share-alike) | ~500k annotations | Component/icon semantics |
| 16 | Unified GUI detection | yes | Zenodo (derivative of RICO + WebUI) | 105k images | Detection |
| 17 | Top App Bar | yes | Zenodo, not checked | 4,228 images | Mobile app bars; not slides |
| 18 | WebGenerator | yes (a tool) | SoftwareX 2022 | n/a | Generates synthetic UIs |
| 19 | Monet registry | yes | **not stated** | 540–1,000 React components, 250 landing pages | Landing-page sections (hero, stats, CTA) map well onto slide layouts, *if* the licence allows |
| 20 | shadcn/ui | yes | MIT | small | Components; not slides |
| 21 | Magic UI | yes | MIT | small | Animated components; motion references |
| 22 | Uiverse (+ MCP) | yes | Components MIT; MCP Apache 2.0 | 3,800 components | Small visual pieces |
| 23 | BuildY UI | yes | not checked | | Registry tool |
| 24 | UI Lab | yes | not checked | 40 components + registry + MCP | |
| 25 | Aurora | yes (several unrelated projects) | varies | | The list didn't say which one |
| 26 | UI Toolkit MCP | yes (a tool) | not checked | | Token extraction and component generation |
| 27 | Magic Patterns Catalog | **not found** | | | Magic Patterns (the company) is real |
| 28 | Figma SDS | yes | MIT (code); CC BY 4.0 (UI kit) | small | A reference token and component structure |
| 29 | Nerio | yes | not checked | | AI-readable design system |
| 30 | Better Design | **not found** | | | |
| 31 | Layout Context | **not found** | | | |
| 32 | ScreenQA | yes | CC BY 4.0 | 86K QA pairs | Text |
| 33 | UICaption (Microsoft) | yes | not checked | 114K images, 134K captions | Functional captions |
| 34 | RICO-SCA / Widget Captioning | yes | CC BY 4.0 | text | Widget descriptions |
| 35 | Screen2Words | yes | **not stated** | text | Screen summaries |
| 36 | Prescriptive | **not found** | | | |
| 37 | RICO interaction traces | yes (part of RICO) | RICO terms | 6 GB | Not slides |
| 38 | RICO animations | yes (part of RICO) | RICO terms | 214 GB of GIFs | Transition references only |
| 39 | MoGUI navigation graphs | yes (part of MoGUI) | **non-commercial** | | Excluded |
| 40 | UICrit | yes | CC BY 4.0 | small CSV: 11,344 critiques of 1,000 screens, with boxes and ratings | **Directly useful**: real critique language and what reviewers flag, for the deck checker's rules |
| 41 | OpenUI | yes (several projects share the name) | varies | | Spec and generators |
| 42 | OpenUI Platform | yes (openui.live) | not checked | | Local-first UI sandbox; OUI-1 model |
| 43 | Astryx (Meta) | yes | MIT | 150+ components + patterns | Foundations and patterns: layout grammar |

## What this means for decks

- **Nearly everything real here is phone or web UI, not slides.** The slide-relevant signal is:
  - layout composition (Enrico wireframes, EGFE design trees, WebSight / Monet landing sections);
  - critique rules (UICrit);
  - design-system grammar (Astryx, Figma SDS).
- **A local 6–9B model can't look at screenshots usefully at runtime.** What it can use is:
  - small structured records (layout patterns with slot geometry);
  - text rules (critiques turned into checks);
  - a lookup that picks the closest pattern for a slide's content.

## Sources

- **Datasets:**
  - RICO: https://interactionmining.org/rico, with terms at https://interactionmining.org/archive/rico/copyright.txt
  - Enrico: https://github.com/luileito/enrico
  - WebSight: https://huggingface.co/datasets/HuggingFaceM4/WebSight
  - WebUI: https://github.com/js0nwu/webui (terms in COPYRIGHT.txt) and https://huggingface.co/datasets/biglab/webui-all
  - MobileViews: https://huggingface.co/datasets/mllmTeam/MobileViews
  - AMEX: https://huggingface.co/datasets/Yuxiang007/AMEX
  - MoGUI / MoCon: https://github.com/OpenDFM/MoGUI-and-MoCon (LICENSE)
  - ShowUI-web: https://huggingface.co/datasets/showlab/ShowUI-web
  - EGFE: https://github.com/test2975/EGFE and https://zenodo.org/records/8022996
  - Unified GUI detection: https://zenodo.org/records/19195885
  - Top App Bar: https://zenodo.org/records/13207361
  - Grida: https://github.com/gridaco/ui-dataset
  - UICaption: https://github.com/microsoft/UICaption
- **Google research datasets:**
  - Screen Annotation: https://github.com/google-research-datasets/screen_annotation
  - ScreenQA: https://github.com/google-research-datasets/screen_qa
  - Widget Caption: https://github.com/google-research-datasets/widget-caption
  - Screen2Words: https://github.com/google-research-datasets/screen2words
  - RICO Semantics: https://github.com/google-research-datasets/rico_semantics
  - UICrit: https://github.com/google-research-datasets/uicrit
- **Design systems and component registries:**
  - Monet: https://github.com/monet-design/monet-registry
  - Uiverse MCP: https://github.com/Fabi-SPL/uiverse-mcp
  - BuildY: https://github.com/buildy-ui/ui
  - UI Lab: https://github.com/ui-lab-core/ui-lab
  - Aurora: https://github.com/dinglebear-ai/aurora
  - UI Toolkit MCP: https://glama.ai/mcp/servers/elsahafy/ui-toolkit-mcp
  - Figma SDS: https://github.com/figma/sds
  - Nerio: https://github.com/vpavlov-me/Nerio
  - Astryx: https://github.com/facebook/astryx
- **OpenUI projects:**
  - https://github.com/wandb/openui
  - https://github.com/thesysdev/openui
  - https://openui.live/
