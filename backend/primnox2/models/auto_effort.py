"""How hard to think about a request nobody chose an effort for.

"auto" used to mean the model's own default for everything: renaming a variable was thought about as long
as moving a project to another framework. Rules, not a model, because a wrong guess has to be cheap and
explainable: only a request that is plainly small gets less, only one that is plainly big gets more, and
everything between is left to the model as before.

Not used where the person chose: a session's or chat's own effort, "think hard" in the message, or
Settings' thinking switch for a model on this computer (gateway.effort_for_request sees to that).
"""
from __future__ import annotations

import re

SMALL_WORDS = 30
LONG_WORDS = 250
MANY_FILES = 4

# A change that says all there is to say, or a question with its answer lying in one place.
_SMALL_CODE = re.compile(
    r"^(?:please |can you |could you |just )*(?:rename|reword|bump|reformat|format|re-?indent|sort (?:the )?imports"
    r"|fix (?:the |a |this |that )?(?:typo|spelling|indentation|wording)|remove (?:the |this |that )?(?:unused|trailing|blank|console\.logs?)"
    r"|(?:change|set|make) (?:the )?(?:\w+ ){0,3}(?:text|label|title|colou?r|font|padding|margin|version|name)\b"
    r"|add (?:a )?(?:comment|docstring|newline)|where (?:is|are)|which file|what (?:is|does) (?:the )?\S+(?: do)?\??$"
    r"|show me|list|commit|git (?:status|log|diff))\b", re.I)
_SMALL_CHAT = re.compile(
    r"^(?:please |can you |could you |just )*(?:translate|rephrase|reword|fix (?:the |my )?(?:grammar|spelling|typos?)"
    r"|make (?:it|this) (?:shorter|longer|friendlier|more \w+)|shorten|proofread)\b"
    r"|^(?:hi|hey|hello|thanks|thank you|good (?:morning|evening|night)|ok(?:ay)?|cool|great)\b[\s\w,!.]{0,20}$", re.I)
_BIG = re.compile(
    r"\b(?:refactor|re-?architect|redesign|rewrite|migrat\w+|port (?:it|this|the \w+) to|across (?:the|every|all)"
    r"|(?:every|all) (?:the )?(?:files?|modules?|endpoints?|components?|tests)|race condition|deadlock|memory leak"
    r"|intermittent\w*|flaky|sometimes fails|root cause|why\b.{0,80}\b(?:fail|slow|crash|wrong|hang)\w*"
    r"|prove|derive|trade-?offs?|step by step plan|plan (?:out|the|a|an|how))\b", re.I | re.S)
_FILE = re.compile(r"(?<![\w/.\\-])[\w./\\-]*\w\.(?:py|tsx?|jsx?|mjs|css|html|rs|go|java|kt|swift|rb|php|cs|cpp|cc|c|h|sql|ya?ml|toml|json|md)\b", re.I)


def choose(text: str, *, code: bool, mode: str | None = None) -> str | None:
    """"low", "medium", or None for the model's own default."""
    text = (text or "").strip()
    words = len(text.split())
    if code and mode == "plan" and words > 3:
        return "medium"                 # a plan is the thinking
    if _BIG.search(text) or words >= LONG_WORDS or (code and len(set(_FILE.findall(text))) >= MANY_FILES):
        return "medium"
    small = _SMALL_CODE if code else _SMALL_CHAT
    # One sentence. "Rename x to y, then work out why the tests fail" is two jobs.
    if words <= SMALL_WORDS and "\n" not in text and small.search(text) and not re.search(r"\b(?:then|and also|why|how)\b", text, re.I):
        return "low"
    return None
