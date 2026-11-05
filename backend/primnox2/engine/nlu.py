"""Understanding a message — intent, entities and the shape of the request.

Intents are scored by hand-written patterns, each with a weight saying how
sure that pattern is. The highest score wins; the runners-up are kept so the
engine can tell a confident read from a guess and ask when it is guessing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache

from . import emotion, intent_spec, spelling, weights
from .extract import EXPLICIT, extract
from .lexicon import COMPLIMENTS, INSULTS
from .text import content_words, keyset, normalize
from .timeparse import When, parse_when


def _rx(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p) for p in patterns]


_INSULT_WORDS = "|".join(re.escape(w) for w in INSULTS)
_COMPLIMENT_WORDS = "|".join(re.escape(w) for w in COMPLIMENTS)

# (intent, weight, patterns). Order breaks ties: earlier wins.
RULES: list[tuple[str, float, list[re.Pattern]]] = [
    ("reminder", 0.95, _rx(r"\bremind me\b", r"\bset (?:a |an )?(?:reminder|alarm|timer)\b",
                           r"\bdo not let me forget\b", r"\bping me\b")),
    ("continue", 0.95, _rx(r"\b(?:continue|pick up|resume|carry on|get back to|go back to)\b.*"
                           r"\b(?:where|left off|last time|we were|from before|yesterday)\b",
                           r"\bwhere (?:were we|did we (?:leave|stop))\b", r"\bleft off\b",
                           r"\bwhat (?:was|were) (?:i|we) (?:working on|doing|talking about)\b",
                           r"^(?:continue|resume|let us continue|carry on)\W*$")),
    ("plan_day", 0.95, _rx(r"\b(?:plan|organi[sz]e|schedule|sort out|structure|map out) "
                           r"(?:out )?(?:my |the |for )?(?:whole )?(?:day|today|morning|afternoon|evening)\b",
                           r"\bwhat should i (?:do|work on|focus on) (?:today|first|now|next)\b",
                           r"\bhow should i spend (?:my|the) (?:day|morning|afternoon|evening)\b",
                           r"\bwhat is my (?:plan|day|schedule) (?:for )?today\b",
                           r"\bhelp me (?:plan|organi[sz]e) (?:my |the )?day\b")),
    ("time", 0.95, _rx(r"\bwhat (?:time|day|date) is it\b", r"\bwhat is the (?:time|date|day)(?: today)?\b",
                       r"\bwhat is today(?:'s date)?\b", r"\bwhich day is it\b", r"\bcurrent time\b")),
    ("math", 0.95, _rx(r"^[\s\d.+\-*/x×÷^()%=?]*\d[\s\d.+\-*/x×÷^()%]*[+\-*/x×÷^%][\s\d.+\-*/x×÷^()%=?]*\d",
                       r"\b\d+(?:\.\d+)?\s*(?:%|percent) of \d",
                       r"\b(?:calculate|compute|evaluate|solve)\b\s*[-\d(]",
                       r"\b(?:what is|how much is|what are)\s+-?\d+(?:\.\d+)?\s*(?:plus|minus|times|"
                       r"multiplied by|divided by|over|to the power of|\+|-|\*\*|\*|/|x|×|÷|\^)\s*-?\d",
                       r"\b(?:square root|sqrt) of\s*\d", r"\b\d+(?:\.\d+)? (?:squared|cubed)\b")),
    ("forget", 0.92, _rx(r"\bforget (?:that|about|my|what|i|everything|it)\b",
                         r"\b(?:delete|remove|erase) (?:that|the|this|my) (?:memory|fact)\b")),
    ("remember", 0.9, _rx(EXPLICIT.pattern)),
    ("recall", 0.9, _rx(r"\bwhat (?:is|was|are) my (?!tasks|todos|to do|plan|schedule|calendar|agenda|projects?\b)\w+", r"\bwhat do i (?:like|love|hate|enjoy|do)\b",
                        r"\bwhat do you (?:know|remember) about me\b", r"\bdo you (?:remember|know) (?:my|me|what|who|where)\b",
                        r"\bwho am i\b", r"\bwhere do i (?:live|work|study)\b", r"\bwhat am i into\b",
                        r"\bwhat is my name\b", r"\btell me about (?:me|myself)\b")),
    ("task_add", 0.9, _rx(r"\b(?:add|put|create|make|new) (?:a |an )?(?:task|todo|to-do|to do)\b",
                          r"^(?:todo|to do|task)\s*[:\-]", r"\badd .+ to my (?:list|tasks|todo|to do list)\b")),
    ("task_list", 0.9, _rx(r"\b(?:what are|show|list|show me|what is on|read) (?:me )?my (?:tasks|todos|to-dos|"
                           r"to do list|list|todo list)\b", r"\bwhat do i (?:need|have) to do\b",
                           r"^(?:tasks|my tasks|todos)\W*$")),
    ("task_done", 0.9, _rx(r"\bmark .+ (?:as )?(?:done|complete|finished)\b", r"\b(?:cross|tick) (?:off|out)\b",
                           r"^(?:done|finished)\s*[:\-]\s*\w", r"\bi (?:finished|completed|did) (?:the |my )?task\b")),
    ("calendar_add", 0.92, _rx(r"\b(?:add|put|schedule|book) .+ (?:on|in|to|into) (?:my |the )?calendar\b",
                               r"\bschedule (?:a |an )?(?:meeting|call|session|appointment)\b")),
    ("calendar_list", 0.88, _rx(r"\bwhat (?:is|do i have) (?:on )?(?:my calendar|on today|on tomorrow|"
                                r"this week|coming up)\b", r"\b(?:check|show|open|read) my (?:calendar|schedule|agenda)\b",
                                r"\bany (?:meetings|events) (?:today|tomorrow|this week)\b")),
    ("insult", 0.88, _rx(rf"\b(?:you are|you|this bot|this is|you sound) (?:so |such an? |a |an |the )?"
                         rf"(?:{_INSULT_WORDS})\b", r"\bshut up\b", r"\bi hate you\b", r"^(?:you suck|useless|stupid bot)\W*$")),
    ("compliment", 0.85, _rx(rf"\b(?:{_COMPLIMENT_WORDS})\b")),
    ("decide", 0.92, _rx(r"\bshould i (.+?) or (.+?)\W*$", r"\bhelp me (?:decide|choose|pick)\b",
                         r"\bwhich (?:one )?(?:is better|should i (?:pick|choose|go with|get))\b",
                         r"^(.{2,40}?) or (.{2,40}?)\?$")),
    ("opinion", 0.86, _rx(r"\bwhat do you think\b", r"\byour (?:honest )?(?:opinion|take|thoughts|view)\b",
                          r"\bshould i\b", r"\bis it (?:a )?(?:good|bad|smart|dumb|stupid) idea\b",
                          r"\bdo you think\b", r"\bwould you (?:do|recommend|say)\b", r"\bthoughts\?\s*$",
                          r"\bam i (?:wrong|right|crazy|overthinking)\b",
                          r"\bi am (?:thinking|considering) (?:of|about)\b", r"\bi might\b.*\?$")),
    ("bored", 0.95, _rx(r"\bi am (?:so |really |very |super |kinda |kind of |bit |a bit |hella )*bored\b",
                        r"\bnothing to do\b", r"\bentertain me\b", r"\bi have (?:some )?free time\b",
                        r"^what (?:should|can|could) i do\W*$", r"\bwhat (?:should|can) i do (?:now|tonight|rn)\W*$",
                        r"^bored\W*$", r"\bi am boring myself\b")),
    ("creative_joke", 0.9, _rx(r"\b(?:tell|give) me (?:a |another )?joke\b", r"\bmake me laugh\b",
                               r"\bsay something funny\b", r"^(?:a )?joke\W*$", r"\bknow any jokes\b")),
    ("creative_poem", 0.9, _rx(r"\b(?:write|make|give me|compose) (?:me )?(?:a |an )?(?:short )?(?:poem|haiku|verse|"
                               r"rap|limerick)\b", r"\bpoem (?:about|on|for)\b")),
    ("creative_story", 0.9, _rx(r"\b(?:write|tell|make up) (?:me )?(?:a |an )?(?:short |tiny |quick )?story\b")),
    ("creative_names", 0.9, _rx(r"\b(?:name|names|title|titles) (?:ideas|suggestions|for)\b",
                                r"\bwhat should i (?:name|call)\b", r"\bhelp me name\b",
                                r"\bsuggest (?:a |some )?names?\b", r"\bcome up with (?:a )?names?\b")),
    ("creative_ideas", 0.84, _rx(r"\b(?:give me|any|some|suggest|need|got any) (?:good |fresh |new )?ideas\b",
                                 r"\bbrainstorm\b", r"\bideas (?:for|about|on)\b")),
    ("recommend", 0.86, _rx(r"\b(?:recommend|suggest)(?: me)? (?:a |an |some |any )?(?:good )?"
                            r"(?:movie|film|book|show|series|game|song|album|anime|podcast|recipe)s?\b",
                            r"\bwhat should i (?:watch|read|play|listen to|cook|eat)\b",
                            r"\bany (?:good )?(?:movie|book|show|game|song|anime) (?:recs|recommendations)\b")),
    ("plan_goal", 0.84, _rx(r"\b(?:make|create|give me|write|build|need) (?:me )?(?:a |an )?(?:plan|roadmap|"
                            r"schedule|strategy|checklist) (?:for|to)\b",
                            r"\bhelp me (?:plan|prepare|get started|start|organi[sz]e|structure|figure out how to)\b",
                            r"\bhow (?:do|can|should) i (?:start|begin|get started|prepare|learn|get better|get good)\b",
                            r"\bplan (?:a|an|my|the) (?!day\b)\w+", r"\bbreak (?:it|this|that) down\b",
                            r"\bwhere do i (?:start|begin)\b", r"\bsteps to\b")),
    ("project_status", 0.85, _rx(r"\bhow is (?:my |the )?(?:\w+ )?(?:project|progress)\b", r"^my projects\W*$",
                                 r"\bwhat am i working on\b", r"\b(?:show|list) (?:me )?my projects\b")),
    ("search", 0.9, _rx(r"^(?:search|google|look up|lookup|find)\b(?: for)? .+",
                        r"\b(?:search the web|search online|look it up|look online) (?:for )?",
                        r"\b(?:latest|current|today's|recent) (?:news|price|score|weather)\b",
                        r"\bweather (?:in|today|tomorrow)\b")),
    ("identity", 0.85, _rx(r"\bwho are you\b", r"\bwhat are you\b", r"\bare you (?:an? )?(?:ai|bot|human|robot|"
                           r"real|chatgpt|llm|alive|model)\b", r"\bwhat is your name\b", r"\bwho (?:made|built) you\b",
                           r"\bhow do you work\b")),
    ("capabilities", 0.85, _rx(r"\bwhat can you do\b", r"\bhow can you help\b", r"^help\W*$",
                               r"\bwhat are you (?:good|able) (?:at|to)\b", r"\bwhat do you do\b")),
    ("how_are_you", 0.78, _rx(r"\bhow are you\b", r"\bhow is it going\b", r"\bhow are things\b",
                              r"\bhow do you feel\b", r"\bhow have you been\b", r"\bwhat is up\b(?! with)",
                              r"\bhow is your day\b")),
    ("thanks", 0.72, _rx(r"\b(?:thanks|thank you|cheers|appreciate it|appreciated)\b")),
    ("apology", 0.72, _rx(r"\b(?:sorry|my bad|apologies|i apologi[sz]e)\b")),
    ("farewell", 0.74, _rx(r"\b(?:bye|goodbye|good night|gn|see you|see ya|talk (?:to you )?later|cya|"
                           r"i am off|got to go|catch you later|later)\W*$")),
    ("greet", 0.6, _rx(r"^(?:hi|hello|hey|heya|yo|sup|hiya|howdy|hola|namaste|good (?:morning|afternoon|evening))\b",
                       r"^what is up\W*$")),
    ("more", 0.8, _rx(r"^(?:another|another one|more|something else|anything else|next|other ideas|"
                      r"give me more|what else|more please|one more|other options)\W*$",
                      r"^(?:nah|no|meh),? (?:something else|another|what else)\W*$")),
    ("affirm", 0.7, _rx(r"^(?:yes|yeah|yep|yup|sure|ok|okay|sounds good|do it|go ahead|please do|absolutely|"
                        r"definitely|alright|cool|fine|let us do it|let us go|bet|of course|yes please)\b\W*$")),
    ("deny", 0.7, _rx(r"^(?:no|nah|nope|not really|no thanks|never mind|nevermind|cancel|stop|not now|"
                      r"maybe later)\b\W*$")),
    ("knowledge", 0.62, _rx(r"\b(?:explain|define|meaning of|tell me about|what does .+ mean)\b",
                            r"^(?:what|who|where|when|why|how) (?:is|are|was|were|does|do|did|can|many|much)\b",
                            r"^(?:is|are|can|does|do|did|will) .+\?$")),
]

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_DECIDE_OPTIONS = [
    re.compile(r"\bshould i (?:go with |pick |choose |get |do )?(.+?) or (.+?)\W*$"),
    re.compile(r"\b(?:between|choose between|pick between|decide between) (.+?) (?:and|or) (.+?)\W*$"),
    re.compile(r"^(.{2,40}?) or (.{2,40}?)\?$"),
]


@dataclass
class Parse:
    raw: str
    text: str
    intent: str
    score: float
    alternatives: list[tuple[str, float]]
    affect: emotion.Affect
    when: When | None = None
    numbers: list[float] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    keys: frozenset[str] = frozenset()
    words: list[str] = field(default_factory=list)
    fixes: list[tuple[str, str]] = field(default_factory=list)   # spelling corrections kept
    source: str = "rules"                                        # rules | network | spelling+…
    network: list = field(default_factory=list)                  # the network's top readings

    @property
    def is_question(self) -> bool:
        return self.raw.rstrip().endswith("?") or bool(
            re.match(r"^(?:what|who|where|when|why|how|is|are|can|could|should|would|do|does|did|will)\b",
                     self.text))

    @property
    def confident(self) -> bool:
        return self.score >= 0.8


def _options(text: str) -> list[str]:
    for rx in _DECIDE_OPTIONS:
        m = rx.search(text)
        if m:
            a = re.sub(r"^(?:to |the |a |an )", "", m.group(1).strip(" ,"))
            b = re.sub(r"^(?:to |the |a |an )", "", m.group(2).strip(" ,?."))
            if a and b and a != b and len(a) < 60 and len(b) < 60:
                return [a, b]
    return []


# The compiled network (weights.py) is consulted only when the rules are
# unsure. Its cosine similarity becomes a score on the rules' scale, capped
# below the most precise rule patterns so a pattern that matched exactly is
# never overruled by a resemblance.
NET_MIN = 0.42            # weakest similarity worth acting on
NET_MARGIN = 0.04         # lead it needs over the runner-up intent
NET_MIN_STATEMENT = 0.75  # when the message carries facts about the user
RULES_SURE = 0.8


def _score_rules(text: str, affect: emotion.Affect) -> dict[str, float]:
    scored: dict[str, float] = {}
    for intent, weight, patterns in RULES:
        if intent in scored:
            continue
        if any(p.search(text) for p in patterns):
            scored[intent] = weight
    # A plain "I feel X" with no request in it is the user telling you how
    # they are — that is the intent, not a side signal.
    if affect.primary and affect.intensity >= 0.9 and affect.primary != "boredom":
        mood_weight = 0.8 if re.search(r"\b(?:i am|i feel|feeling|i have been|i was|today was|"
                                       r"so|ugh|i hate)\b", text) else 0.6
        scored["mood"] = max(scored.get("mood", 0.0), mood_weight)
    if "decide" in scored and not _options(text) and not re.search(r"\bhelp me (?:decide|choose|pick)\b", text):
        del scored["decide"]
    if "decide" in scored:
        scored.pop("opinion", None)
    return scored


NET_MIN_CONTENT = 0.25    # share of a match that must come from what the message is about


def _allowed(intent: str, text: str, form: str) -> bool:
    if form == "statement" and intent not in intent_spec.STATEMENT_INTENTS:
        return False
    needed = intent_spec.REQUIRES.get(intent)
    return not needed or any(re.search(rf"\b{w}\b", text) for w in needed)


def _with_network(text: str, raw: str, scored: dict[str, float]) -> tuple[dict[str, float], list, str, float]:
    """Rules first; the compiled network only where they are unsure.

    Returns (scores, network readings, source, quality). `quality` is the
    uncapped strength of the winning reading, so two readings of the same
    message (with and without a spelling fix) can be compared fairly."""
    best = max(scored.values(), default=0.0)
    if best >= RULES_SURE:
        return scored, [], "rules", best
    form = weights.sentence_form(text)
    ranked = [r for r in weights.network().classify(text, min_content=NET_MIN_CONTENT)
              if r[0] == "chat" or _allowed(r[0], text, form)]
    if not ranked:
        return scored, ranked, "rules", best
    top, sim, _ = ranked[0]
    runner = next((s for i, s, _ in ranked[1:] if i != top), 0.0)
    floor = NET_MIN_STATEMENT if extract(raw) else NET_MIN
    if top == "chat" or sim < floor or sim - runner < NET_MARGIN:
        return scored, ranked, "rules", best
    quality = 0.55 + 0.45 * sim
    net_score = round(min(0.88, quality), 3)
    if net_score <= best:
        return scored, ranked, "rules", best
    merged = dict(scored)
    merged[top] = max(merged.get(top, 0.0), net_score)
    return merged, ranked, "network", quality


def _reading(raw: str) -> tuple[str, emotion.Affect, dict[str, float], list, str, float]:
    text = normalize(raw)
    affect = emotion.detect(raw)
    scored, ranked, source, quality = _with_network(text, raw, _score_rules(text, affect))
    return text, affect, scored, ranked, source, quality


def parse(raw: str, now: datetime) -> Parse:
    text, affect, scored, ranked, source, quality = _reading(raw)
    fixes: list[tuple[str, str]] = []
    proposed = spelling.propose(raw)
    if proposed:
        # The corrected text is a second reading, not a replacement. It wins
        # when it is clearly better understood; when the precise rules
        # understand it and the original needed the network's guess; or when
        # it states a fact the original could not. So a rule that happened to
        # match the typo ("plan my dya") loses to the reading that was meant.
        fixed_raw = spelling.apply(raw, proposed)
        f_text, f_affect, f_scored, f_ranked, f_source, f_quality = _reading(fixed_raw)
        rules_now_sure = f_source == "rules" and f_quality >= 0.7 and source == "network"
        facts_before, facts_after = len(extract(raw)), len(extract(fixed_raw))
        clearer = f_quality > quality + 0.03 or (rules_now_sure and f_quality >= quality - 0.15)
        # A message already telling a fact about the user is a statement; a
        # spelling "fix" that turns it into a request is a misreading.
        telling = facts_before and weights.sentence_form(text) == "statement"
        if facts_after > facts_before or (clearer and not telling):
            raw, text, affect, scored, ranked = fixed_raw, f_text, f_affect, f_scored, f_ranked
            fixes, source = proposed, "spelling+" + f_source
    ordered = sorted(scored.items(), key=lambda kv: (-kv[1], _ORDER[kv[0]]))
    intent, score = ordered[0] if ordered else ("chat", 0.3)
    parsed = Parse(raw=raw, text=text, intent=intent, score=score, alternatives=ordered[1:4],
                   affect=affect, when=parse_when(text, now),
                   numbers=[float(n) for n in _NUMBER.findall(text)],
                   options=_options(text) if intent == "decide" else [],
                   keys=keyset(text), words=content_words(text),
                   fixes=fixes, source=source, network=ranked[:3])
    if parsed.intent == "chat" and parsed.is_question and not extract(raw):
        parsed.intent, parsed.score = "knowledge", 0.5     # a question nothing else claims
    return parsed


def parse_rules_only(raw: str, now: datetime) -> Parse:
    """The rules alone — the baseline the network is measured against."""
    text = normalize(raw)
    affect = emotion.detect(raw)
    ordered = sorted(_score_rules(text, affect).items(), key=lambda kv: (-kv[1], _ORDER[kv[0]]))
    intent, score = ordered[0] if ordered else ("chat", 0.3)
    return Parse(raw=raw, text=text, intent=intent, score=score, alternatives=ordered[1:4], affect=affect)


@lru_cache(maxsize=4096)
def _parse_at_minute(raw: str, minute: datetime) -> Parse:
    return parse(raw, minute)


def parse_cached(raw: str, now: datetime) -> Parse:
    """parse(), memoised per minute — history is re-read every turn, and the
    same old message parses the same way until the clock moves on. Callers
    must treat the result as read-only."""
    return _parse_at_minute(raw, now.replace(second=0, microsecond=0))


_ORDER = {name: i for i, (name, _, _) in enumerate(RULES)}
_ORDER["mood"] = len(_ORDER)
_ORDER["chat"] = len(_ORDER) + 1
