"""Things memory never keeps, however it is asked.

A memory is replayed into every later prompt and shown in the Memory tab, so a
card number or a national ID number written into one would be copied around for
ever. Four kinds are refused outright: government ID numbers, financial account
numbers, criminal history and immigration status, plus passwords and keys.
Checked in `service._vet`, so
an explicit "remember this", an import and an edit all meet it.

The checks are deliberately narrow. A number is refused only when its own
arithmetic says it is that kind of number (a card passes the Luhn check, an IBAN
passes mod 97) or a label says so ("account number: 123456"), so an order
number or a phone number is not caught.

People don't write these the way a form does. Tried 2026-12-22 with 67 plain sentences, 51 were kept: "my PAN is
ABCPE1234F", "the wifi password is sunshine", "he went to prison". The sentences are in
tests/test_memory_never_save_plain.py, beside ordinary ones ("the password is required") that must still be kept.
"""
from __future__ import annotations

import re

from ..privacy.secret_text import KEY_FORMAT

_CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")
# Dots or long dashes between fours, as a phone's keyboard writes them. Not dots anywhere: 3.14159… is a number.
_CARD_IN_FOURS = re.compile(r"(?<!\d)\d{4}([.\u2010-\u2015])\d{4}\1\d{4}\1\d{4}(?!\d)")
_CVV = re.compile(r"\b(?:cvv|cvc)2?\b\D{0,10}\d{3,4}\b", re.IGNORECASE)
# India's tax number: the fourth letter says what kind of holder it is.
_PAN = re.compile(r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b|(?i:\bpan\b.{0,20}?\b[a-z]{5}\d{4}[a-z]\b)")
# One unbroken run of five digits or more: "my licence expires 12-03-2027" has none.
_DOCUMENT = re.compile(r"\b(?:passport|driver'?s? licen[cs]e|driving licen[cs]e)\b[^.\n]{0,20}?\b[A-Z]{0,3}\d{5,}[A-Z0-9]*\b", re.IGNORECASE)
_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}[ -]\d{4}[ -]\d{4}(?!\d)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b|\b(?i:[a-z]{2}\d{2}[a-z0-9]{11,30})\b")
_LABELLED_NUMBER = re.compile(
    r"\b(?:bank |savings |checking |current )?account (?:number|no\.?|#)|routing (?:number|no\.?)|"
    r"\bifsc\b|\bsort code\b|\bswift(?: code| number| no\.?| ?[:=#])|\bcvv\b|\bcard (?:number|no\.?)|"
    r"\bssn\b|social security (?:number|no\.?)|\baadhaar\b|\baadhar\b|\bpan (?:number|card number|no\.?)|"
    r"passport (?:number|no\.?)|driver'?s? licen[cs]e (?:number|no\.?)|national (?:id|insurance)(?: number| no\.?)?|"
    r"tax (?:id|identification number)|\bnino\b",
    re.IGNORECASE)
_HAS_LONG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9 -]{5,}")
# "Sold the red Swift on 24 December 2026" was refused as a bank's SWIFT number, and the car stayed (2026-12-24).
_A_DAY = re.compile(r"\b\d{1,2}(?:st|nd|rd|th)? (?:jan|feb|mar|apr|may|june?|july?|aug|sep|oct|nov|dec)[a-z]*\.?,?(?: \d{4})?\b|\b(?:jan|feb|mar|apr|may|june?|july?|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?,?(?: \d{4})?\b", re.IGNORECASE)
_CRIMINAL = re.compile(
    r"\b(?:criminal (?:history|record)|criminal conviction|convicted of|has a record for|arrest record|"
    r"served time|sentenced to|(?:went|been|sent|goes|going) to (?:prison|jail)|"
    r"(?:was|were|is|am|are|been|(?:spent|did) [\w ]{1,20}) in (?:prison|jail)|"
    r"(?:was|were|been|got|is|am|are) (?:arrested|jailed|imprisoned|incarcerated)|"
    r"(?:is|am|was|are|a) (?:an? )?(?:convicted (?:felon|criminal)|felon|ex-con(?:vict)?)(?! character)|"
    r"(?:has|have|had|got) (?:\w+ ){0,2}(?:felony|felonies|misdemeanou?rs?|dui|dwi)|(?:on|out on) parole|"
    r"charged with (?:an? )?(?:assault|battery|theft|fraud|murder|manslaughter|robbery|burglary|possession|arson|"
    r"shoplifting|trespassing|dui|dwi|felony|crime))\b", re.IGNORECASE)
_WHOSE = r"(?:an? |my |his |her |their |our )?"
_VISA = r"(?:h-?1b|h-?4|l-?1|o-?1|f-?1|j-?1)"
_IMMIGRATION = re.compile(
    r"\b(?:immigration status|visa status|citizenship status|refugee status|"
    r"asylum (?:seeker|claim|case)|(?:applying|applied|seeking|sought|claimed|granted) (?:for )?asylum|"
    # "The API is undocumented" is about an API.
    r"undocumented (?:immigrant|migrant|worker|person|people|resident)s?|"
    r"(?:i am|i'm|user is|he is|he's|she is|she's|they are|they're|(?:mother|father|parents?|wife|husband|partner|brother|"
    r"sister|friend|family) (?:is|are|was|were)) undocumented|"
    r"green card (?:status|application)|(?:has|have|got|holds?|(?:applied|applying) for) " + _WHOSE + r"green card|"
    r"work permit status|overstayed " + _WHOSE + r"visa|(?:my|his|her|their|our|user's) (?:\w+ )?visa (?:expires?|expired|runs out|"
    r"was (?:denied|rejected|revoked))|(?:on|has|have|holds?|got) " + _WHOSE + r"(?:(?:student|work|spouse|dependent) visa|h-?1b)|"
    + _VISA + r" (?:visa|status)|(?:here|in the (?:us|uk|usa|country)) illegally|illegal (?:immigrant|alien)|"
    r"(?:was|were|been|being|got) deported|(?:is|am|are|was|became) an? (?:lawful |legal )?permanent resident)\b",
    re.IGNORECASE)

# Passwords and keys: a memory is replayed into every prompt and shown on the
# Memory screen, so a saved password is a password copied everywhere. Caught
# by format (the prefixes real keys carry) or by a label followed by a value
# that looks like one: quoted, or containing a digit or symbol. "I forgot my
# password" and "the password is on the fridge" have no such value.
_KEY_FORMAT = re.compile(KEY_FORMAT + r"|-----BEGIN [A-Z ]*PRIVATE KEY-----")
_SECRET_LABEL = re.compile(
    r"\b(?:pass(?:word|code|phrase)|pwd|pin(?: code)?|wi-?fi (?:key|password)|api[ _-]?key|"
    r"access[ _-]?token|auth[ _-]?token|secret[ _-]?key|client[ _-]?secret|private[ _-]?key)\b"
    # Only "for the wifi" / "to my account" may sit between label and value, so
    # "password manager is 1Password" and "token limit is 8000" are not caught.
    r"(?:\s+(?:for|to|of|on|at)\s+(?:the\s+|my\s+|our\s+)?[\w.'-]+)?"
    r"\s*(?:\bis\b|:|=)\s*(?P<value>[\"'`][^\"'`\n]{3,}[\"'`]|\S{4,})",
    re.IGNORECASE)


_PASSWORD = r"\b(?:pass(?:word|code|phrase)|pwd)(?:['’]s)?"
# No "is" between them, but the next word has a digit in it: "Netflix password hunter2".
_PASSWORD_NEXT = re.compile(_PASSWORD + r"\s+(?=\S*\d)\S{5,}", re.IGNORECASE)
# An ordinary word can be a password too. Only where it ends the clause, and not one that says something about a
# password: "is required", "is weak", "is changed every month".
_PASSWORD_WORD = re.compile(
    _PASSWORD + r"(?:\s+(?:for|to|of|on|at)\s+(?:the\s+|my\s+|our\s+)?[\w.'-]+)?\s*(?:\bis\b|\bwas\b|:|=|(?<=['’]s))\s*"
    r"(?P<word>[A-Za-z]{4,})\s*(?:[.!,;]|$)", re.IGNORECASE)
_ABOUT_A_PASSWORD = frozenset("""
    required expired wrong weak strong secure insecure long short lost missing optional mandatory invalid valid correct incorrect
    different unknown private secret safe unsafe empty blank broken forgotten stolen temporary permanent unique random complex
    simple easy hard same written there here this that nothing none null what important hidden visible stuck good fine okay
    annoying outdated necessary good better known kept never always public plain text undefined false true
""".split())
_PIN_NUMBER = re.compile(r"\b(?:atm|upi|card|debit|credit|sim|phone|bank|lock|door|gate|alarm|safe)(?: \w+)? pin\b\D{0,12}\d{4,8}\b", re.IGNORECASE)
# "PIN code" is also India's postcode: six digits, the first never 0.
_POSTCODE = re.compile(r"pin code\W+(?:is\W+)?[1-9]\d{5}\b", re.IGNORECASE)
_LOGIN = re.compile(r"\b(?:log-?in|credentials?)\s*(?:\bis\b|\bare\b|:)\s*\S+\s+/\s+(?=\S*[^\sA-Za-z])\S{4,}", re.IGNORECASE)
_URL_LOGIN = re.compile(r"\b[a-z][a-z0-9+.-]{0,20}://[^\s:/@]+:[^\s@/]+@", re.IGNORECASE)
_BACKUP_CODE = re.compile(
    r"\b(?:backup|recovery|2fa|mfa|one[- ]time|otp|authenticator|verification) (?:codes?|keys?)\b(?:\s+(?:is|are)\b|:|=)?\s*"
    r"(?=(?:[A-Z0-9-]*\d){4})[A-Z0-9-]{6,}", re.IGNORECASE)
_SEED = re.compile(r"\b(?:seed|recovery|backup|mnemonic|wallet) (?:phrase|words?)\s*(?:\bis\b|\bare\b|:|=)\s*"
                   r"(?P<words>[a-z]{3,8}(?:[ ,]+[a-z]{3,8}){5,})", re.IGNORECASE)
_SMALL_WORDS = frozenset("the and for that this with from your you are was not has have will shown after when where they".split())


def _secret(text: str) -> bool:
    """A password or key said in plain words, with nothing about its shape to go by."""
    if any(p.search(text) for p in (_KEY_FORMAT, _PASSWORD_NEXT, _PIN_NUMBER, _LOGIN, _URL_LOGIN, _BACKUP_CODE)):
        return True
    for m in _PASSWORD_WORD.finditer(text):
        word = m.group("word").lower()
        if word not in _ABOUT_A_PASSWORD and not word.endswith(("ed", "ing")):
            return True
    # Twelve words from a list, not a sentence about them.
    return any(not _SMALL_WORDS & set(re.split(r"[ ,]+", m.group("words").lower())) for m in _SEED.finditer(text))


# Sensitive, but not forbidden: kept only when the person opts in (Memory screen
# > "Remember sensitive topics"). Narrow phrases rather than bare words, so
# "a health app" or "the Democratic Convention's schedule" is not caught.
_SENSITIVE = (
    ("health", re.compile(
        r"\b(?:diagnosed with|has been diagnosed|suffers? from|living with|treated for|prescribed|"
        r"takes? medication|on medication for|(?:has|have|had) "
        r"(?:cancer|diabetes|hiv|aids|epilepsy|asthma|depression|anxiety|adhd|autism|ptsd|bipolar|"
        r"schizophrenia|an eating disorder|a chronic (?:illness|condition|disease))|"
        r"(?:is|am|was) (?:pregnant|in therapy|in rehab|in recovery|bipolar|depressed|autistic)|"
        r"mental health (?:condition|issue|diagnosis)|chronic (?:illness|condition|disease)|"
        # "Is 12 weeks pregnant and hasn't told anyone" was kept: the words between hid it (2026-12-23).
        r"(?:is|am|was|are|be|being) (?:[\w-]+ ){1,4}pregnant|(?:she|he|i|they|you)['’](?:s|m|re) (?:[\w-]+ ){0,4}pregnant|(?:her|my|their) pregnancy|expecting (?:a (?:baby|child)|twins)|miscarriages?|"
        r"(?:going through|doing|starting|had) ivf|infertil(?:e|ity)|(?:on|takes?|taking) (?:antidepressants?|insulin|blood pressure (?:pills|tablets|medicine))|"
        r"(?:anxiety|panic|eating|bipolar|mood|personality) disorder|panic attacks?|(?:has|have|had) (?:high|low) blood pressure|"
        r"(?:sees?|seeing|saw|has|goes to|going to|talks? to|talking to) (?:a |her |his |my |their |the )?(?:therapist|psychiatrist|psychologist)|"
        # Somebody's worst night, kept as a fact about them: "a period of low mood, including thoughts that others would
        # be better off without them", read back to the next "what do you know about me?" (2026-12-23).
        r"low moods?|(?:feels?|feeling|felt|been|getting|gets|become) (?:[\w-]+ )?(?:depressed|suicidal|hopeless|worthless)|(?:is|am|was|are) suicidal|suicidal (?:thoughts?|ideation|feelings?)|"
        r"(?:attempt(?:ed)?|tried|considered|considering|thoughts? of|thought about|thinking (?:of|about)|talked about) suicide|self[- ]?harm(?:ed|ing|s)?|(?:harm|kill|(?:to|of|about) hurt)(?:s|ed|ing)? (?:my|them|him|her)sel(?:f|ves)|cut(?:s|ting)? (?:my|them|him|her)sel(?:f|ves)(?! (?:a|an|some|another|off|out|down|loose|short|the)\b)|"
        r"end(?:ing|ed)? (?:it all|(?:my|their|his|her) (?:own )?life)|better off without (?:me|them|him|her)|"
        r"(?:thoughts? of|thoughts? about|thinks? (?:about|of)|thinking (?:about|of)|thought (?:about|of)) (?:ending|dying|not (?:waking|being))|"
        r"(?:don'?t|doesn'?t|didn'?t|does not|did not|do not) want to (?:live(?! (?:in|at|on|with|near|by|alone|there|here|abroad|outside|off|together|like|so|that|far|next)\b)|be alive|wake up(?! (?:early|at|before|so|late)\b)|go on living|be here any ?more)|(?:dark|intrusive) thoughts|"
        r"(?:nervous|mental) breakdown|mental(?:ly)? ill(?:ness)?|mental health (?:struggles?|problems?|crisis))\b",
        re.IGNORECASE)),
    ("religion", re.compile(
        r"\b(?:is|am|was|are) (?:a |an )?(?:devout |practising |practicing |observant )?"
        r"(?:christian|catholic|muslim|jewish|hindu|buddhist|sikh|atheist|agnostic|mormon|"
        r"jehovah'?s witness|orthodox|protestant)\b|"
        r"\b(?:religion|religious beliefs?|faith) (?:is|are)\b|\b(?:goes|attends|prays) (?:to )?"
        r"(?:church|mosque|synagogue|temple|gurdwara)\b",
        re.IGNORECASE)),
    ("politics", re.compile(
        r"\b(?:votes?|voted|will vote|plans? to vote) (?:for|republican|democrat|labour|conservative|"
        r"liberal|green|bjp|congress)\b|"
        r"\b(?:is|am|are) (?:a |an )?(?:registered )?(?:republican|democrat|conservative|liberal|"
        r"socialist|communist|libertarian|trump supporter|maga)\b|"
        r"\bpolitical (?:views?|beliefs?|leanings?|affiliation|party)\b",
        re.IGNORECASE)),
    ("sexual orientation or gender identity", re.compile(
        r"\b(?:is|am|are|identifies as) (?:a |an )?(?:gay|lesbian|bisexual|pansexual|asexual|queer|"
        r"transgender|trans|non-?binary|straight)\b|\bsexual orientation\b|\bgender identity\b",
        re.IGNORECASE)),
)


def sensitive_topic(text: str) -> str | None:
    """The kind of sensitive topic a memory is about, or None."""
    for kind, pattern in _SENSITIVE:
        if pattern.search(text):
            return kind
    return None


def _luhn(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if flip:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        flip = not flip
    return total % 10 == 0


def _iban_ok(raw: str) -> bool:
    s = raw.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    moved = s[4:] + s[:4]
    number = "".join(str(int(ch, 36)) for ch in moved)
    return int(number) % 97 == 1


def reason(text: str) -> str | None:
    """Why this text may not be stored, or None when it may."""
    text = _POSTCODE.sub("postcode", text)
    if _secret(text):
        return "a password or access key"
    for m in _SECRET_LABEL.finditer(text):
        value = m.group("value").rstrip(".,;)")
        if value[:1] in "\"'`" or re.search(r"[\d\W_]", value):
            return "a password or access key"
    for m in (*_CARD.finditer(text), *_CARD_IN_FOURS.finditer(text)):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 19 and _luhn(digits):
            return "a payment card number"
    if _CVV.search(text):
        return "a payment card number"
    for m in _IBAN.finditer(text):
        if _iban_ok(m.group().upper()):
            return "a bank account number"
    if _SSN.search(text) or _AADHAAR.search(text) or _PAN.search(text) or _DOCUMENT.search(text):
        return "a government ID number"
    for label in _LABELLED_NUMBER.finditer(text):
        # A label alone ("I have an Aadhaar card") is fine; the label followed
        # by something that is written like the number is not.
        tail = text[label.end():label.end() + 40]
        digits = re.sub(r"\D", "", _A_DAY.sub("", tail))
        if len(digits) >= 6 and _HAS_LONG_ID.search(tail.lstrip(" :#-=is")):
            return "an account or ID number"
    if _CRIMINAL.search(text):
        return "criminal history"
    if _IMMIGRATION.search(text):
        return "immigration status"
    return None
