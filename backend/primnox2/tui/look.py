"""The colours: the app's palettes (packages/ui palettes.ts) on its dark planes (fluent-theme.ts), one light, and the terminal's own."""
from __future__ import annotations

from textual.theme import Theme

PALETTES = {"lavender": ("#676CA3", "#8E95E1", "#C2C4EF"), "dusk": ("#7A4650", "#D9826C", "#F0B49A"), "mercury": ("#4A4D55", "#A9ACB4", "#E4E2DC"),
            "deepsea": ("#145A63", "#3FB8AE", "#A8EDE4"), "candlelight": ("#7A4A1E", "#E0A85C", "#F6D9A8")}
NAMES = {"lavender": "Lavender", "dusk": "Dusk", "mercury": "Mercury", "deepsea": "Deep sea", "candlelight": "Candlelight", "light": "Light", "ansi-dark": "Your terminal’s own, dark",
         "ansi-light": "Your terminal’s own, light"}
DEFAULT = "lavender"


def themes() -> list[Theme]:
    dark = [Theme(name=name, primary=main, secondary=deep, accent=light, foreground="#E6E6EA", background="#0E0E10", surface="#141416", panel="#1C1C20",
                  success="#7FC98F", warning="#E3B565", error="#E8837C", dark=True,
                  variables={"border": "#34343C", "border-blurred": "#26262C", "footer-key-foreground": main, "block-cursor-foreground": "#0E0E10",
                             "input-selection-background": f"{main} 35%", "scrollbar": "#2C2C33", "scrollbar-hover": deep, "scrollbar-active": main,
                             "scrollbar-background": "#0E0E10", "scrollbar-background-hover": "#0E0E10", "scrollbar-background-active": "#0E0E10"})
            for name, (deep, main, light) in PALETTES.items()]
    deep, main, _ = PALETTES["lavender"]
    return dark + [Theme(name="light", primary="#5B5F8F", secondary=main, accent=deep, foreground="#1D1D22", background="#FBFBFD", surface="#F3F3F7", panel="#E9E9F0",
                         success="#2E7D43", warning="#8A5A00", error="#B3261E", dark=False,
                         variables={"border": "#C9C9D4", "border-blurred": "#DEDEE6", "footer-key-foreground": "#5B5F8F", "scrollbar": "#D3D3DE", "scrollbar-background": "#FBFBFD",
                                    "scrollbar-background-hover": "#FBFBFD", "scrollbar-background-active": "#FBFBFD"})]


MARK = ("█▀█ █▀█ █ █▀▄▀█ █▄ █ █▀█ ▀▄▀", "█▀▀ █▀▄ █ █ ▀ █ █ ▀█ █▄█ █ █")

CSS = """
Screen { background: $background; }
#all { height: 1fr; }
#side { width: 32; height: 100%; max-height: 100%; background: $surface; padding: 1 1 0 1; border: none; scrollbar-size-vertical: 1; }
#side:focus { border: none; background: $surface; }
#side > .option-list--option-disabled { color: $foreground 45%; text-style: bold; }
#side > .option-list--option-highlighted { background: $foreground 8%; color: $foreground; text-style: none; }
#side:focus > .option-list--option-highlighted { background: $primary 30%; }
#main { width: 1fr; height: 1fr; }
#talk { height: 1fr; padding: 1 3 0 3; scrollbar-size-vertical: 1; }
#home { height: auto; padding: 2 0 1 0; }
.turn { height: auto; margin-bottom: 1; }
.you { background: $primary 16%; color: $foreground; padding: 0 2; margin: 0 0 1 0; border-left: outer $primary; width: auto; max-width: 100%; height: auto; }
Reply { padding: 0; margin: 0; background: transparent; }
Reply MarkdownFence { margin: 1 0; }
Reply MarkdownH1, Reply MarkdownH2, Reply MarkdownH3 { content-align: left middle; color: $accent; background: transparent; text-style: bold; margin: 1 0 0 0; padding: 0; }
Step { height: auto; color: $foreground 70%; padding: 0; }
Step:hover { color: $foreground; }
Step:focus { background: $primary 14%; color: $foreground; }
Step.last { margin-bottom: 1; }
.thinking { color: $foreground 50%; text-style: italic; padding: 0 0 0 2; margin-bottom: 1; height: auto; }
.note { color: $foreground 60%; height: auto; margin-bottom: 1; }
.settled { color: $foreground 60%; height: auto; }
.warn { color: $warning; height: auto; margin-bottom: 1; }
.wrong { color: $error; height: auto; margin-bottom: 1; }
.busy { color: $primary; height: 1; }
.foot { color: $foreground 40%; height: auto; }
.team { background: $warning 14%; border-left: outer $warning; padding: 0 2; margin-bottom: 1; height: auto; }
Ask { height: auto; background: $surface; border: round $warning; padding: 0 1; margin: 0 0 1 0; }
Ask:focus-within { border: round $primary; }
Ask .code { height: auto; max-height: 24; margin: 1 0; overflow-y: auto; }
Ask OptionList { height: auto; background: transparent; border: none; padding: 0; }
Ask OptionList:focus { border: none; background: transparent; }
Ask .hint { color: $foreground 50%; height: auto; }
#below { height: auto; padding: 0 3; }
#suggest { height: auto; max-height: 9; background: $panel; border: none; padding: 0 1; display: none; scrollbar-size-vertical: 1; }
#suggest.on { display: block; }
#waiting { height: auto; color: $foreground 55%; display: none; }
#waiting.on { display: block; }
#write { height: auto; max-height: 12; min-height: 3; border: round $border; background: $surface; padding: 0 1; scrollbar-size-vertical: 1; }
#write:focus { border: round $primary; }
#write .text-area--cursor-line { background: transparent; }
#write .text-area--placeholder { color: $foreground 40%; }
#bar { height: 1; color: $foreground 55%; padding: 0 1; margin-bottom: 1; }
Pick, Words, Changes, Say { align: center middle; background: $background 70%; }
.sheet { width: 84; max-width: 94%; height: auto; max-height: 80%; background: $surface; border: round $primary; padding: 1 2; }
.sheet .title { text-style: bold; color: $accent; margin-bottom: 1; height: auto; }
.sheet Input { border: none; background: $panel; margin-bottom: 1; height: 1; padding: 0 1; }
.sheet Input:focus { border: none; }
.sheet OptionList { height: auto; max-height: 20; border: none; background: transparent; padding: 0; scrollbar-size-vertical: 1; }
.sheet OptionList:focus { border: none; }
.sheet .hint { color: $foreground 50%; margin-top: 1; height: auto; }
.sheet .words { height: auto; max-height: 30; }
#changes { width: 96%; max-width: 96%; height: 90%; max-height: 90%; }
#changes Horizontal { height: 1fr; }
#changes OptionList { width: 38; max-height: 100%; height: 1fr; border-right: solid $border; padding-right: 1; }
#changes VerticalScroll { width: 1fr; padding: 0 0 0 2; }
"""
