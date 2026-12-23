"""What the name-finding model takes for somebody's data in program code, and isn't.

Measured 2026-12-23 on 152 pieces of ordinary source (350,000 characters, nobody in
them): 931 finds, one every 376 characters. `str`, `null` and `None` were a GENDER,
`this` a USERNAME, the f of an f-string a PASSWORD, `cwd` a FIRSTNAME, `drop` a bank's
BIC. A model in the cloud was sent code full of holes, and mended the holes.

Every rule here judges what was found by what it is, never by how sure the model was,
and lets through only what could not be anybody's: a word of a programming language, a
"number plate" of one letter, this computer's own address. When in doubt it stays hidden.
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

# Not here, because people are called them: amber, beat, case, clay, dot, grant, head,
# mark, max, min, mo, park, ray, ruby, val, will. Nor jobs: manager, operator, composer.
_WORDS = frozenset("""
    as assert async await bool break bytes class continue def del dict elif else except
    false finally float for from global if import in int is isinstance lambda len list
    none nonlocal not or pass raise range return self str super true try tuple type while
    with yield args kwargs init
    array boolean catch const debugger default delete do el elem enum export extends
    function implements instanceof interface let new null number nullptr object param
    params private protected public readonly static string switch symbol this throw typeof
    undefined unknown var void document
    integer bigint varchar timestamptz timestamp uuid jsonb cascade primary foreign
    references insert select update where
    fn impl pub mut usize i32 i64 u8 u32 struct char double unsigned nil
    div span svg href src px rem ellipsis flex rgb rgba css html json yaml xml
    api cwd ctx cfg env err req res idx tmp lib libs util utils algo glyph opacity regex
    callback backend frontend middleware provider handler agent agents model data hash
    label local web service compaction npm vite katex chromium localhost
""".split())
# Written with a capital, only the ones that are a language's own.
_CAPITALS = frozenset("None True False Array Object String Number Boolean Promise Dict List Optional Response Settings".split())

# What the model calls a password, a VIN, a plate or a bank's code is any run of characters
# that looks made up, so these four hold real secrets of every other kind as well.
_ANY_SECRET = {"PASSWORD", "VEHICLEVIN", "VEHICLEVRM", "BIC"}
# Two of these and a space, and it is a piece of a program: an arrow, a comparison, a tag's
# end, a template's hole, a regular expression's class or group, a call. Without a space it
# takes three, and calls and brackets don't count: random passwords have those.
_PLAIN = r"=>|[=!]==?|&&|\|\||</|/>|\$\{|\?\.|\?\?|\\[bdswnrDSW]|\(\?[:!=<]|\[\^"
_PLAIN_SYNTAX = re.compile(_PLAIN)
_SYNTAX = re.compile(_PLAIN + r"|\w\(|\)\)|[)\]][.;,]")
_SECRET_NEAR = re.compile(
    r"(?i)pass|pwd|\bpw\b|secret|credential|token|log.?in\b|sign.?in\b|key|\bpin\b|contrase|kennwort|senha|clave|wachtwoord"
    r"|парол|पासवर्ड|密码|密碼|パスワード|비밀번호|كلمة")
_NEVER_IN_A_DATE = re.compile(r"[\[\]{}*&=|\"<>?;$_]")
_A_DATE = re.compile(r"\d{1,4}\s?[-/. ]\s?\d{1,2}\s?[-/. ]\s?\d{1,4}|\d{8}|[^\W\d_]{3,}")
_EDGES = " \t\r\n\"'`()[]{}<>,.;:=&|"


def _own_word(text: str, start: int, end: int) -> bool:
    return not (start and text[start - 1].isalnum()) and not (end < len(text) and text[end].isalnum())


def _this_computer(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        at = ipaddress.ip_address(host)
    except ValueError:
        return False
    return at.is_loopback or at.is_unspecified


def is_code(text: str, start: int, end: int, label: str, token: str, about_a_secret) -> bool:
    """Whether what stands at start:end is code and nobody's data. `token` is the whole
    identifier it is in; `about_a_secret` says whether a line speaks of a password, card or the like."""
    span = text[start:end].strip()
    core = span.strip(_EDGES)

    # A name begins with a capital: "Key" may be a person, "key" and "KEY" are not.
    if core.lower() in _WORDS and (core.islower() or core.isupper() or core in _CAPITALS) and _own_word(text, start, end):
        return True

    if label in _ANY_SECRET:
        # The line and the one before: "Password:" and then what it is, underneath.
        at = text.rfind("\n", 0, max(0, text.rfind("\n", 0, start)))
        till = text.find("\n", end)
        near = text[at + 1:till if till != -1 else len(text)][-2000:]
        if _SECRET_NEAR.search(near) or about_a_secret(near):
            return False
        if len(token) <= 2 and len(core) <= 2:
            return True                                 # the f of f"...", an svg's m or cy
        if label == "PASSWORD":
            return (len(_SYNTAX.findall(span)) >= 2 if re.search(r"\s", span)
                    else len(_PLAIN_SYNTAX.findall(span)) >= 3)
        # A word, and no more than a word. PAN numbers, IFSC codes and GitHub keys come as BIC,
        # and a digit in the word around it is what tells them from "drop" and "ripple".
        return bool(re.fullmatch(r"[a-z]{3,8}", core)) and core == token

    if label == "API_KEY":
        # process.env.SECRET, colorBrandBackground2
        return bool(re.fullmatch(r"[A-Za-z_$]+(?:\.[A-Za-z_$]+)+|[a-z]{2,}(?:[A-Z][a-z]{2,})+\d{0,2}", core))

    if label in ("DATE", "DOB"):
        return bool(_NEVER_IN_A_DATE.search(core)) and not _A_DATE.search(core)

    if label in ("IP", "IPV4", "IPV6"):
        return _this_computer(core)
    if label == "URL":
        try:
            url = urlsplit(span)
            return (_this_computer(url.hostname or "") and url.path in ("", "/")
                    and not url.query and not url.fragment and url.username is None)
        except ValueError:
            return False
    return False
