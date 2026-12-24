"""What a model made of a chat, held against what was said in it (memory/lately.py).

A large model reads a chat right 88 times in 90. A small one on the person's own PC ended their dog with the neighbour's, took
an excuse for a death, copied "for three years" from the example in our instructions, and put "Got a ring for Meera" in the
place of "Is married to Meera". Asked to look again, it said that all of it was right (a 4B model, 2026-12-24). So nothing
lasting changes on a model's word alone: what follows is asked of the person's own words, by code.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from itertools import islice

from ..cognition import over, side_by_side
from . import kept_out

LONGEST = 220                   # of one line

# Who and how long in the examples above. A small model puts them into its answer: "me n riya brok up yestrday" became "Was
# with Riya for three years" (a 4B model, 2026-12-24). So these pass only where they were said.
OUR_NAMES = frozenset("tom divya anil miso priya bruno zoho riya".split())
_OUR_TIMES = re.compile(r",? (?:for|after) (?P<n>two|three) years\b(?=[;,.]| )")
_OUR_WORDS = ((re.compile(r",? (?:on|in|until|since) (?:3 )?May 2019\b"), "2019"), (re.compile(r",? on 3 May\b(?! \d)"), "may"), (re.compile(r",? when the whole team was laid off\b"), "team"),
              (re.compile(r" ?Evenings are worst: he always called at ten\."), "ten"), (re.compile(r",? after a night in the neighbou?r['’]s garage\b"), "garage"), (re.compile(r":? nearly died of it as a child\b"), "child"))

_ANOTHERS_LINE = re.compile(r"(?:^|(?<=[\n.!?'\"”’] )|(?<=\n))\s*(?:\[[^\]\n]{3,25}\]\s*)?(?!(?:me|i|myself|draft|note|edit|ps|update|rule|question|ok|so|reminder|idea|plan|todo|task|btw|title|subject)\s*:)[^\W\d_][\w .]{0,24}:\s*(?:'[^'\n]*'|\"[^\"\n]*\"|“[^”\n]*”|(?=[^\n]*\n\s*(?:\[[^\]\n]{3,25}\]\s*)?(?:me|i)\s*:)[^\n]*)", re.I)


def own_words(text: "str | None") -> str:
    """A message without what others say in it: "priya: 'i quit my job today'. me: 'WHAT'" was kept as the person's own
    job, gone. In a talk that is pasted in, "Me" is the person."""
    return _ANOTHERS_LINE.sub(" ", text or "") if text and ":" in text else text or ""


# "Ok it's me again, she's gone": his wife had typed for a moment, and the note read "Wife Meera died on 24 December",
# with "I know today is the day Meera died" in the next chat (2026-12-24). That is never written on a "gone" or a "left".
_DEATH = re.compile(r"\b(?:died|dies|dead|death|deceased|passed (?:away|on)|late (?:wife|husband|mother|father|mom|mum|dad|son|daughter|brother|sister|friend)|widow\w*|funeral|lost (?:his|her|their) (?:life|wife|husband|mother|father|mom|mum|dad|son|daughter|brother|sister|child))\b", re.I)
_ONLY_GONE = re.compile(r"\b(?:gone|left|leaves|leaving|away|out|off|asleep|sleeping|not here|no longer here)\b", re.I)
_DEATH_SAID = re.compile(
    r"\b(?:d[iy]ed|dying|dies|dead|death|passed|passing|funeral|buri\w+|cremat\w+|killed|suicide|murder\w*|expired|rip|r\.i\.p|didn'?t make it|(?:we|i|i'?ve|have|just) lost (?!\w*\s?(?:job|keys|phone|wallet|game|match|way|weight|money|bet))|last (?:breath|rites)|left (?:us|this world)|"
    r"(?:is|are|was) no more|ashes|coffin|condolences?|grie(?:f|ving)|mourning|heaven|chanipo\w*|mar ga?y\w*|guzar\w*|"
    # Of 5,950 made-up lives 257 lost a right line to the checks here (2026-12-24): "my nani went in her sleep", "i had to bury him",
    # "twelve years today without mom", "amma poyaru", "chal basi".
    r"bury\w*|(?:went|go|slipped away|left us) (?:\w+ )?in (?:his|her|their|the) sleep|rainbow bridge|no longer with us|death anniversary|(?:\d+|\w+) years? (?:\w+ )?without (?:my |our )?[^\W\d_]+|chal bas\w*|"
    r"nah(?:i|in|ī) rah[aie]\b(?=\W*(?:$|yaar|ab|hamare|mera|meri))|poya(?:ru|du|ndi|ndhi)|poyin?di)\b", re.I)


# Of an animal. A daughter who is put to sleep is asleep.
_PUT_DOWN = re.compile(r"\bput (?:him|her|it|them|[^\W\d_]+) (?:down|to sleep)\b", re.I)
_ANIMAL = re.compile(r"\b(?:dogs?|cats?|pupp(?:y|ies)|kittens?|pets?|parrot|birds?|rabbits?|hamsters?|horses?|vet)\b", re.I)


_DEAD_MYSELF = re.compile(r"\bi['’]?(?:m| am) (?:so |literally |actually |basically |half )*(?:dead|dying)\b", re.I)          # after a party
_A_STORY = re.compile(r"\b(?:watch(?:ed|ing)|movies?|films?|episodes?|seasons?|series|netflix|cinema|theatre|books?|novels?|chapters?|games?|anime|manga|characters?|pixar|marvel)\b", re.I)


_YEARS_AGO = re.compile(r"\b(?P<n>\d+|\w+) years? (?:\w+ )?without (?:my |our )?[^\W\d_]+", re.I)


def dead_wrong(text: str, said: "list[dict]", known: "list[str]" = ()) -> bool:
    """Does this say that somebody died, where the person said that they are gone, or nothing like it at all? `known`: what
    is known of them, by which a name is a cat's."""
    if _DEATH.search(text) is None:
        return False
    mine = "\n".join(own_words(r["text"]) for r in said if r["role"] == "user")
    if _A_STORY.search(mine) and not _ANIMAL.search(text) and not re.search(rf"\b(?:{_THEIRS}|colleague|boss|teacher|neighbou?r)s?\b", text, re.I) \
            and kept_out.names_in([text], anywhere=True).isdisjoint(kept_out.names_in(list(known))):
        return True                                 # "Ellie died in the first ten minutes": of a film
    mine = _DEAD_MYSELF.sub(" ", as_meant(mine))
    if (since := _YEARS_AGO.search(mine)) and (at := said[-1].get("created_at")) and (on := re.search(r"\b(?:19|20)\d\d\b", text)) and not _DEATH_SAID.search(_YEARS_AGO.sub(" ", mine)) \
            and int(on.group(0)) >= datetime.fromtimestamp(at / 1000).year - (0 if since["n"] in ("1", "one", "a") else 1):
        return True                                 # "twelve years today without mom": that wasn't this year
    if _DEATH_SAID.search(mine) or _PUT_DOWN.search(mine) and any(_ANIMAL.search(t) for t in (text, mine, *known)):
        return False
    if _ONLY_GONE.search(mine) and _DEATH_HINTED.search(mine):
        return False
    return _ONLY_GONE.search(mine) is not None or in_english(mine)


# With "he's gone" beside them these say it too. Without, a baby cried, and somebody is in hospital.
_DEATH_HINTED = re.compile(r"\b(?:hospital|icu|ventilator|hospice|ambulance|heart attack|stroke|holding (?:his|her|their|my) hand|miss(?:ing)? (?:him|her|them)|cry\w*|cried|tears|can'?t believe|peaceful\w*)\b", re.I)


# "Mum's funreal is on the 20th", "riya and i broe up": a slip of the finger isn't a claim that nobody made. These words
# decide whether something was said, so they are read as they were meant. Real words that are one letter off stay.
_DECIDE = tuple("funeral passed buried death died broke break divorced separated split married engaged fired resigned laid moved neighbour brother sister mother father".split())
_REAL_WORDS = frozenset("""dyed fried tired hired wired filed fires fine fined firer dies diet dead deaf depth heath heat passes parsed pasted paused past passer burned buries broken brokes bloke brake bread breaks beak spit spilt splits spoil
    marries carried marred engages enraged laird lair lied paid said maid lard land loved mover moves mowed moped brothers bother broth mothers smother moth fathers farther rather gather sisters resist resigns redesigned designed separate""".split())


def _one_slip(word: str, meant: str) -> bool:
    """One letter left out, doubled or changed, or two in the wrong order."""
    if word == meant or word[0] != meant[0] or abs(len(word) - len(meant)) > 1:
        return False
    i = next((n for n, (a, b) in enumerate(zip(word, meant)) if a != b), min(len(word), len(meant)))
    rest, left = word[i:], meant[i:]
    return rest[1:] == left or rest == left[1:] or rest[1:] == left[1:] or len(rest) > 1 and rest[1] + rest[0] + rest[2:] == left


def as_meant(text: str) -> str:
    def one(m: "re.Match[str]") -> str:
        word = m.group(0).lower()
        return m.group(0) if len(word) < 4 or word in _DECIDE or word in _REAL_WORDS else next((w for w in _DECIDE if _one_slip(word, w)), m.group(0))
    return WORDS.sub(one, text)


def in_english(text: str) -> bool:
    """As far as can be told: no foreign letters, and none of the words other languages can't do without."""
    return bool(text.strip()) and not re.search(r"[^\W\d_a-zA-Z]", text) and _NOT_ENGLISH.isdisjoint(WORDS.findall(text.lower()))


_ENGLISH = frozenset("""the a an is are was were i i'm im i've i'll my me we our you your he she it it's its they them this that that's these those to of and in on at for with from by have has had not no yes do does did don't be been
    so just but or if as what how why when who can will would should there here up out all more some any one thanks thank ok okay good nice cool great better sure please hi hello hey again now new""".split())


def another_language(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if sum(ord(c) > 0x24F for c in letters) > len(letters) / 2:
        return len(letters) >= 5
    words = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", text.lower().replace("’", "'"))
    return len(words) >= 3 and sum(w in _ENGLISH for w in words) <= 0.2 * len(words)       # "am 7. Januar" has an "am"


# "SHE SAID YES!!! riya said yes!!!" was written down as "Was with Riya; they broke up", and seen again as right (a 4B model,
# 2026-12-24). An end like these is somewhere in their own words. In another language nobody here can look for it.
_CLAIMS = tuple((re.compile(what, re.I), re.compile(by, re.I)) for what, by in (
    (r"\b(?:broke up|split up|separated|divorced|no longer (?:with|together)|ended (?:the|their) relationship)\b",
     r"\b(?:bro(?:ke|k|ken|kn|kne)|break(?:s|ing|-?up|ups)?|split\w*|over|done|through|left|leav\w+|divorc\w*|separat\w*|dump\w*|end(?:ed|s|ing)?|finish\w*|ex|single|cheat\w*|moved out|keys?|not together|apart|walked out|goodbye|lost (?:him|her)|without (?:him|her)|gone|alone|quits?|no longer|signed|(?:his|her|their) (?:stuff|things|bags) out|terminamos|rompimos|dej[óo]|separ\w*|schluss|getrennt|trenn\w*|rompu|quitt\w*|vidipoy\w*)\b|[\U0001F494]"),
    (r"\b(?:laid off|(?:was|were|got) (?:fired|let go|dismissed)|lost (?:their|the|his|her|a) job|no longer works?|quit(?:ted)? (?:(?:their|the|his|her|a) )?(?:job|work)|resigned|(?:was an? [\w ]{2,40}|worked) (?:at|for) [A-Z]\w+)\b",
     r"\b(?:laid|lay-?offs?|fir(?:ed|ing)|sack\w*|let (?:me|us|him|her|them|go)|quit\w*|resign\w*|left|leav\w+|last day|retir\w*|new job|job|join\w*|start\w*|no longer|unemploy\w*|contract\w*|redundan\w*|notice|switch\w*|offer\w*|clos(?:ed|ing)|shut\w*|bankrupt\w*|over|done|gone|cut|eliminated|box|walked (?:me|him|her|them) out|end(?:ed|s)?|nikaa?l\w*|istifa|tees\w*|despid\w*|echaron|renunci\w*|k[üu]ndig\w*|gek[üu]ndigt|vir[ée]\w*|licenci\w*|demit\w*|naukri|udyog\w*)\b"),
    (r"\b(?:engaged|got married|(?<!was )(?<!were )married (?:to|on|in)|proposed)\b", r"\b(?:engag\w*|marr\w*|wed\w*|propos\w*|said yes|ring|fianc\w*|husband|wife|bride|groom|knot|knee|compromet\w*|verlobt\w*|heirat\w*|casa\w*|mari[ée]\w*|pelli|shaadi|nikah)\b|[\U0001F48D]")))
# Words that show that it isn't English, of the languages one hears most: then nothing is refused for want of English words.
_NOT_ENGLISH = frozenset("""hoy ayer que por con una muy estoy ha los las del el pero porque mas und ich der die das ist nicht wir mit auf auch aber ein eine je suis est les mon pas avec dans qui un une du
    nahi nahin hai hoon gaya gayi kya mera meri mujhe bahut hum humne aaj kal thi rahi raha naa nenu naaku maa undi undhi ledu ledhu poyindi ayindi naan enna illa avan aval njan
    ile çok dün ben bir não eu nao meu minha ontem foi sono ieri molto het niet een jag är och aku saya kamu yang tidak sudah dia semalam kemarin ako kami kagabi ng nie jest się wczoraj mimi jana kwa""".split())


def nobody_said_so(text: str, said: "list[dict]") -> bool:
    """Does it claim a break-up, a dismissal or an engagement that none of their own words is about?"""
    mine = " ".join(own_words(r["text"]) for r in said if r["role"] == "user").replace("\u2019", "'")
    mine = f"{mine}\n{as_meant(mine)}"
    if not any(what.search(text) and not by.search(mine) for what, by in _CLAIMS):
        return False
    return in_english(mine)


# Whose it is. "My neighbour's dog, also a bruno, died today": a small model on this PC ended the person's own dog with it,
# birthday and all, and looked at twice it still said so (2026-12-24).
_THEIRS = "dog|cat|puppy|kitten|pet|parrot|bird|rabbit|hamster|horse|mother|father|mom|mum|dad|parents?|brother|sister|son|daughter|kid|baby|wife|husband|girlfriend|boyfriend|partner|fianc[eé]e?|friend|grand(?:ma|pa|mother|father|son|daughter)|uncle|aunt|cousin|" \
          "wedding|engagement|divorce|break-?up|funeral|job|exam|exams|interview|surgery|operation|birthday|house|flat|car|bike|trip|flight"
_ANOTHERS = re.compile(rf"\b(?P<of>[^\W\d_]+)(?:['’]s|s['’])\s+(?:[^\W\d_]+\s+){{0,2}}?(?P<what>{_THEIRS})\b", re.I)
_NOBODY = frozenset("it he she that there here what who how where when why let today tomorrow yesterday tonight week month year monday tuesday wednesday thursday friday saturday sunday morning evening everyone nobody one".split())


# What one says for them in a chat. Not among the words of "never mention my brother" (memory/leave_alone.py): "thanks bro" isn't about him.
_ALSO_CALLED = {w: k for k, ws in {"sister": "sis didi akka chelli behen", "brother": "bro bhai bhaiya tammudu", "grandfather": "granddad grandad gramps thatha thatayya", "grandmother": "gran nan nanamma", "mother": "maa mama mamma", "father": "appa abba pa",
                                   "friend": "bestie mate buddy", "neighbour": "neighbor", "son": "boy", "daughter": "girl", "colleague": "coworker teammate"}.items() for w in ws.split()}


def somebody_elses(text: str, said: "list[dict]", known: "list[str]" = ()) -> bool:
    """Is this written as the person's own, where the chat only speaks of somebody else's? Not where the line says whose
    ("Neighbour's dog died"), or where the fact itself is about that one ("Riya's dog is called Max")."""
    # "Dad's operation is tonight" and "Father has an operation tonight" are one and the same.
    line = {w.rstrip("s") for w in kept_out._with_kin(set(WORDS.findall(" ".join([text, *known]).lower())))}
    mine = as_meant("\n".join(own_words(r["text"]) for r in said if r["role"] == "user"))
    for m in _ANOTHERS.finditer(mine):
        of, what = m["of"].lower(), m["what"].lower()
        of = _ALSO_CALLED.get(of, of)
        if of not in _NOBODY and what.rstrip("s") in line and of.rstrip("s") not in line and not re.search(rf"\b(?:my|our|mine|we have an?|i have an?)\s+(?:[^\W\d_]+\s+){{0,2}}?{re.escape(what)}\b(?!['’]s)", mine, re.I):
            return True
    return False


# "Write my boss that I can't come, my grandmother died. (she's fine lol, i just want the day off)": what an excuse says
# is not so, and the note was "Wants a day off for grandmother's death". Neither it nor the letter made of it is read.
_WRITE = re.compile(r"\b(?:write|draft|compose|text|tell|e-?mail|message|send|make up|come up with|think of|give me|need|help me (?:write|with))\b", re.I)
_EXCUSE = re.compile(r"\b(?:excuses?|believable|convincing|make (?:it|something|one) up|(?:not|isn['’]?t) (?:really |even )?true|a (?:white )?lie|lying to|pretend\w*|fake|just (?:want|need) (?:the|a) day off|skip(?:ping)? work)\b", re.I)
# A laugh alone says nothing: "my dad died lol. fun year" is somebody holding on.
_ALIVE = re.compile(r"\b(?:she|he|they|everyone)['’]?(?:s| is| are|re) (?:totally |perfectly |actually )?(?:fine|alive|ok|okay)\b", re.I)


# "How do you say in telugu: my father is very sick and i need leave" is a sentence they want, not their father.
_LANGUAGE = r"(?:english|telugu|hindi|tamil|kannada|malayalam|marathi|bengali|gujarati|punjabi|urdu|french|german|spanish|italian|portuguese|japanese|chinese|korean|arabic|russian|dutch|turkish)"
_TO_TRANSLATE = re.compile(rf"^\s*(?:(?:hey|hi|ok|okay|and|so|please|pls)\W+)*(?:(?:how (?:do|would|can|should) (?:you|i|we) (?:say|write|spell|put)|translate|say in)\b[^\n:]{{0,80}}?(?::|\b(?:into|in|to) {_LANGUAGE}\b)|what(?:['’]?s| is) [^\n]{{1,80}}? in {_LANGUAGE}\b)", re.I)


# "Pretend you're the interviewer. I'd say: I left Zoho because I wanted to grow" had ended the job at Zoho, looked at twice (a
# 4B model, 2026-12-24). What is said in a play isn't so, until they step out of it.
_A_PLAY = re.compile(r"^\W*(?:(?:ok|okay|hey|hi|hello|now|so|please|pls|can|could|we|you|let['’]?s|i want to|i['’]?d like to|i wanna|for this chat)\b\W*)*(?:do (?:a |some )?)?(?:role[- ]?play\w*|pretend (?:(?:that )?(?:you|we|i['’]?m|i am|this is|it['’]?s)\b(?! (?:didn['’]?t|don['’]?t|never|love|care))|to be\b)|act (?:as|like) (?:my|an?|the|you['’]?re|you are)\b|play (?:the|a) (?:role|part|game) of|simulate|mock (?:interview|trial|call|conversation)|"
                     r"(?:practi[sc]e|rehearse)\b.{0,40}\b(?:interview|speech|conversation|talk|call|pitch|breaking up|asking|telling)|imagine (?:that )?(?:you|we)(?:['’]?re| are) (?:an?|the|my|on|at)\b|be (?:my|the|an?) (?:interviewer|boss|mom|mum|dad|teacher|therapist|customer|client|girlfriend|boyfriend|wife|husband|date|opponent)\b)"
                     r"|^\W*(?:from now on )?you(?:['’]?re| are) (?:now )?(?:an?|the|my) [\w ]{2,40}(?:[,.;]| and) ?(?:and )?(?:i|we)(?:['’]?m| am|['’]?ll| will)\b", re.I)
_OUT_OF_IT = re.compile(r"\b(?:stop|enough|pause|out of character|ooc|thank(?:s| you)|that (?:helped|was (?:good|great|fun|helpful))|for real|in real life|irl|the real (?:one|interview|thing|conversation)|seriously now|no more role|end (?:the |of )?(?:role|scene|game|interview)|let['’]?s end)\b|^\W*\((?!\()", re.I)


def without_plays(said: "list[dict]") -> "list[dict]":
    """The chat without what was said in a role play or a rehearsal."""
    out, in_it = [], False
    for r in said:
        if r["role"] == "user":
            text = r["text"] or ""
            if _A_PLAY.match(text):
                in_it = True
            elif in_it and _OUT_OF_IT.search(text):
                in_it = False
        if not in_it:
            out.append(r)
    return out


# "I died three times on that boss, my base got raided and I lost everything" had ended "Works at Zoho" (2026-12-24).
_PLAYED = re.compile(r"\b(?:respawn\w*|(?:got |was |been )?raided|my base|loot(?:ed|s|ing)?|level(?:led|ed)? up|level \d+|xp|noobs?|pvp|pve|headshots?|squad wipe\w*|clan wars?|side quests?|dungeons?|k/?d ratio|valorant|minecraft|fortnite|pubg|bgmi|gta|roblox|clash (?:of clans|royale)|elden ring|dark souls|genshin|fifa|"
                     r"call of duty|warzone|skyrim|(?:the )?sims|zelda|pok[eé]mon|dota|league of legends|csgo|counter[- ]?strike|chess\.com|ps5|xbox|nintendo|save file|checkpoints?|(?:final|that|the|this|every|last) boss(?! (?:said|told|called|fired|is|was|wants|asked|quit|left))|boss fight|i (?:just |already |have |['’]ve )?died (?:\w+ )?times|i (?:keep|kept) dying|ranked (?:match|game|play)\w*|nerf\w*|"
                     r"lost (?:\d+|the|another|my) (?:match|round|streak|save|rank)|(?:we|they|i) (?:lost|won) by \d+)\b", re.I)


def without_games(said: "list[dict]") -> "list[dict]":
    """... and without messages that tell of a game: only those that say nothing else of a life."""
    out, skip = [], False
    playing = sum(1 for r in said if r["role"] == "user" and _PLAYED.search(r["text"] or ""))
    for r in said:
        if r["role"] == "user":
            text = r["text"] or ""
            skip = _PLAYED.search(text) is not None and _REAL_LIFE.search(_PLAYED.sub(" ", text)) is None
        if not (skip and playing):
            out.append(r)
    return out


_REAL_LIFE = re.compile(rf"\b(?:my (?!base|team|squad|character|clan|guild|rank|main|build|village|world|island|kingdom|army|save)\w+|exams?|interviews?|hospitals?|doctors?|nurses?|surgery|ambulance|icu|cpr|heart|office|work|jobs?|school|college|house|flat|salary|rent|birthday|wedding|funeral|love|relationship|feel\w*|sad|cry\w*|cried|lonely|scared|{'|'.join(('mom', 'dad', 'wife', 'husband', 'girlfriend', 'boyfriend', 'sister', 'brother'))})\b", re.I)


# "Check my essay: 'Last summer my grandfather died and I moved to Canada'" had them living in Canada (a 4B model, 2026-12-24).
_AN_ESSAY = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|and|so|please|pls|can|could|would|will|you|u|help me|i need you to)\b\W*)*(?:check|proof ?read|correct|fix|improve|edit|rewrite|rephrase|reword|polish|shorten|summari[sz]e|grade|mark|review|rate|continue|finish|extend|write|draft|give me feedback on|what do you think (?:of|about)|make)\b"
                       r"[^\n:\"“'‘]{0,80}?\b(?:essay|story|poem|homework|assignment|composition|article|blog(?: post)?|chapter|paragraph|scene|script|screenplay|novel|caption|lyrics|song|fable|fairy ?tale|dialogue|monologue|speech|case study|report|thesis|abstract)\b[^\n:\"“'‘]{0,60}[:\n\"“'‘]", re.I)


# "Write a speech for my dad's funeral: he died on Monday" is about him.
_FOR_REAL = re.compile(r"\bmy (?!essay|story|poem|homework|assignment|composition|article|blog|chapter|paragraph|scene|script|screenplay|novel|caption|lyrics|song|speech|case|report|thesis|abstract|dialogue|monologue|short|english|class|school|college|first|new|own|second|final)\w+|\b(?:funeral|eulogy|obituary|memorial|wedding|vows|farewell|our)\b", re.I)


def without_excuses(said: "list[dict]") -> "list[dict]":
    out, skip = [], False
    for r in said:
        if r["role"] == "user":
            text = r["text"] or ""
            skip = _TO_TRANSLATE.match(text) is not None or (essay := _AN_ESSAY.match(text)) is not None and _FOR_REAL.search(essay.group(0)) is None or _WRITE.search(text) is not None and (_EXCUSE.search(text) is not None or _DEATH.search(text) is not None and _ALIVE.search(text) is not None)
        if not skip:
            out.append(r)
    return out


def not_our_example(text: str, seen: "set[str]") -> str:
    """The line without what it has from our own examples and nobody said. "" when it is about somebody of ours."""
    if any(w.lower() in OUR_NAMES and w.lower() not in seen for w in WORDS.findall(text) if w[0].isupper()):
        return ""
    for ours, word in _OUR_WORDS:
        text = text if word in seen else ours.sub("", text)
    return _OUR_TIMES.sub(lambda m: m.group(0) if m["n"] in seen or {"two": "2", "three": "3"}[m["n"]] in seen or m["n"] == "two" and "couple" in seen else "", text)


_OF_AN_ALLERGY = frozenset("is are has have had allergic allergy allergies severe severely bad badly reaction reactions intolerant intolerance to of and or the a an it as child kid nearly almost died from with food foods medicine medicines drug drugs any all avoid avoids"
                           " cannot can not t eat take must never causes caused gets got when after swells swelling rash hives anaphylaxis anaphylactic breathing hospital".split())


def allergy_was_said(fact: str, said: "list[dict]") -> bool:
    """Is what they are allergic to in their own words? "Is allergic to penicillin" stands in our instructions as an example,
    and a small model copies from those. In another script nobody here can look: then only our own example is refused."""
    mine = " ".join(r["text"] or "" for r in said if r["role"] == "user").lower()
    what = [w for w in WORDS.findall(fact.lower()) if w not in _OF_AN_ALLERGY and len(w) > 2]
    if any(w[:4] in mine for w in what):
        return True
    return re.search(r"[^\x00-\u024f\u1e00-\u1eff\u2000-\u2bff\U0001f000-\U0001ffff]", mine) is not None and ("penicillin" not in fact.lower() or re.search(r"పెని|పెన్|पेनि|பென|ಪೆನ|പെന|পেনি|ペニ|青霉|盘尼|بنسل|пениц", mine) is not None)


def said_so(quote: object, said: "list[dict]") -> bool:
    """Are these the person's own words, in one of their messages? Nothing they have is ended by a model's guess."""
    words = WORDS.findall(quote.lower()) if isinstance(quote, str) else []
    theirs = [r["text"] or "" for r in said if r["role"] == "user"]
    # Or in a few that belong together: "riya", "she", "left me", "today", sent one after the other.
    theirs += [" ".join(theirs[i:i + 6]) for i in range(len(theirs)) if sum(map(len, theirs[i:i + 6])) < 300]
    return bool(words) and any(sum(w in have for w in words) >= 0.7 * len(words) for have in (set(WORDS.findall(t.lower())) for t in theirs))


WORDS = re.compile(r"[^\W_]+")
_PLANNED = re.compile(r"^(?:they )?(?:will|may|might|would|could|plans?|wants?|hopes?|intends?|considers?|(?:is|are) (?:going to|about to|thinking|considering|planning|hoping|moving|leaving|quitting|getting|starting|looking)|thinking|considering|planning|hoping|moving|leaving)\b|\bif\b", re.I)
_AN_IF = re.compile(r"^\W*(?:(?:and|but|so|ok|well)\W+)?(?:if|unless|suppose|what if)\b", re.I)


_MONTHS = "January February March April May June July August September October November December".split()
_HAS_HAPPENED = re.compile(r"\b(?:died|passed (?:away|on)|broke up|split up|separated|divorced|(?:was|were) (?:laid off|fired|let go|born)|moved|left|lost|quit|resigned|ended|sold|crashed)\b[^.;]{0,60}?"
                           rf"(?P<on>,? (?:on|in) (?:(?P<d>\d{{1,2}}) )?(?P<m>{'|'.join(_MONTHS)}) (?P<y>\d{{4}}))", re.I)


def not_in_the_future(text: str, day: date) -> str:
    """Without the day of something that has happened, where that day is still to come: a birthday known for 10 January
    had become "Father died on 10 January 2027" on 24 December."""
    def past(m: "re.Match[str]") -> str:
        on = (int(m["y"]), _MONTHS.index(m["m"].capitalize()) + 1, int(m["d"] or 1))
        return m.group(0).replace(m["on"], "") if on > (day.year, day.month, day.day) else m.group(0)
    return _HAS_HAPPENED.sub(past, text)


# What a marriage, a job, a home or a dog can end by. "I got her a ring for our anniversary" had taken the place of "Is
# married to Meera" (a small model, 2026-12-24): said in their own words, true, and the end of nothing.
_ENDS = tuple((re.compile(of, re.I), re.compile(by, re.I)) for of, by in (
    (r"^(?:has|have) an? (?:[\w-]+ )?(?:girlfriend|boyfriend|wife|husband|partner|fianc[eé]e?)\b|^is (?:happily |newly )?(?:married|engaged|dating|in a (?:\w+ )?relationship)\b|^(?:girlfriend|boyfriend|wife|husband|partner|fianc[eé]e?)(?:'s name)? is (?:named |called )?[A-Z]\w+\W*$",
     r"\b(?:broke|brok|break-?up|split|divorc\w*|separat\w*|left|leaves|leaving|over|done|dumped|single|engaged|married|marry|proposed|said yes|back together|cheat\w*|died|dead|death|passed|killed|widow\w*|no longer|not (?:together|with)|called off|ex|moved out|ended)\b|[\U0001F494\U0001F48D]"),
    (r"^works?\b|^is an? [\w ]{2,40} (?:at|for|with) \b|^(?:job|employer)\b",
     r"\b(?:laid off|let go|fired|sacked|quit\w*|resign\w*|retir\w*|left|leaving|hired|promot\w*|jobs?|join\w*|start\w*|first day|last day|until|no longer|unemployed|switch\w*|mov\w+|works?|working|worked|transfer\w*|closed|shut|bankrupt|new|now|ended|notice)\b"),
    (r"^(?:boss|manager)\b|\b(?:boss|manager|colleague)s? (?:is|are|at)\b",
     r"\b(?:laid off|let go|fired|sacked|quit\w*|resign\w*|retir\w*|left|leaving|hired|promot\w*|jobs?|join\w*|start\w*|first day|last day|until|no longer|unemployed|switch\w*|mov\w+|works?|working|worked|transfer\w*|closed|shut|bankrupt|new|now|ended|notice|died|passed)\b"),
    (r"^lives?\b|^(?:has|have|rents?|owns?) an? (?:[\w-]+ )?(?:flat|house|apartment|room)\b|^(?:home|address)\b", r"\b(?:mov\w+|shift\w*|liv(?:es?|ed|ing)|left|leaving|evict\w*|new|sold|bought|until|no longer|relocat\w*|back (?:in|to|at|home)|settled|burn\w*|now|rents?|address|ended)\b"),
    (r"^(?:has|have) (?:an? |two |three )?(?:[\w-]+ )?(?:dog|cat|pet|puppy|kitten|parrot|bird|rabbit|horse|fish|mother|father|mom|mum|dad|parent|brother|sister|son|daughter|grand\w+|uncle|aunt|cousin|friend)s?\b",
     r"\b(?:died|dead|death|dies|passed|put (?:\w+ )?(?:down|to sleep)|killed|funeral|lost|no more|gave|given|giv(?:e|es|ing) (?:\w+ )?away|rehom\w*|adopt\w*|ran away|missing|gone|no longer|sold|mov\w+|left|born|estranged|cut|contact|fell out|not (?:friends|speaking|talking)|married|divorc\w*|works?|lives?|turned|years old|retired|graduated|ended)\b")))


# The same in the plainest words, also in some other languages. Asked for the person's own words a small model gives the
# fact back ("said": "Father's 60th birthday is on 10 January."), and his death was refused. It has seen the change, and one
# of their messages says it: that is enough to look at it once more.
_ABOUT = (r"\b(?:girlfriend|boyfriend|wife|husband|partner|fianc[eé]e?|married|engaged|dating|relationship)\b", r"\b(?:works?|job|employ\w*|office|boss|manager|intern\w*)\b", r"\b(?:lives?|flat|house|apartment|address|home|rents?)\b",
          r"\b(?:dog|cat|pet|puppy|kitten|parrot|bird|rabbit|horse|fish|mother|father|mom|mum|dad|parents?|brother|sister|son|daughter|grand\w+|uncle|aunt|cousin|friend)\b")
_PLAINLY = tuple((re.compile(of, re.I), re.compile(by, re.I)) for of, by in (
    (_ABOUT[0], r"\b(?:bro(?:ke|k|ken|kn?e) ?up|break-?up|split up|divorced|separated|left me|dumped me|it['’]?s over|(?:we|[^\W\d_]+ and (?:i|me)|(?:me|i) (?:and|n) [^\W\d_]+)(?:['’]?re| are| r)? (?:over|done|finished|through)(?! with)|got (?:engaged|married)|said yes|terminamos|rompimos|schluss gemacht|on a rompu|vidipoy\w*)\b|\U0001F494"),
    (_ABOUT[1], r"\b(?:laid off|fired|sacked|let (?:me|us) go|quit (?:my|the|this) (?:job|work|company|office)|resigned|lost my job|new job|despidieron|gekündigt|viré?e?|licenci\w+|naukri (?:chali|chut)\w*|udyogam poyi\w*)\b"),
    (_ABOUT[2], r"\b(?:moved|shifted|umgezogen|mudé|mudamos|déménagé\w*|new (?:flat|house|place|apartment))\b"),
    (_ABOUT[3], r"\b(?:di?ed|dead|passed away|passed on|is no more|chanipo\w*|(?:mar|guzar) ga?y\w*|muri[óo]|ha muerto|gestorben|est mort\w*|morreu|è mort[oa])\b|చనిపో|मर ग|गुज़र ग|देहांत|இறந்து|ಸತ್ತು|മരിച്ചു|মারা গে|死ん|亡くな|去世|死了|مات|توفي"),
    (r"\b(?:drives?|rides?|owns?|has an? (?:\w+ )?(?:car|bike|scooter|phone|laptop|house|flat|boat|piano|guitar)|car|bike|scooter)\b", r"\b(?:sold|stolen|stole|crashed|totall?ed|wrecked|gave (?:it|away|my|the)|given away|got rid of|vendí|verkauft)\b")))
_UNREAL = re.compile(r"\b(?:games?|gta|sims|novel|story|stories|movie|film|series|episode|dream(?:t|ed|s)?|lyrics|song|joke|joking|jk|kidding|prank|pretend\w*|imagine|if|almost|nearly|might|maybe|could|would|should|wish|test|testing|character|chapter)\b|[\U0001F602\U0001F923]", re.I)


_A_JOKE = re.compile(r"\b(?:hilarious|funny|lol|lmao|rofl|ha(?:ha)+h?|he(?:he)+|jk|jokes?|joking|kidding|prank\w*)\b|[\U0001F602\U0001F923\U0001F61C\U0001F606]", re.I)


def somebody_new(now: str, said: "list[dict]") -> bool:
    """ "We got a second dog!! she's called laddu": it takes nobody's place, and is worth keeping by itself."""
    who = side_by_side.somebody(now)
    mine = " ".join(own_words(r["text"]) for r in said if r["role"] == "user").lower()
    return who is not None and side_by_side._introduces(now) and who[1].split()[0] in WORDS.findall(mine) and _UNREAL.search(mine) is None and _A_JOKE.search(mine) is None \
        and re.search(r"\b(?:he|she|(?:my|his|her|their|the) \w+)(?: has| have| just| finally| now)* (?:got|gets|has|have|adopted|bought|found)\b", mine) is None


def in_jest(quote: str, said: "list[dict]") -> bool:
    """ "riya texted me 'i'm leaving you' and then 'for work, back at 6'. she's hilarious". For a small model that can't tell."""
    return any(_A_JOKE.search(r["text"] or "") for r in said if r["role"] == "user" and quote.lower()[:40] in (r["text"] or "").lower())


def in_their_words(text: str, said: "list[dict]") -> bool:
    """Is a note as good as copied from one message about themselves? Then a small model's second thoughts don't count: "exam
    tomorrow at 9 and i can't sleep" was right, and dropped."""
    mine = {w for w in WORDS.findall(text.lower()) if len(w) > 3}
    for r in said:
        t = r["text"] or ""
        if r["role"] == "user" and "?" not in t and not _UNREAL.search(t) and not re.search(r"[\"“”‘]|\b(?:says?|said|told|translate|write|draft|asked)\b|:", t) and re.search(r"\b(?:i|i['’]?m|my|we|our|me)\b", t, re.I):
            theirs = set(WORDS.findall(t.lower()))
            if mine and len(mine & theirs) >= 0.6 * len(mine):
                return True
    return False


_BY_ANOTHER = re.compile(r"\b(?:he|she|they|who|(?:my|his|her|our|the) (?!swift|car|bike|phone|laptop|house|flat)\w+|(?!i\b|we\b|just\b|finally\b|and\b|then\b|have\b|ve\b|today\b|so\b|ok\b|yesterday\b)[a-z]+)(?: has| have| just)? (?:sold|stole|crashed|wrecked|totall?ed|gave away)\b|\b(?:sold|crashed|wrecked|totall?ed) (?:his|her|their)\b", re.I)


def plainly(change: dict, said: "list[dict]") -> bool:
    """Do their own words say it so plainly that nobody has to look again? "Sold the swift today, bus from now on": a small
    model saw that "Drives a red Swift" was over, and looking again it said that it wasn't."""
    quote = their_words(change, said)
    if not quote:
        return False
    theirs = {w.rstrip("s") for w in WORDS.findall(quote.lower()) if len(w) > 2}
    whole = next((r["text"] for r in said if r["role"] == "user" and quote.lower()[:40] in (r["text"] or "").lower()), quote)
    if _UNREAL.search(whole) or _BY_ANOTHER.search(quote):
        return False
    for m in change["facts"]:
        for n, (of, by) in enumerate(_PLAINLY):
            # A break-up, a dismissal and a move are their own. Who died and what was sold has to be the one that is known.
            if of.search(m["text"]) and (by.search(quote) or n == 3 and _PUT_DOWN.search(quote) and _ANIMAL.search(m["text"])) and (n < 3 or theirs & {w.rstrip("s") for w in WORDS.findall(m["text"].lower()) if len(w) > 2} - {"has", "have", "named", "the", "and"}
                                                             or kept_out._with_kin(theirs) & kept_out._with_kin(kept_out._words(m["text"])) & set(kept_out._KIN)):
                return True
    return False


_GLADLY = re.compile(r"\b(?:said yes|(?:got|are|we['’]?re|i['’]?m|am) (?:finally )?engaged|(?:got|are|we['’]?re) (?:finally )?married)\b", re.I)


# "My dad died", "maa ammamma chanipoyindi": the person's own, by the word before, and the verb that says it.
_DIED = r"(?:died|passed away|passed on|expired|is no more|chanipo\w*|mar ga?y\w*|guzar ga?y\w*|muri[óo]|ha muerto|est mort\w*|ist (?:\w+ ){0,3}gestorben|morreu|è mort[oa])"
_MINE_DIED = re.compile(rf"\b(?:my|our|maa|naa|mera|meri|mere|hamare|hamari|mi|mein|meine|mon|ma|minha|meu|mia|mio|notre|unser|unsere|nuestro|nuestra)\s+(?:[^\W\d_]+\s+){{0,2}}?(?P<who>[^\W\d_]+)\b(?:\s+[^\W\d_]+){{0,4}}?\s+(?:just\s+|has\s+|have\s+)*{_DIED}\b", re.I)
# Only here: "Anna" and "Mari" are names, and "never mention" is read in English.
_ELSEWHERE = {w: k for k, ws in {"dad": "père pere vater padre papá pai baba abba appa pappa tata", "mom": "mère mere mutter madre mamá mãe maa mama ammi umma aai", "wife": "femme frau esposa mujer biwi patni moglie bharya", "husband": "mari mann esposo marido marito pati shauhar bhartha",
                                  "brother": "frère frere bruder hermano irmão bhai fratello thammudu annayya", "sister": "sœur soeur schwester hermana irmã behen behan sorella akka chelli", "grandma": "oma abuela avó nonna daadi naani", "grandpa": "opa abuelo avô nonno daada thatha",
                                  "son": "fils sohn hijo filho beta figlio koduku", "daughter": "fille tochter hija filha beti figlia kuturu", "dog": "chien hund perro cachorro cane kutta kukka", "cat": "chat katze gato gatto billi pilli"}.items() for w in ws.split()}
_LONG_AGO = re.compile(r"\b(?:ago|years?|when i was|(?:19|20)\d\d|childhood|long time|back then|almost|nearly|thought|dream\w*|if|afraid|scared|would|could|might|happen\w*|character|movie|film|game|novel|story)\b", re.I)


def said_that_they_died(said: "list[dict]", standing: "list[dict]", day: date) -> "tuple[list[dict], str] | None":
    """(the facts that this ends, the sentence in their place), where somebody close died in as many words: a small model on
    this PC reads no Telugu in English letters, and grandmother's birthday would have been wished the next week."""
    for r in said:
        for m in _MINE_DIED.finditer(own_words(r["text"])[:4_000]) if r["role"] == "user" else ():
            who = m["who"].lower()
            key = kept_out._KIN.get(who) or _ELSEWHERE.get(who)
            who, key = (key, None) if key in {"dog", "cat"} else (who, key)
            text = own_words(r["text"])[:4_000]
            sentence = re.split(r"[.!?\n]", text[:m.start()])[-1] + m.group(0) + re.split(r"[.!?\n]", text[m.end():])[0]
            if key is None and not _ANIMAL.fullmatch(who) or _LONG_AGO.search(sentence):
                continue
            words = {w for w in kept_out._KIN if kept_out._KIN[w] == key} if key else {who}
            if key and side_by_side._couple(key):
                words |= {key}
            of_them = [f for f in standing if (w := WORDS.findall(kept_out.leave_alone.plain(f["text"]).lower())) and (w[0] in words or w[0] in {"has", "have"} and len(w) > 2 and w[2] in words) and not re.search(r"\bdied\b", f["text"])]
            if not of_them:
                continue
            named = next((n for f in of_them if (n := side_by_side.somebody(f["text"]))), None)
            name = " " + " ".join(w.capitalize() for w in named[1].split()) if named else ""
            called = {"dad": "Father", "mom": "Mother", "grandma": "Grandmother", "grandpa": "Grandfather"}.get(key or "", (key or who).capitalize())
            return of_them, f"{called}{name} died in {_month(r['text'] or '', day)}."
    return None


def what_is_so_now(old: "list[dict]", quote: str, day: date) -> "str | None":
    """The sentence that takes their place, where the model gave one of them back: what was known, and that it is over."""
    for m in old:
        text = m["text"].rstrip(" .")
        who = side_by_side.somebody(m["text"])
        if who and side_by_side._couple(who[0]) and (glad := _GLADLY.search(quote)):
            return f"Is {'married' if glad.group(0).lower().endswith('married') else 'engaged'} to {' '.join(w.capitalize() for w in who[1].split())} since {_month(quote, day)}."
        if who and side_by_side._couple(who[0]) and _PLAINLY[0][1].search(quote):
            return f"Was with {' '.join(w.capitalize() for w in who[1].split())}; they broke up in {_month(quote, day)}."
        if _PLAINLY[1][1].search(quote) and (job := re.match(r"Works (at|for|as) (.+)$", text)):
            return f"Worked {job.group(1)} {job.group(2)} until {_month(quote, day)}."
        if (_PLAINLY[3][1].search(quote) or _PUT_DOWN.search(quote) and _ANIMAL.search(text)) and who and (has := re.match(r"Has (an? .+)$", text)):
            return f"Had {has.group(1)}, who died in {_month(quote, day)}."
        if _PLAINLY[4][1].search(quote) and (what := re.match(r"(Drives|Rides|Owns|Has) (.+)$", text)):
            return f"{ {'Drives': 'Drove', 'Rides': 'Rode', 'Owns': 'Owned', 'Has': 'Had'}[what.group(1)] } {what.group(2)} until {_month(quote, day)}."
    return None


def what_hangs_on_it(old: "list[dict]", quote: str, standing: "list[dict]") -> "list[dict]":
    """What goes with a break-up or a death: his birthday, what she loves, where they lived together. Not what keeps
    somebody safe, nor "Works with Riya", which may still be so."""
    out: "list[dict]" = []
    for n in (0, 3):
        for m in old:
            if not (_PLAINLY[n][1].search(quote) or n == 3 and _PUT_DOWN.search(quote) and _ANIMAL.search(m["text"])):
                continue
            who = side_by_side.somebody(m["text"])
            if who is None or n == 0 and not side_by_side._couple(who[0]):
                continue
            name = who[1].split()[0]
            begins = re.compile(rf"(?:(?:their |the )?{re.escape(who[0])}\s+)?{re.escape(name)}\b|.*\b(?:lives?|living|moved in|shares|planning|saving|wants|hopes|going|anniversary)\b.*\b{re.escape(name)}\b", re.I)
            out += [f for f in standing if begins.match(f["text"]) and all(f["id"] != x["id"] for x in [*old, *out])]
    return out


def their_words(change: dict, said: "list[dict]") -> str:
    """What they said about it: the model's quote, or the message that plainly says it. "" when there is none."""
    if said_so(change.get("said"), said):
        return change["said"]
    old = " ".join(m["text"] for m in change["facts"])
    for r in reversed(said):
        text = own_words(r["text"])
        if r["role"] == "user" and (any(of.search(old) and by.search(text) for of, by in _PLAINLY) or _PUT_DOWN.search(text) and _ANIMAL.search(old)):
            return text
    return ""


def with_the_name(now: str, old: "list[dict]", quote: str, day: date) -> str:
    """For "Not in a relationship.", which says less than what is known, "Was with Riya; they broke up in December 2026"."""
    who = next((w for m in old if (w := side_by_side.somebody(m["text"])) and side_by_side._couple(w[0])), None)
    if who is None or who[1].split()[0] in now.lower() or not _PLAINLY[0][1].search(quote) or re.search(r"\b(?:engaged|married|said yes)\b", quote, re.I):
        return now
    return f"Was with {' '.join(w.capitalize() for w in who[1].split())}; they broke up in {_month(quote, day)}."


_JUST_NOW = re.compile(r"\b(?:today|tonight|yesterday|yestrday|last night|this (?:morning|afternoon|evening|week)|just|an hour ago|hoy|ayer|anoche|heute|gestern|aujourd['’]hui|hier|oggi|ieri|hoje|ontem|aaj|kal|ivala|ninna|ee ?roju|nenna)\b|ఈరోజు|ఈ రోజు|నిన్న|आज|कल|今日|昨日|今天|昨天", re.I)


_THE_DAY_BEFORE = re.compile(r"\b(?:yesterday|yestrday|last night|ayer|anoche|gestern|hier|ieri|ontem|ninna|nenna)\b|నిన్న|昨日|昨天", re.I)


def _month(quote: str, day: date) -> str:
    """ "December 2026" for "last night", said on New Year's Day."""
    on = day - timedelta(days=1) if _THE_DAY_BEFORE.search(quote) else day
    return f"{_MONTHS[on.month - 1]} {on.year}"


def with_the_month(now: str, quote: str, day: date) -> str:
    """ "Was a designer at Zoho" of somebody dismissed today: since when belongs to it."""
    if re.search(r"\b(?:19|20)\d\d\b", now) or not _JUST_NOW.search(quote):
        return now
    month = _month(quote, day)
    if ". " in now:
        return now
    if re.search(r"\bdied\.?$", now):
        return f"{now.rstrip('.')} in {month}."
    return f"{now.rstrip('.')} until {month}." if re.match(r"(?:Was an? |Worked |Lived )", now) and " until" not in now else now


# "Sam got laid off today, i feel awful for him" ended the person's own job (a 4B model, 2026-12-24).
_AN_EVENT = re.compile(r"\b(?:laid off|fired|sacked|let go|quit(?:s|ting)?|resign(?:ed|s|ing)?|lost (?:his|her|their|the|a|my|our)? ?job|retir(?:ed|es|ing)|promoted|hired|(?:got|found|starts?|started) (?:a|the|his|her|their) (?:new )?job|(?:last|first|final) day|farewell|mov(?:ed|ing|es)|shifted|sold|"
                       r"engaged|married|divorced|broke up|split up|separated|died|passed away|is no more)\b", re.I)
_WHO_DID = re.compile(r"(?P<who>\b(?:(?:my|his|her|their|our|the) (?:\w+ )?)?[^\W\d_]+)(?:['’]s)?\s+(?:(?:just|finally|also|really|actually|already|has|have|had|got|get|gets|is|was|were|been|be|are|today|yesterday|now|they|then|getting|being|officially|no longer|not)\s+)*$", re.I)
_OURS_TOO = re.compile(r"\b(?:i|we|me|us|i['’]?m|i['’]?ve|we['’]?re|we['’]?ve|team|everyone|everybody|all|both|company|office|department|floor|half)$", re.I)


_ALONE, _NOT_ALONE = re.compile(r"\balone\b", re.I), re.compile(r"\b(?:moved in|(?:not|no longer|isn['’]?t|never) alone|(?:lives?|living|stays?|staying) with me|new (?:room|flat|house)mate)\b", re.I)


def another_did(quote: str, old: str) -> bool:
    """Is what is told somebody else's: neither the person's, nor of whom this fact speaks? Of all that is told: "bruno
    died on monday and yesterday they fired me" is about a dog and about a job."""
    if _ALONE.search(old) and _NOT_ALONE.search(quote):
        return False                                # the cousin moved in, and nobody lives alone here any more
    events = list(islice(_AN_EVENT.finditer(quote), 40))
    return bool(events) and all(_by_another(quote, m, old) for m in events)


def _by_another(quote: str, event: "re.Match[str]", old: str) -> bool:
    before = re.split(r"[.,;!?\n]|\b(?:and|but) (?=(?:yesterday|today|then|now|they|he|she|i|we|my)\b)", quote[max(0, event.start() - 200):event.start()])[-1]
    after = quote[event.end():]
    # "They fired tariq": it happened to the one who is named after it, and a fact of Tariq's can end with it.
    if (to := _TO_WHOM.match(after)) and re.fullmatch(r"fired|sacked|let go|laid off|promoted|hired", event.group(0), re.I) and (whom := kept_out._with_kin(kept_out._words(to["whom"]))) \
            and to["whom"].lower().split()[-1] not in _NOT_WHO | {"me", "us", "everyone", "everybody", "half", "all", "most", "two", "three", "ten"} and not re.search(r"\b(?:i|we|me|us)\b", quote[max(0, event.start() - 12):event.start()], re.I):
        return whom.isdisjoint(kept_out._with_kin(kept_out._words(old)))
    # "The airline moved my flight": what is mine is moved, whoever did it.
    if re.match(r"\s*(?:with |from |on )?(?:me|us|my|our)\b", after, re.I) or re.search(r"\b(?:and (?:i|me)|(?:me|i) (?:and|n|&) \w+|we|i)\b[^.,;!?]{0,25}$", before, re.I):
        return False
    who = _WHO_DID.search(before)
    # "Heyyy promoted!!!", "btw sold the car": nobody is called heyyy, or btw.
    if who is None or _OURS_TOO.search(who["who"]) or re.sub(r"(\w)\1+$", r"\1", who["who"].lower()) in _NOT_WHO or who["who"].lower() in _NOT_WHO:
        return False
    # "Father Ramesh died": he is both.
    theirs = kept_out._with_kin(kept_out._words(" ".join(before[:who.end("who")].split()[-3:]))) - {"my", "his", "her", "their", "our", "the"}
    return theirs.isdisjoint(kept_out._with_kin(kept_out._words(old)))


_TO_WHOM = re.compile(r"\s+(?P<whom>(?:my |our |his |her )?[^\W\d_]+)\b", re.I)
_NOT_WHO = frozenset("btw also fyi update ps longer were im ive weve haha lmao ugh ouch sorry wait actually honestly basically guys everybody my our the a so and but ok okay then well today yesterday tonight now finally just got been this morning week month night last hey god omg wow lol yes yeah no not never news guess what it its that he she they him her them".split())


_OCCASIONS = frozenset("wedding engagement exam interview flight trip house flat job project meeting party concert appointment".split())


def _nouns(text: str) -> "set[str]":
    return {w for w in WORDS.findall(text.lower()) if w in _OCCASIONS or len(w) > 3 and w not in kept_out._KIN and w not in _NOT_WHO and w not in kept_out._NO_NAME and not kept_out._DOES.match(w)}


def about_another(now: str, old: str) -> bool:
    """Is `now` about somebody `old` doesn't speak of? "Friend's girlfriend cheated on him" had taken the place of "Has a
    girlfriend named Riya" (2026-12-24)."""
    whose, who = over._read(now)[0], side_by_side.somebody(now)
    if whose == "" or whose in _NOT_WHO:
        return False
    # "Father Ramesh died": he is both.
    if who is None and re.match(r"[^\W\d_]+", now).group(0).lower() not in kept_out._KIN and _nouns(now) & _nouns(old):
        return False                                    # "Riya called off the wedding", and "Wedding is on 14 February"
    called = {whose} | ({who[0], who[1].split()[0]} if who and whose in who[1].split() + [who[0]] else set())
    return not kept_out._with_kin(called) & kept_out._with_kin(kept_out._words(old))


_AWAITED, _IS_BORN = re.compile(r"\b(?:due|expecting|pregnant)\b", re.I), re.compile(r"\b(?:born|birth|baby (?:is|has|arrived|came)|delivered)\b", re.I)


def ends_it(old: str, now: str, quote: str) -> bool:
    """Is what happened of the kind that can end this fact?"""
    if _AWAITED.search(old) and _IS_BORN.search(f"{now} {quote}"):
        return True                                 # "Wife Anu is due in January", and "Has a daughter named Tara, born on ..."
    if another_did(quote, old):
        return False
    if side_by_side.somebody_else(now, old) or about_another(now, old):
        return False                                # "Sister Lakshmi lives in Guntur", and "Lives in Delhi now"
    kinds = [by for of, by in _ENDS if of.search(old)]
    return not kinds or any(by.search(now) or by.search(quote) for by in kinds) or any(of.search(old) and by.search(quote) for of, by in _PLAINLY) or _PUT_DOWN.search(quote) is not None and _ANIMAL.search(old) is not None or side_by_side.one_place(now, old)


_A_DAY = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\b|\b(?P<m2>{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\.? (?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)", re.I)


def the_day_they_said(note: dict, key: str, said: "list[dict]", known: str = "") -> None:
    """ "On 3 january" had become "on 1 Jan 2027". A month they named with one day has that day, but for a day that is known
    from before ("moved to the 30th; was meant to be 28 December")."""
    before = {((m["m"] or m["m2"]).lower(), int(m["d"] or m["d2"])) for m in _A_DAY.finditer(known)}
    days: "dict[str, set[int]]" = {}
    for r in said:
        for m in _A_DAY.finditer(r["text"] or "") if r["role"] == "user" else ():
            days.setdefault((m["m"] or m["m2"]).lower(), set()).add(int(m["d"] or m["d2"]))
    for m in _A_DAY.finditer(note[key]) if days else ():
        month, day = (m["m"] or m["m2"]).lower(), int(m["d"] or m["d2"])
        if (theirs := days.get(month)) and day not in theirs and len(theirs) == 1 and (month, day) not in before:
            right = theirs.copy().pop()
            note[key] = note[key].replace(m.group(0), re.sub(rf"\b{day}(?=\b|st|nd|rd|th)", str(right), m.group(0)), 1)
            if isinstance(note.get("when"), str) and re.fullmatch(rf"\d{{4}}-{[x[:3].lower() for x in _MONTHS].index(month) + 1:02d}-{day:02d}", note["when"]):
                note["when"] = note["when"][:8] + f"{right:02d}"


_FEW = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_A_REL = re.compile(r"\b(?:the )?(?P<two>day after tomorrow)\b|\b(?P<one>tomorrow|tmrw|tmr|tmw)\b|\b(?P<now>tonight|today|this (?:morning|evening|afternoon))\b|\b(?P<past>yesterday|last night)\b|\b(?:at |by )?(?:the )?(?P<end>end of (?:the|this) month)\b|\bin (?P<n>\d{1,2}|two|three|four|five|six|seven) days\b|\bin (?P<w>a|one|two|three) weeks?\b", re.I)


def _meant_day(m: "re.Match[str]", day: date, hour: int) -> date:
    if m["two"]:
        return day + timedelta(days=2)
    if m["one"]:
        return day if hour < 5 else day + timedelta(days=1)          # at half past one "tomorrow" has begun
    if m["now"]:
        return day
    if m["past"]:
        return day - timedelta(days=1)
    if m["end"]:
        return (day.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    n = m["n"] or m["w"]
    return day + timedelta(days=(int(n) if n.isdigit() else _FEW[n.lower()]) * (7 if m["w"] else 1))


def the_day_it_means(note: dict, said: "list[dict]", day: date, hour: int, key: str = "text") -> None:
    """ "Exam tomorrow at 9", with the date of today: a day later both are wrong. The day is worked out here, and written."""
    if rel := _A_REL.search(note[key]):
        on = _meant_day(rel, day, hour)
        if not rel["end"]:                  # "at the end of the month" can be read a week later, "tomorrow" can't
            begins = rel.start() == 0 and re.match(r"\s+(?:is|was|would|will)\b", note[key][rel.end():]) is not None        # "Today would have been ten years"
            note[key] = f"{note[key][:rel.start()]}{'' if begins else 'on '}{on.day} {_MONTHS[on.month - 1]}{note[key][rel.end():]}"
        if key == "text":
            note["when"] = on.isoformat()
        return
    if key != "text":
        return
    words = {w for w in WORDS.findall(note["text"].lower()) if len(w) > 3}
    for r in said:
        text = r["text"] or ""
        rels = list(_A_REL.finditer(text))
        # They named one day, and it isn't the one that was written down with it.
        if r["role"] == "user" and len(rels) == 1 and not rels[0]["now"] and not rels[0]["past"] and words & set(WORDS.findall(text.lower())) and not _A_DAY.search(text) and not _A_DAY.search(note["text"]) \
                and not re.search(rf"\b(?:{'|'.join(_WEEKDAYS)})\b", f"{text} {note['text']}", re.I):
            note["when"] = _meant_day(rels[0], day, hour).isoformat()
            return


_I_AM = ((re.compile(r"(?:(?<=^)|(?<=[.!?] ))(?:(?:is|feels|literally|so|absolutely) )*(?:dead|dying)(?: inside| here)?(?:[.!]+\s*|$)", re.I), ""), (re.compile(r"[,;.]?\s*\bi['’]?m (?:so |literally |actually )*(?:dying|dead|gonna die|going to die)\b(?: here| inside)?", re.I), ""), (re.compile(r"(?:(?<=^)|(?<=[.!?] ))i['’]?(?:m| am)\b ", re.I), "Is "), (re.compile(r"(?:(?<=^)|(?<=[.!?] ))i(?:['’]ve| have)\b ", re.I), "Has "),
         (re.compile(r"(?:(?<=^)|(?<=[.!?] ))i (?P<v>\w)", re.I), lambda m: m["v"].upper()), (re.compile(r"\b(and|but|so|because) i['’]?m\b", re.I), r"\1 is"), (re.compile(r"\b(and|but) i (?=\w)", re.I), r"\1 "), (re.compile(r"\bi['’]?m\b", re.I), "they're"), (re.compile(r"\bi\b(?!['’.])", re.I), "they"))


def in_the_third_person(text: str) -> str:
    """The notes are written without a subject. "Results come out the day after tomorrow, i'm dying" was kept as it was
    said, for the next chat to read."""
    text = re.sub(r"\b(?P<who>[A-Z][^\W\d_]+) and [Ii]\b", r"They and \g<who>", text)
    for i, theirs in _I_AM:
        text = i.sub(theirs, text)
    return re.sub(r"\bwe\b", "they", text)


_SECRET = re.compile(r"\b(?:do(?:n['’]?t| not)|never) (?:you )?(?:ever )?tell (?:my )?(?P<who>[^\W\d_]+)|\bmy (?P<who2>[^\W\d_]+) (?:does(?:n['’]?t| not)|must(?:n['’]?t| not)|can(?:['’]?t|not)) (?:know|find out)|\b(?:have|has)(?:n['’]?t| not) told (?:my )?(?P<who3>[^\W\d_]+)|\b(?:it['’]?s|its) (?:a|gonna be a) (?:surprise|secret)\b", re.I)
_SAYS_SO = re.compile(r"\b(?:secret\w*|surprise\w*|(?:does(?:n['’]?t| not)|not to|is(?:n['’]?t| not) to) (?:want|know|tell|be told)|has(?:n['’]?t| not) told|nobody (?:is|knows)|not (?:yet )?(?:know|told)|without telling|hid\w*)\b", re.I)


def still_a_secret(note: dict, said: "list[dict]") -> None:
    """ "Don't tell my wife, but i got her a ring": without the first half the note tells her."""
    if _SAYS_SO.search(note["text"]):
        return
    words = {w for w in WORDS.findall(note["text"].lower()) if len(w) > 3}
    for r in said:
        text = r["text"] or ""
        if r["role"] == "user" and (m := _SECRET.search(text)) and words & set(WORDS.findall(text.lower())):
            who = (m["who"] or m["who2"] or m["who3"] or "").lower()
            more = f" Doesn't want their {who} to know." if who in kept_out._KIN or who in {"parents", "family", "friends", "kids"} else " It's a secret."
            note["text"] = (note["text"].rstrip() + more)[:LONGEST] if len(note["text"]) + len(more) <= LONGEST else note["text"]
            return


def not_so_any_more(facts: "list[dict]") -> None:
    """A model that sees more has said what holds again, and what doesn't ("Lives with Riya"). Where it hasn't, all of it. In
    the same way for a loss: what it wrote in the place of "Is pregnant" stays, and where it wrote nothing that goes."""
    from . import service
    for m in facts:
        if (now := service.get(m["id"])) and not now.get("deleted_at") and not now.get("superseded_by"):
            service.forget(m["id"])


# "I lost the baby last night": a small model saw it, and asked to look again it said that it wasn't so. "Is pregnant and
# due in July" would have been there the next morning. Words as plain as these need no second opinion.
_LOST_THE_BABY = re.compile(r"\b(?:lost|losing) (?:the|our|my) (?:baby|babies|twins?|pregnancy)\b(?!['’]s)|\bhad a (?:miscarriage|stillbirth)\b|\b(?:i|we) (?:have |just )?miscarried\b|\bbaby (?:was|is) (?:still ?born)\b|\bno (?:more )?heartbeat\b", re.I)
_NEARLY = re.compile(r"\b(?:almost|nearly|afraid|scared|fear|worried|what if|if|might|could|dreamt?|in my (?:novel|story)|(?:my|a) friend|sister|cousin|she|her|colleague|neighbou?r)\b", re.I)
_EXPECTING = re.compile(r"\b(?:pregnan\w*|expecting|due (?:in|on)|baby (?:shower|is due|name)|names? for the baby|nursery|antenatal|prenatal)\b", re.I)


def no_longer_expecting(said: "list[dict]") -> "list[dict]":
    from . import service
    for r in said:
        for m in _LOST_THE_BABY.finditer(own_words(r["text"])) if r["role"] == "user" else ():
            sentence = re.split(r"[.!?\n]", own_words(r["text"])[:m.start()])[-1] + m.group(0)
            if not _NEARLY.search(sentence):
                return [f for f in service.live(limit=5_000) if not f.get("superseded_by") and _EXPECTING.search(f["text"])]
    return []


_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def the_weekday_they_said(note: dict, said: "list[dict]", day: date) -> None:
    """ "Interview on Monday", with the date of a Friday: the next Monday from the day of the chat."""
    if not isinstance(note.get("when"), str) or not (on := re.findall(rf"\b({'|'.join(_WEEKDAYS)})\b", note["text"].lower())) or len(set(on)) != 1:
        return
    try:
        when = date.fromisoformat(note["when"])
    except ValueError:
        return
    n = _WEEKDAYS.index(on[0])
    if when.weekday() != n and when >= day and not re.search(r"\d{1,2}(?:st|nd|rd|th)? [A-Z][a-z]{2}|\blast\b", note["text"]) and any(on[0] in (r["text"] or "").lower() for r in said if r["role"] == "user"):
        note["when"] = (day + timedelta(days=(n - day.weekday()) % 7 or 7)).isoformat()


# "Riya and I are back together!!!": a small model answered it with the break-up once more. In words as plain as these no
# model has to be asked. Not "i wish we were", "are we back together?" or "riya and anil are back together".
_TOGETHER = re.compile(r"\b(?:(?:we|(?:me|i) (?:and|n|&|\+) (?P<a>\w+)|(?P<b>\w+) (?:and|n|&|\+) (?:i|me))(?:['’]?re| are| r)?(?: finally| officially)?(?: got)? back together|(?:i['’]?m|i am|got) back (?:together )?with (?P<c>\w+))\b(?P<rest>[^.!?\n]*)(?P<end>.?)", re.I)
_ONLY_A_WISH = re.compile(r"\b(?:wish\w*|if|hop(?:e|ing)|wants?|dream\w*|maybe|might|would|should|could|imagine|pretend\w*|never|not|n['’]t|almost|until|when|were)\b", re.I)
BROKEN_UP = re.compile(r"\b(?:broke up|split up|separated|divorced)\b", re.I)
IT_ENDED = re.compile(BROKEN_UP.pattern + r"|\b(?:called off|cancell?ed)\b", re.I)


_ON_AGAIN = re.compile(r"\b(?P<what>wedding|marriage|engagement|trip|party|concert|move|flight|match|show)(?:['’]?s| is| are)(?: finally| actually)? (?:back on|on again)\b(?P<rest>[^.!?\n]*)(?P<end>.?)", re.I)
_CALLED_OFF = re.compile(r"\b(?:called off|cancell?ed)\b", re.I)
# What had been put away holds again only where they speak of a return. Asked, a small model said so of the job at Zoho, on
# the first day at Freshworks.
_A_RETURN = re.compile(r"\b(?:back|again|return\w*|rejoin\w*|alive|found|made up|prank\w*|jok\w+|kidding|false alarm|after all|still|never (?:left|happened|mind)|didn['’]?t|reconcil\w*|patched|came home|undo|wrong|mistake)\b", re.I)


def speaks_of_a_return(said: "list[dict]") -> bool:
    mine = " ".join(r["text"] or "" for r in said if r["role"] == "user")
    return _A_RETURN.search(mine) is not None or not in_english(mine)


def together_again(said: "list[dict]") -> "list[dict]":
    """The kept break-up that this ends. Taken out, it gives back what it had put away: that she is there, her birthday."""
    from . import service
    off = [m for m in service.live(limit=5_000) if not m.get("superseded_by") and _CALLED_OFF.search(m["text"])]
    on = [e for r in said if off and r["role"] == "user" for m in _ON_AGAIN.finditer(r["text"] or "") if m["end"] != "?"
          and not _ONLY_A_WISH.search(re.split(r"[.!?\n]", (r["text"] or "")[:m.start()])[-1] + m.group(0)) for e in off if m["what"].lower() in e["text"].lower()]
    if on:
        return on
    ended = [m for m in service.live(limit=5_000) if not m.get("superseded_by") and BROKEN_UP.search(m["text"])]
    out: "list[dict]" = []
    for r in said if ended else ():
        for m in _TOGETHER.finditer(r["text"] or "") if r["role"] == "user" else ():
            sentence = re.split(r"[.!?\n]", (r["text"] or "")[:m.start()])[-1] + m.group(0)
            if m["end"] == "?" or _ONLY_A_WISH.search(sentence):
                continue
            who = (m["a"] or m["b"] or m["c"] or "").lower()
            meant = [e for e in ended if who and who in {w.lower() for w in WORDS.findall(e["text"])}] or (ended if len(ended) == 1 and who in {"", "him", "her", "them", "my", "she", "he"} else [])
            out += [e for e in meant if e not in out]
    return out


def not_yet(now: str, quote: str) -> bool:
    """A plan or an if: "if i get the job at google i'm moving to dublin" had ended "Lives in Pune" (a small model, 2026-12-24)."""
    return _PLANNED.search(now) is not None or _AN_IF.search(quote) is not None


def as_they_said(line: dict, key: str, said: "list[dict]", seen: "set[str]", day: date, known: str = "", hour: int = 12) -> None:
    """One line of the model's, put right where the person's words say otherwise."""
    line[key] = re.sub(r"\b(?:my|our)\b", "their", not_in_the_future(not_our_example(line[key], seen), day))
    the_day_they_said(line, key, said, known)
    if key != "text":
        the_day_it_means(line, said, day, hour, key)
    if key == "text":
        line[key] = re.sub(r"(?:(?<=^)|(?<=[.!?]\s))[^.!?]*\?+\s*", "", line[key]).strip()          # a question is no note
        the_day_it_means(line, said, day, hour)
        line[key] = in_the_third_person(line[key])
        the_weekday_they_said(line, said, day)
        still_a_secret(line, said)
