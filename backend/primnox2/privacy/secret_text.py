"""Passwords, keys and bank accounts, found by how they are written.

The model that finds names was the only thing looking for most of these, and it reads
prose. Of fourteen secrets as they stand in config and code (2026-12-23), an AWS secret
key, a Twilio token and the password in `sshpass -p` went to the provider whole, and
`DB_PASS=Tr0ub4dor&3` as "§USERNAME_1§0ub§BIC_1§". What gives a secret away is what is
written beside it, and a rule reads that better than a model.

`find` gives (start, end, label). Each pattern is bounded, so none is slow on a long run
of anything (tests/test_stuck_text.py).
"""
from __future__ import annotations

import re

# The beginnings that real keys carry. memory/never_save.py goes by the same list.
KEY_FORMAT = (
    r"\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"[rs]k_(?:live|test)_[A-Za-z0-9]{10,}|whsec_[A-Za-z0-9+/]{16,}|(?:hf|gsk|npm|rnd|r8)_[A-Za-z0-9]{20,}|glpat-[\w-]{16,}|"
    r"(?:xai|pplx|tvly)-[A-Za-z0-9-]{20,}|sbp_[0-9a-f]{30,}|sb_secret_[\w-]{16,}|shpat_[0-9a-f]{20,}|dop_v1_[0-9a-f]{30,}|"
    r"SG\.[\w-]{16,}\.[\w-]{16,}|ya29\.[\w-]{20,}|AGE-SECRET-KEY-1[0-9A-Z]{20,}|"
    r"xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|"
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})")
_KEY = re.compile(KEY_FORMAT)

_PASS = r"pass(?:word|wd|phrase|code)?|pwd"
_OTHER = (r"secret|token|api[_-]?key|access[_-]?key|private[_-]?key|auth[_-]?key|account[_-]?key|signing[_-]?key"
          r"|encryption[_-]?key|master[_-]?key|service[_-]?role[_-]?key|webhook[_-]?key|credential|jwt")
# `DB_PASS`, `"apiKey"`, `smtp-password`, `clientSecret`: the word ends the name, or only a
# number does. `PASSWORD_MIN_LENGTH`, `tokenUrl` and `max_tokens` are not the thing itself.
_NAMED = re.compile(
    r"(?<![A-Za-z0-9])(?P<name>[A-Za-z0-9_.-]{0,60}?(?:(?P<pass>" + _PASS + r")|(?:" + _OTHER + r"))(?:_?\d{1,2})?)"
    r"(?P<close>[\"']?\]?)[ \t]{0,8}(?P<sep>:=|=>|=|:)(?!=)[ \t]{0,8}"
    r"(?:(?P<quote>[\"'`])(?P<quoted>[^\"'`\r\n]{4,400})(?P=quote)|(?P<bare>[^\s\"'`][^\s]{3,400}))", re.IGNORECASE)

# Said of a password, or put where one goes.
_NO_SECRET = frozenset("""
    password passwd pass passphrase passcode pwd secret token key apikey api_key api-key username user root admin guest test
    demo example sample dummy changeme change-me change_me placeholder redacted hidden visible masked text string str bytes
    number int bool boolean object any null none undefined true false nil unknown empty required optional confirm
    new-password current-password one-time-code email bearer basic csrf postgres mysql default self this value input
""".split())
_STANDS_FOR_ONE = re.compile(
    r"(?i)^(?:your|my|the|some|insert|enter|replace)[-_ ]|xxx|\*\*\*|\.\.\.|…|§|\$\{|\$\(|\{\{|^[$<%{(@]|^%\w+%$|example\.|example$"
    r"|os\.environ|getenv|process\.env|import\.meta|secrets?\.|settings\.|config\.|^env[.\[(]|-here$|_here$|placeholder|changeme"
    r"|\.[a-z_]*(?:secret|token|key)[a-z_]*$|pass|contrase|kennwort|senha|wachtwoord")
_A_CALL = re.compile(r"^[A-Za-z_$][\w$.]*[\[(]")
_A_NAME = re.compile(r"[A-Za-z_$][A-Za-z_$]*(?:[.\-_/][A-Za-z_$]+)*|[A-Za-z][a-z]+(?:[A-Z][a-z]+)+\d{1,2}")   # colorBrand2


def _worth_hiding(value: str, password: bool, quoted: bool, env: bool) -> bool:
    low = value.lower()
    if low in _NO_SECRET or (_STANDS_FOR_ONE.search(value) and not (quoted and password and re.search(r"\d", value)
                                                                    and re.search(r"[^\w\s${}<>%.]", value))):
        return False
    if re.search(r"\s", value) or "://" in value[:12]:
        return False
    digit, letter = re.search(r"\d", value), re.search(r"[A-Za-z]", value)
    sign = re.search(r"[^\w.\-/\s]", value)
    if not quoted and not env and (_A_CALL.search(value) or value[-1] in "({["):
        return False                                    # getPassword(), z.string().min(8)
    if password:
        if digit or sign:
            return True
        # A word: in quotes or an .env file it can be the password, unless it is a name for
        # something ("forgot-password", "colorBrand") or a label on a screen ("Passwort").
        return (quoted or env) and value.isalpha() and value.islower() and len(value) >= 6
    if not (digit and letter) or len(value) < 8:
        return False                                    # a count, a colour's name, a path in the code
    return env or not _A_NAME.fullmatch(value)


def _named(text: str):
    for m in _NAMED.finditer(text):
        quoted, password = m.group("quoted") is not None, m.group("pass") is not None
        which = "quoted" if quoted else "bare"
        value, start = m.group(which), m.start(which)
        name = m.group("name")
        env = name.isupper() and m.group("sep") == "=" and text[m.end("name")] == "=" and start == m.end("sep") + quoted
        if not quoted:
            if not env:
                # The rest of the line is the value, or it is code: `password: string;`.
                value = value.rstrip(",;)}]")
                rest = text[start + len(value):start + len(value) + 80].split("\n", 1)[0].strip(" \t\r,;)}]")
                if rest and not rest.startswith(("#", "//")):
                    continue
            if value.isdigit() and not password:
                continue
        if len(value) >= 4 and _worth_hiding(value, password, quoted, env):
            yield start, start + len(value)


_SAID = re.compile(
    r"\b(?:password|passcode|passphrase|pwd)\b(?:\s{1,4}(?:for|to|of|on|at)\s{1,4}(?:the\s{1,4}|my\s{1,4}|our\s{1,4})?[\w.'-]{1,40})?"
    r"\s{0,4}(?:\bis\b|\bwas\b)\s{0,4}[\"'`]?([^\s\"'`]{4,200})", re.IGNORECASE)
# "wifi password chai2024": no "is", so the next word must have a digit in it, and not be a way
# of storing one ("password sha256"). "login rahul / Qwerty@123". "the passphrase is correct horse battery staple".
_NEXT = re.compile(r"(?i)\b(?:password|passcode|pwd|pass)[ \t]{1,3}[\"'`]?(?=[^\s\"'`]{0,60}\d)(?!(?:sha|md|base|utf|argon|pbkdf|bcrypt|aes|rsa|v)-?\d)"
                   r"(?=[^\s\"'`]{0,60}[A-Za-z@#!$&*])([^\s\"'`]{5,60})")
_SLASHED = re.compile(r"(?i)\b(?:log-?in|credentials?|creds)\b[ \t]{0,3}(?:is|are|:)?[ \t]{0,3}[^\s/]{2,60}[ \t]{1,3}/[ \t]{1,3}(?=[^\s]{0,60}[^\sA-Za-z])([^\s]{4,60})")
_WORDS = re.compile(r"(?i)\b(?:passphrase|(?:seed|recovery|backup|mnemonic|wallet|secret) phrase)[ \t]{0,3}(?:is|are|:|=)[ \t]{0,3}[\"'`]?"
                    r"((?:[a-z]{3,10}[ \-]){3,23}[a-z]{3,10})(?=[\"'`.!]?\s*(?:\n|$))")
_SENTENCE = frozenset("the and for that this with from your you are was not has have will shown after when where they must should can only too very".split())
_LOGIN_IN_URL = re.compile(r"\b[a-z][a-z0-9+.-]{1,20}://([^\s:/@'\"<>`]{0,64}:([^\s@/'\"<>`]{3,200}))@", re.IGNORECASE)
_HEADER = re.compile(r"\b(?:Bearer|Basic)\s{1,4}(?=[A-Za-z_\-.=+/]{0,200}\d)([A-Za-z0-9_\-.=+/]{12,4000})")
_FLAG = re.compile(
    r"\bsshpass\s{1,4}-p\s{0,4}(?P<q1>[\"']?)(?P<a>[^\s\"']{4,200})(?P=q1)"
    r"|(?<!\S)--(?:password|passwd|pass|token|api-key|secret|client-secret)(?:=|\s{1,4})(?P<q2>[\"']?)(?P<b>[^\s\"'-][^\s\"']{3,200})(?P=q2)"
    r"|(?<!\S)(?:-u|--user)\s{1,4}(?P<q3>[\"']?)(?P<c>[\w.@+-]{1,64}:(?=[^\s\"']{0,200}[^\s\"'\d])[^\s\"']{4,200})(?P=q3)")

# Each country's length: with its two check digits right as well, nothing else looks like one.
_IBAN_LONG = {k[:2]: int(k[2:]) for k in """
    AD24 AE23 AL28 AT20 AZ28 BA20 BE16 BG22 BH22 BR29 BY28 CH21 CR22 CY28 CZ24 DE22 DK18 DO28 EE20 EG29 ES24 FI18 FO18
    FR27 GB22 GE22 GI23 GL18 GR27 GT28 HR21 HU28 IE22 IL23 IQ23 IS26 IT27 JO30 KW30 KZ20 LB28 LC32 LI21 LT20 LU20 LV21
    LY25 MC27 MD24 ME22 MK19 MR27 MT31 MU30 NL18 NO15 PK24 PL28 PS29 PT25 QA29 RO24 RS22 SA24 SC31 SD18 SE24 SI19 SK24
    SM27 ST25 SV28 TL23 TN24 TR26 UA29 VA22 VG24 XK20""".split()}
_IBAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}")
_KEY_BEGINS, _KEY_ENDS = re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----"), re.compile(r"-----END [A-Z ]{0,30}PRIVATE KEY-----")


def _ibans(text: str):
    for m in _IBAN.finditer(text):
        size, end, seen = _IBAN_LONG.get(m.group(0)[:2]), m.start(), []
        for ch in m.group(0):
            if len(seen) == size:
                break
            end += 1
            if ch != " ":
                seen.append(ch)
        if size is None or len(seen) < size or (end < len(text) and text[end].isalnum()):
            continue
        turned = "".join(seen[4:] + seen[:4])
        if int("".join(str(int(ch, 36)) for ch in turned)) % 97 == 1:
            yield m.start(), end


def _private_keys(text: str):
    at = 0
    while m := _KEY_BEGINS.search(text, at):
        done = _KEY_ENDS.search(text, m.end())
        at = done.start() if done else len(text)        # cut off half way: the rest is still the key
        yield m.end(), at
        if not done:
            return


def find(text: str) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    if "PRIVATE KEY-----" in text:
        found += ((s, e, "SECRET") for s, e in _private_keys(text) if text[s:e].strip())
    found += ((m.start(), m.end(), "SECRET") for m in _KEY.finditer(text))
    found += ((s, e, "SECRET") for s, e in _named(text))
    for m in _SAID.finditer(text):
        value = m.group(1).rstrip(".,;:!?)*_")
        if len(value) >= 4 and re.search(r"[^A-Za-z'’\-]", value) and value.lower() not in _NO_SECRET and not _STANDS_FOR_ONE.search(value):
            found.append((m.start(1), m.start(1) + len(value), "SECRET"))
    for pattern in (_NEXT, _SLASHED):
        for m in pattern.finditer(text):
            value = m.group(1).rstrip(".,;:!?)*_")
            if len(value) >= 5 and not _STANDS_FOR_ONE.search(value) and "(" not in value and "=" not in value:
                found.append((m.start(1), m.start(1) + len(value), "SECRET"))
    found += ((m.start(1), m.end(1), "SECRET") for m in _WORDS.finditer(text)
              if not _SENTENCE & set(re.split(r"[ \-]", m.group(1).lower())))
    for m in _LOGIN_IN_URL.finditer(text):
        if m.group(2).lower() not in _NO_SECRET and not _STANDS_FOR_ONE.search(m.group(2)):
            found.append((m.start(1), m.end(1), "SECRET"))
    found += ((m.start(1), m.end(1), "SECRET") for m in _HEADER.finditer(text) if not _STANDS_FOR_ONE.search(m.group(1)))
    for m in _FLAG.finditer(text):
        which = m.lastgroup if m.lastgroup in "abc" else next(g for g in "abc" if m.group(g))
        value = m.group(which)
        if value.split(":")[-1].lower() not in _NO_SECRET and not _STANDS_FOR_ONE.search(value):
            found.append((m.start(which), m.end(which), "SECRET"))
    found += ((s, e, "IBAN") for s, e in _ibans(text))
    return found
