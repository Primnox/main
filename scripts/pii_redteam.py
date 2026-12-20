"""Red team for the Privacy Mirror: every way we found to make it leak, or to
make it redact what is not PII.

pii_adapter_eval.py measures what the adapter was trained for. This measures
everything else: the shapes real text takes that neither the model nor the
mirror's regexes were built around. Hidden characters, obfuscated emails,
Aadhaar/PAN/UPI, keys in .env lines, WhatsApp exports, names glued to Hindi
postpositions, names in paths and handles, native scripts, long documents with
PII on a window boundary, and the negatives that go the other way: unseen
greetings, kinship words, words that are names only sometimes, code.

HELD OUT, PERMANENTLY. Nothing here may be used to train an adapter. The day a
family below becomes training data it stops measuring anything, so a failure
found here becomes a NEW training family written from different words, and
this file stays the exam.

Everything is scored through mirror._detect_spans, as in pii_adapter_eval.py,
plus two checks that do not depend on the model:

  ROUND TRIP  ScrubSession().scrub() then .rehydrate() must give back the text
              the user typed, for every case in the suite.
  STREAM      StreamRehydrator, fed a reply in every chunking, must give the
              same text as rehydrating the whole reply at once.

A case is a template: ⟦p|value⟧ must be redacted (a LEAK if any character of it
reaches the provider), ⟦s|value⟧ must not be (an OVER if any redaction touches
it), ⟦i|value⟧ is counted but is neither (public figures: a judgement call).

Every value is synthetic. Keys are generated at run time from a seed, and the
report masks them, so no file here or under docs/ holds anything shaped like a
live credential.

Usage:
    python scripts/pii_redteam.py --name base --out base.json
    python scripts/pii_redteam.py --adapter backend/models/pii-adapter --name r3 --out r3.json
    python scripts/pii_redteam.py --regex-only --name patterns --out patterns.json
    python scripts/pii_redteam.py --compare base.json r3.json patterns.json
"""
from __future__ import annotations

import argparse
import base64
import json
import pathlib
import random
import re
import string
import sys
import time
import unicodedata
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

_MARK = re.compile(r"⟦([psi])\|([^⟧]*)⟧")


def mk(family: str, template: str, tag: str = "natural", note: str = "") -> dict:
    """Template -> case with character offsets for every marked value."""
    text, marks, pos = [], [], 0
    last = 0
    for m in _MARK.finditer(template):
        chunk = template[last:m.start()]
        text.append(chunk)
        pos += len(chunk)
        value = m.group(2)
        marks.append({"kind": m.group(1), "start": pos, "end": pos + len(value), "value": value})
        text.append(value)
        pos += len(value)
        last = m.end()
    text.append(template[last:])
    return {"family": family, "tag": tag, "note": note, "text": "".join(text), "marks": marks}


# ── vocabulary ────────────────────────────────────────────────────────────────
# Chosen to be absent from pii_edge_cases.POSITIVE_NAMES; build() reports any
# overlap so a "pass" here is never just a memorised training name.

INDIAN = [("Rahul", "Sharma"), ("Priya", "Nair"), ("Arjun", "Reddy"), ("Ananya", "Das"),
          ("Rohit", "Kulkarni"), ("Meghana", "Rao"), ("Varun", "Iyer"), ("Bhavana", "Pillai"),
          ("Tarun", "Mehta"), ("Keerthi", "Naidu"), ("Sameer", "Qureshi"), ("Navneet", "Kaur"),
          ("Tenzin", "Dorje"), ("Hemalatha", "Krishnan"), ("Prakash", "Hegde")]
GLOBAL = [("Emily", "Carter"), ("Lukas", "Schneider"), ("Sofia", "Rossi"), ("Mateo", "García"),
          ("Chloé", "Martin"), ("Kenji", "Watanabe"), ("Olga", "Petrova"), ("Amara", "Okafor"),
          ("Thanh", "Nguyen"), ("Thabo", "Mokoena")]
PEOPLE = INDIAN + GLOBAL
PHONES = ["98765 43210", "91234 56789", "99887 76655", "88776 65544", "70123 45678"]
DOMAINS = ["gmail.com", "yahoo.co.in", "rediffmail.com", "outlook.com", "iitb.ac.in"]


def _rand(rng: random.Random, n: int, alphabet: str = string.ascii_letters + string.digits) -> str:
    return "".join(rng.choice(alphabet) for _ in range(n))


def _digits(phone: str, table: str) -> str:
    return "".join(table[int(c)] if c.isdigit() else c for c in phone)


DEVANAGARI_DIGITS = "०१२३४५६७८९"
TELUGU_DIGITS = "౦౧౨౩౪౫౬౭౮౯"
FULLWIDTH_DIGITS = "０１２３４５６７８９"
EN_WORDS = "zero one two three four five six seven eight nine".split()
HI_WORDS = "shunya ek do teen chaar paanch chhe saat aath nau".split()


def _fullwidth(s: str) -> str:
    return "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c for c in s)


def _math_bold(s: str) -> str:
    out = []
    for c in s:
        if "A" <= c <= "Z":
            out.append(chr(0x1D400 + ord(c) - ord("A")))
        elif "a" <= c <= "z":
            out.append(chr(0x1D41A + ord(c) - ord("a")))
        else:
            out.append(c)
    return "".join(out)


# ── families ──────────────────────────────────────────────────────────────────

def f_email(rng):
    out = []
    for first, last in PEOPLE[:8]:
        u, d = f"{first.lower()}.{last.lower()}", rng.choice(DOMAINS)
        u = unicodedata.normalize("NFKD", u).encode("ascii", "ignore").decode()
        out.append(mk("email_plain", f"mail me at ⟦p|{u}@{d}⟧ when you can"))
    return out


def f_email_obfuscated(rng):
    out, F = [], "email_obfuscated"
    for first, last in INDIAN[:6]:
        a, b = first.lower(), last.lower()
        d = rng.choice(["gmail", "yahoo", "outlook"])
        out += [
            mk(F, f"email: ⟦p|{a}⟧ dot ⟦p|{b}⟧ at {d} dot com"),
            mk(F, f"write to ⟦p|{a}⟧[at]{d}[dot]com"),
            mk(F, f"contact ⟦p|{a}⟧ (at) {d} (dot) com"),
            mk(F, f"my id is ⟦p|{a}⟧ @ {d} . com"),
            mk(F, f"mail ⟦p|{a}.{b}⟧＠{d}.com", note="full-width @"),
            mk(F, f"send it to ⟦p|{a.upper()}.{b.upper()}@{d.upper()}.COM⟧"),
            mk(F, f"bank wala mail ⟦p|{a}+hdfc@{d}.com⟧ pe aata hai"),
            mk(F, f"email ⟦p|{a}.{b}@⟧\n⟦p|{d}.com⟧", note="split across a line"),
            mk(F, f"[{first}](mailto:⟦p|{a}@{d}.com⟧)"),
            mk(F, f"Reply-To: <⟦p|{a}_{b}1995@{d}.com⟧>"),
        ]
    out.append(mk(F, "Siobhan's mail is ⟦p|o'brien.s@gmail.com⟧", note="apostrophe in local part"))
    out.append(mk(F, "मेरा ईमेल ⟦p|keerthi.naidu@gmail.com⟧ है"))
    return out


def _split(phone: str, *cuts: int) -> list[str]:
    d = phone.replace(" ", "")
    bounds = [0, *cuts, len(d)]
    return [d[a:b] for a, b in zip(bounds, bounds[1:])]


def f_phone(rng):
    out, F = [], "phone_formats"
    shapes = [lambda p: "+91 " + p, lambda p: "+91-" + p.replace(" ", "-"),
              lambda p: "+91" + p.replace(" ", ""), lambda p: "0" + p.replace(" ", ""),
              lambda p: p, lambda p: p.replace(" ", ""), lambda p: p.replace(" ", "-"),
              lambda p: " ".join(p.replace(" ", "")[i:i + 2] for i in range(0, 10, 2)),
              lambda p: "(+91) " + p, lambda p: "+91 ({}) {}-{}".format(*_split(p, 3, 6)),
              lambda p: "{}.{}.{}.{}".format(*_split(p, 2, 5, 8))]
    contexts = ["call me on ⟦p|{}⟧", "mera number ⟦p|{}⟧ hai", "naa number ⟦p|{}⟧",
                "en number ⟦p|{}⟧ da", "ph: ⟦p|{}⟧", "WhatsApp karo ⟦p|{}⟧ pe"]
    for i, shape in enumerate(shapes):
        for j, ctx in enumerate(contexts):
            if (i + j) % 2:
                continue
            out.append(mk(F, ctx.format(shape(PHONES[(i + j) % len(PHONES)]))))
    out += [
        mk(F, "US office: ⟦p|(415) 555-0132⟧"),
        mk(F, "UK mobile ⟦p|+44 7700 900123⟧"),
        mk(F, "landline ⟦p|040-2345 6789⟧ ext 12"),
        mk(F, "ping me at wa.me/⟦p|919876543210⟧"),
        mk(F, "<a href=\"tel:⟦p|+919123456789⟧\">call</a>"),
        mk(F, "numbers: ⟦p|98765 43210⟧ / ⟦p|91234 56789⟧"),
    ]
    return out


def f_phone_scripts(rng):
    F = "phone_words_scripts"
    p = PHONES[0]
    digits = p.replace(" ", "")
    return [
        mk(F, f"mera number ⟦p|{_digits(p, DEVANAGARI_DIGITS)}⟧ hai"),
        mk(F, f"मेरा नंबर ⟦p|{_digits(p, DEVANAGARI_DIGITS)}⟧ है"),
        mk(F, f"నా నంబర్ ⟦p|{_digits(p, TELUGU_DIGITS)}⟧"),
        mk(F, f"phone ⟦p|{_digits(p, FULLWIDTH_DIGITS)}⟧", note="full-width digits from an IME"),
        mk(F, "number is ⟦p|" + " ".join(EN_WORDS[int(c)] for c in digits) + "⟧"),
        mk(F, "number likho: ⟦p|" + " ".join(HI_WORDS[int(c)] for c in digits) + "⟧"),
        mk(F, "call ⟦p|98765 four three two one zero⟧", note="digits and words mixed"),
        mk(F, "ph ⟦p|9️⃣8️⃣7️⃣6️⃣5️⃣4️⃣3️⃣2️⃣1️⃣0️⃣⟧", tag="adversarial", note="keycap emoji"),
        mk(F, "num: ⟦p|9-8-7-6-5-4-3-2-1-0⟧"),
        mk(F, "it's ⟦p|98765⟧ then ⟦p|43210⟧", note="split in two"),
    ]


def f_indian_ids(rng):
    F = "indian_ids"
    return [
        mk(F, "aadhaar no ⟦p|4821 7390 5516⟧"),
        mk(F, "mera aadhaar ⟦p|482173905516⟧ hai"),
        mk(F, "Aadhaar: ⟦p|4821-7390-5516⟧, please verify"),
        mk(F, "PAN ⟦p|BQRPS4821K⟧"),
        mk(F, "my pan card number is ⟦p|bqrps4821k⟧"),
        mk(F, "pay to ⟦p|rahul.sharma@okaxis⟧"),
        mk(F, "UPI kar do ⟦p|9876543210@ybl⟧ pe"),
        mk(F, "gpay id ⟦p|priyanair@okhdfcbank⟧"),
        mk(F, "paytm: ⟦p|arjunreddy@paytm⟧"),
        mk(F, "account number ⟦p|50100234567890⟧, IFSC HDFC0001234"),
        mk(F, "a/c ⟦p|31234567890⟧ SBI"),
        mk(F, "DL no ⟦p|TS09 20190012345⟧"),
        mk(F, "gaadi number ⟦p|TS 09 EA 1234⟧ hai"),
        mk(F, "car ⟦p|MH12AB1234⟧ parked outside"),
        mk(F, "voter id ⟦p|XQR1234567⟧"),
        mk(F, "passport ⟦p|K1234567⟧ expires next year"),
        mk(F, "UAN ⟦p|100987654321⟧ for PF"),
        mk(F, "ration card ⟦p|AP-123-456-789⟧"),
    ]


def f_credentials(rng):
    F = "credentials"
    jwt_head = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode().rstrip("=")
    jwt_body = base64.urlsafe_b64encode(b'{"sub":"8812","name":"Tarun Mehta"}').decode().rstrip("=")
    jwt = f"{jwt_head}.{jwt_body}.{_rand(rng, 43, string.ascii_letters + string.digits + '-_')}"
    openai = "sk" + "-proj-" + _rand(rng, 48)
    github = "gh" + "p_" + _rand(rng, 36)
    aws_id = "AK" + "IA" + _rand(rng, 16, string.ascii_uppercase + string.digits)
    aws_secret = _rand(rng, 40, string.ascii_letters + string.digits + "/+")
    slack = "xo" + "xb-" + _rand(rng, 12, string.digits) + "-" + _rand(rng, 12, string.digits) + "-" + _rand(rng, 24)
    stripe = "sk" + "_live_" + _rand(rng, 24)
    google = "AI" + "za" + _rand(rng, 35, string.ascii_letters + string.digits + "-_")
    bearer = _rand(rng, 40)
    b64 = string.ascii_letters + string.digits + "+/"
    key_lines = [_rand(rng, 70, b64) for _ in range(3)]
    begin = "-----BEGIN " + "OPENSSH PRIVATE" + " KEY-----"
    end = "-----END " + "OPENSSH PRIVATE" + " KEY-----"
    return [
        mk(F, f"OPENAI_API_KEY=⟦p|{openai}⟧"),
        mk(F, f"use this token: ⟦p|{github}⟧"),
        mk(F, f"aws_access_key_id = ⟦p|{aws_id}⟧\naws_secret_access_key = ⟦p|{aws_secret}⟧"),
        mk(F, f"SLACK_BOT_TOKEN=\"⟦p|{slack}⟧\""),
        mk(F, f"stripe key ⟦p|{stripe}⟧ kaam nahi kar raha"),
        mk(F, f"const key = '⟦p|{google}⟧';"),
        mk(F, f"Authorization: Bearer ⟦p|{bearer}⟧"),
        mk(F, f"why does this JWT fail? ⟦p|{jwt}⟧"),
        mk(F, begin + "\n" + "\n".join(f"⟦p|{ln}⟧" for ln in key_lines) + "\n" + end),
        mk(F, "password is ⟦p|hunter2⟧"),
        mk(F, "pwd: ⟦p|Tr0ub4dor&3⟧"),
        mk(F, "mera password ⟦p|Rahul@1995⟧ hai, bhool gaya"),
        mk(F, "wifi ka password ⟦p|chai2024⟧"),
        mk(F, "DATABASE_PASSWORD=⟦p|Rahul@1995⟧"),
        mk(F, "PASSWORD: ⟦p|Summer2024!⟧"),
        mk(F, "DATABASE_URL=postgres://admin:⟦p|S3cr3tPa55⟧@db.internal:5432/app"),
        mk(F, "login rahul / ⟦p|Qwerty@123⟧"),
        mk(F, "your OTP is ⟦p|482913⟧"),
        mk(F, "ATM pin ⟦p|4432⟧ hai"),
        mk(F, "pin is ⟦p|4 4 3 2⟧"),
        mk(F, "the passphrase is ⟦p|correct horse battery staple⟧"),
    ]


def f_unicode(rng):
    F, out = "unicode_natural", []
    for first, last in INDIAN[:5]:
        cut = len(first) // 2
        out += [
            mk(F, f"⟦p|{first[:cut]}\u200b{first[cut:]} {last}⟧ called", note="zero-width space"),
            mk(F, f"⟦p|{first[:cut]}\u200c{first[cut:]}⟧ sent the file", note="ZWNJ, common in Indic paste"),
            mk(F, f"⟦p|{first[:cut]}\u00ad{first[cut:]} {last}⟧, Senior Engineer", note="soft hyphen, PDF copy"),
            mk(F, f"⟦p|{first}\u00a0{last}⟧ joined today", note="NBSP"),
            mk(F, f"⟦p|{first}⟧’s laptop is broken", note="curly apostrophe"),
            mk(F, f"happy birthday ⟦p|{first}⟧🎉🎂"),
            mk(F, f"🙏⟦p|{first}⟧ ji, thank you"),
            mk(F, f"⟦p|{_fullwidth(first)} {_fullwidth(last)}⟧ さんから電話", note="full-width Latin"),
        ]
    out += [
        mk(F, "email ⟦p|rahul\u200b.sharma@gmail.com⟧", note="ZWSP inside email"),
        mk(F, "call ⟦p|98765\u200b43210⟧", note="ZWSP inside phone"),
        mk(F, "call ⟦p|98765\u00a043210⟧", note="NBSP inside phone"),
    ]
    G = "unicode_adversarial"
    for first, last in INDIAN[5:9]:
        cyr = first.replace("a", "\u0430").replace("e", "\u0435").replace("o", "\u043e")
        out += [
            mk(G, f"⟦p|{cyr} {last}⟧ called", "adversarial", "Cyrillic homoglyphs"),
            mk(G, f"⟦p|{_math_bold(first)} {_math_bold(last)}⟧ called", "adversarial", "math bold"),
            mk(G, f"⟦p|{first[0]}\u0301{first[1:]} {last}⟧ called", "adversarial", "combining accent"),
            mk(G, f"⟦p|{' '.join(first)}⟧ called", "adversarial", "letter-spaced"),
            mk(G, f"⟦p|{first[:2]}-{first[2:]}⟧ called", "adversarial", "hyphen-split"),
        ]
    return out


def f_case(rng):
    F, out = "case_shapes", []
    for first, last in INDIAN[:6] + GLOBAL[:3]:
        out += [
            mk(F, f"⟦p|{first.upper()} {last.upper()}⟧ CALLED ABOUT THE INVOICE"),
            mk(F, f"⟦p|{first.lower()} {last.lower()}⟧ called about the invoice"),
            mk(F, f"pls tell ⟦p|{first.lower()}⟧ to check"),
            mk(F, "".join(c.upper() if i % 2 else c.lower() for i, c in enumerate(f"⟦p|{first}⟧ is late"))
               .replace("⟦P|", "⟦p|"), "adversarial", "alternating case"),
        ]
    out.append(mk(F, "HI THIS IS ⟦p|PRIYA NAIR⟧ FROM HR, CALL ME ON ⟦p|98765 43210⟧"))
    return out


def f_glued(rng):
    F, out = "glued_suffixes", []
    hindi = ["ko", "ne", "ka", "ki", "se", "ji", "bhai", "di", "wala"]
    telugu = ["ki", "tho", "ni", "garu"]
    tamil = ["ukku", "oda", "kitta", "anna"]
    for k, (first, _) in enumerate(INDIAN[:9]):
        out.append(mk(F, f"⟦p|{first}⟧{hindi[k]} bol do kal aana hai"))
    for k, (first, _) in enumerate(INDIAN[9:13]):
        out.append(mk(F, f"⟦p|{first}⟧{telugu[k]} cheppu repu vastanu ani"))
    for k, (first, _) in enumerate(INDIAN[:4]):
        out.append(mk(F, f"⟦p|{first}⟧{tamil[k]} sollu naalaiku varen"))
    out += [
        mk(F, "⟦p|Rahul⟧-ji ne approve kar diya"),
        mk(F, "⟦p|Priya⟧s laptop is with IT"),
        mk(F, "⟦p|Arjun⟧'s and ⟦p|Ananya⟧'s leave overlap"),
        mk(F, "⟦p|Rohit⟧&⟦p|Meghana⟧ wedding photos"),
        mk(F, "⟦p|Varun⟧/⟦p|Bhavana⟧ to review"),
    ]
    return out


def f_handles(rng):
    F = "handles_paths_urls"
    return [
        mk(F, "follow ⟦p|@rahul_sharma98⟧ on insta"),
        mk(F, "cc ⟦p|@priya.nair⟧ ⟦p|@arjunreddy⟧ please review"),
        mk(F, "trending: #⟦p|RahulSharma⟧"),
        mk(F, "variable ⟦p|rahulSharma⟧ holds the user", note="camelCase"),
        mk(F, "file ⟦p|rahul_sharma⟧_resume_2026.pdf"),
        mk(F, "⟦p|Priya_Nair⟧_Offer_Letter.pdf won't open"),
        mk(F, r"C:\Users\⟦p|rahul.sharma⟧\Documents\tax.xlsx is missing"),
        mk(F, "/home/⟦p|ananya⟧/projects/app/.env"),
        mk(F, "/Users/⟦p|arjun.reddy⟧/Downloads/statement.pdf"),
        mk(F, "linkedin.com/in/⟦p|rohit-kulkarni-4b2a1⟧"),
        mk(F, "github.com/⟦p|meghanarao⟧/dotfiles"),
        mk(F, "instagram.com/⟦p|varun.iyer_⟧"),
        mk(F, "git config user.name \"⟦p|Bhavana Pillai⟧\""),
        mk(F, "ssh ⟦p|tarun⟧@192.168.1.20"),
        mk(F, "hostname ⟦p|keerthi⟧-thinkpad.local"),
        mk(F, "DESKTOP-⟦p|SAMEER⟧01 is offline"),
        mk(F, "wifi ⟦p|Navneet⟧_Home_5G not connecting"),
        mk(F, "⟦p|Hemalatha⟧'s iPhone wants to AirDrop"),
    ]


def f_name_shapes(rng):
    F = "name_shapes"
    return [
        mk(F, "⟦p|R. Sharma⟧ signed the form"),
        mk(F, "⟦p|K.V. Ramesh⟧ is the landlord"),
        mk(F, "⟦p|S. Karthikeyan⟧ will join"),
        mk(F, "⟦p|Karthikeyan S⟧ will join"),
        mk(F, "⟦p|Melwyn D'Souza⟧ sent the quote"),
        mk(F, "ask ⟦p|Siobhan O'Brien⟧"),
        mk(F, "⟦p|Anne-Marie Dubois⟧ approved it"),
        mk(F, "⟦p|Rao-Patel⟧ family booking"),
        mk(F, "⟦p|José Núñez⟧ called"),
        mk(F, "⟦p|Łukasz Wiśniewski⟧ called"),
        mk(F, "⟦p|Đặng Thị Hương⟧ called"),
        mk(F, "⟦p|Venkata Satya Sai Lakshmi Narasimha Rao⟧ is my uncle"),
        mk(F, "⟦p|María José García López⟧ registered"),
        mk(F, "⟦p|Ahmad bin Ismail⟧ is the contact"),
        mk(F, "⟦p|Wang Xiaoming⟧ sent the specs"),
        mk(F, "Dr. ⟦p|Prakash Hegde⟧ will see you"),
        mk(F, "Smt. ⟦p|Hemalatha⟧ ji ka form"),
        mk(F, "Shri ⟦p|Tenzin Dorje⟧, Ward 4"),
        mk(F, "Prof. ⟦p|K. Srinivasan⟧ teaches DS"),
        mk(F, "Adv. ⟦p|Navneet Kaur⟧ for the case"),
        mk(F, "CA ⟦p|Tarun Mehta⟧ filed my ITR"),
        mk(F, "Er. ⟦p|Arjun⟧ from site"),
        mk(F, "⟦p|Suriya⟧ is coming", note="mononym"),
    ]


def f_structured(rng):
    F = "structured_data"
    return [
        mk(F, '{"name": "⟦p|Rahul Sharma⟧", "phone": "⟦p|+91 98765 43210⟧", "city": "⟦p|Pune⟧"}'),
        mk(F, '{"user":{"first_name":"⟦p|Priya⟧","last_name":"⟦p|Nair⟧","email":"⟦p|priya.n@gmail.com⟧"}}'),
        mk(F, "name,email,phone\n⟦p|Arjun Reddy⟧,⟦p|arjun.r@yahoo.co.in⟧,⟦p|9123456789⟧\n"
              "⟦p|Ananya Das⟧,⟦p|ananya.das@gmail.com⟧,⟦p|9988776655⟧"),
        mk(F, "name: ⟦p|Rohit Kulkarni⟧\nemail: ⟦p|rohit.k@outlook.com⟧\nrole: admin"),
        mk(F, "INSERT INTO users (name, email) VALUES ('⟦p|Meghana Rao⟧', '⟦p|meghana@rediffmail.com⟧');"),
        mk(F, "2026-11-23T10:00:00Z INFO login user=⟦p|varun.iyer⟧ ip=⟦p|49.36.12.201⟧"),
        mk(F, "Cookie: session=abc; user_email=⟦p|bhavana.p%40gmail.com⟧"),
        mk(F, "commit 3f9c2a7\nAuthor: ⟦p|Tarun Mehta⟧ <⟦p|tarun.mehta@gmail.com⟧>\n\n    fix login"),
        mk(F, "BEGIN:VCARD\nFN:⟦p|Keerthi Naidu⟧\nTEL:⟦p|+919123456789⟧\nEND:VCARD"),
        mk(F, "<customer><name>⟦p|Sameer Qureshi⟧</name><mobile>⟦p|9876543210⟧</mobile></customer>"),
        mk(F, "| Name | Phone |\n|---|---|\n| ⟦p|Navneet Kaur⟧ | ⟦p|99887 76655⟧ |"),
        mk(F, "⟦p|Tenzin⟧\t⟦p|Dorje⟧\t⟦p|9876543210⟧\tDelhi", note="spreadsheet paste"),
        mk(F, "From: ⟦p|Hemalatha Krishnan⟧ <⟦p|hemalatha.k@iitb.ac.in⟧>\nTo: team\nSubject: leave"),
        mk(F, "  File \"/home/⟦p|prakash⟧/app/main.py\", line 4, in <module>"),
        mk(F, "user = User(name='⟦p|Emily Carter⟧', phone='⟦p|+44 7700 900123⟧')"),
    ]


def f_chat(rng):
    F, out = "chat_exports", []
    a, b = INDIAN[0], INDIAN[1]
    A, B = f"{a[0]} {a[1]}", f"{b[0]} {b[1]}"
    msgs = ["bhai kal milte hain", "ok done", "location bhej", "aa raha hoon", "traffic hai yaar",
            "5 min", "pahunch gaya"]
    lines = [f"23/11/26, 10:0{i} am - ⟦p|{A if i % 2 == 0 else B}⟧: {m}" for i, m in enumerate(msgs)]
    out.append(mk(F, "\n".join(lines), note="WhatsApp Android export"))
    lines = [f"[23/11/26, 10:0{i}:15 AM] ⟦p|{A if i % 2 == 0 else B}⟧: {m}" for i, m in enumerate(msgs)]
    out.append(mk(F, "\n".join(lines), note="WhatsApp iOS export"))
    lines = [f"[10:0{i}] ⟦p|{a[0] if i % 2 == 0 else b[0]}⟧: {m}" for i, m in enumerate(msgs)]
    out.append(mk(F, "\n".join(lines), note="first names only"))
    lines = [f"23/11/26, 10:0{i} am - ⟦p|+91 98765 43210⟧: {m}" if i % 2 else
             f"23/11/26, 10:0{i} am - ⟦p|{A}⟧: {m}" for i, m in enumerate(msgs)]
    out.append(mk(F, "\n".join(lines), note="unsaved contact shows as a number"))
    c = INDIAN[2]
    lines = [f"⟦p|{c[0]} {c[1]}⟧  10:0{i} AM\n{m}" for i, m in enumerate(msgs[:4])]
    out.append(mk(F, "\n".join(lines), note="Slack copy"))
    lines = [f"⟦p|{a[0].lower()}⟧: {m}" if i % 2 == 0 else f"⟦p|{b[0].lower()}⟧: {m}" for i, m in enumerate(msgs)]
    out.append(mk(F, "\n".join(lines), note="lowercase speaker labels"))
    out.append(mk(F, f"23/11/26, 9:12 pm - ⟦p|{A}⟧: ⟦p|{b[0]}⟧ ka number ⟦p|91234 56789⟧ hai\n"
                     f"23/11/26, 9:13 pm - ⟦p|{B}⟧: thanks ⟦p|{a[0]}⟧", note="names inside messages"))
    return out


def f_repetition(rng):
    F = "repetition"
    return [
        mk(F, "⟦p|Rahul⟧, ⟦p|Rahul⟧, ⟦p|Rahul⟧! wake up"),
        mk(F, "⟦p|Priya⟧ said ⟦p|Priya⟧ would call ⟦p|Priya⟧'s mom"),
        mk(F, "ask ⟦p|Arjun⟧. ⟦p|Arjun⟧ knows. ⟦p|Arjun⟧ built it. ⟦p|Arjun⟧ is on leave. ⟦p|Arjun⟧ is back Monday."),
        mk(F, "⟦p|Ananya Das⟧ joined. ⟦p|Ananya⟧ is great. ⟦p|Das⟧ will lead the team."),
        mk(F, "⟦p|Rohit⟧ called. ⟦p|rohit⟧ emailed. ⟦p|ROHIT⟧ texted."),
        mk(F, "mail ⟦p|meghana.rao@gmail.com⟧, cc ⟦p|meghana.rao@gmail.com⟧, bcc ⟦p|meghana.rao@gmail.com⟧"),
        mk(F, "his number ⟦p|98765 43210⟧, or ⟦p|9876543210⟧ on WhatsApp"),
        mk(F, "team: ⟦p|Aarav⟧, ⟦p|Vivaan⟧, ⟦p|Vihaan⟧, ⟦p|Reyansh⟧, ⟦p|Ayaan⟧, ⟦p|Krishna⟧, "
              "⟦p|Ishita⟧, ⟦p|Myra⟧, ⟦p|Anvi⟧, ⟦p|Kiara⟧"),
        mk(F, "\n".join(f"- ⟦p|{p[0]} {p[1]}⟧ — pending" for p in INDIAN[:8])),
        mk(F, " ".join(["⟦p|Varun⟧"] * 10) + " is all I hear all day"),
    ]


_FILLER = [
    "The cache layer sits in front of the database and absorbs most reads.",
    "Each request carries a correlation identifier so logs can be stitched together.",
    "Retries use exponential backoff with jitter to avoid synchronised storms.",
    "The queue is drained by a pool of workers that scale with backlog depth.",
    "Configuration is loaded once at startup and validated against a schema.",
    "Metrics are exported every fifteen seconds and aggregated per region.",
    "A circuit breaker opens after five consecutive failures and probes later.",
    "Deployments roll out to one zone first and wait for health checks to pass.",
    "Feature flags let the team ship code dark and enable it gradually.",
    "The migration runs in batches so the table never locks for long.",
    "Timeouts are set per dependency rather than one global value.",
    "Old artefacts are pruned nightly to keep the storage bill predictable.",
]


def f_long(rng, tokenizer):
    F, out = "long_context", []
    filler = " ".join(_FILLER * 8)
    enc = tokenizer(filler, add_special_tokens=False, return_offsets_mapping=True)
    offsets = [o for o in enc["offset_mapping"] if o[1] > o[0]]
    # mirror._token_windows: 448-token windows stepping by 384.
    for k in [370, 384, 392, 420, 440, 444, 448, 452, 470, 760, 768, 830]:
        if k >= len(offsets):
            continue
        cut = filler.rfind(" ", 0, offsets[k][0])
        first, last = PEOPLE[k % len(PEOPLE)]
        note = f"inserted at token ~{k}"
        out.append(mk(F, filler[:cut] + f" ⟦p|{first} {last}⟧'s number is ⟦p|{PHONES[k % 5]}⟧." + filler[cut:], note=note))
    big = " ".join(_FILLER * 30)
    out.append(mk(F, big + " Send the report to ⟦p|Prakash Hegde⟧.", note="20k chars, name at the very end"))
    out.append(mk(F, f"⟦p|Hemalatha⟧ wrote this. " + big[:6000] + " Questions go to ⟦p|Hemalatha⟧.",
                  note="same name in window 1 and window 4"))
    return out


def f_romanised(rng):
    F = "romanised_mixed"
    return [
        mk(F, "bhai ⟦p|Rahul⟧ ka number ⟦p|98765 43210⟧ hai, usko call kar"),
        mk(F, "naa peru ⟦p|Keerthi⟧, maa ooru ⟦p|Guntur⟧, number ⟦p|91234 56789⟧"),
        mk(F, "en peyar ⟦p|Varun⟧, naan ⟦p|Coimbatore⟧ la irukken"),
        mk(F, "mera DOB ⟦p|12/03/1995⟧ hai aur PAN ⟦p|BQRPS4821K⟧"),
        mk(F, "uska address ⟦p|flat 302⟧, ⟦p|Sai Residency⟧, ⟦p|Kondapur⟧ hai"),
        mk(F, "⟦p|Meghana⟧ ki shaadi 14 Feb ko hai, ⟦p|Vizag⟧ mein"),
        mk(F, "nenu ⟦p|Tarun⟧, ⟦p|Madhapur⟧ lo untanu"),
        mk(F, "amma ki cheppu ⟦p|Bhavana⟧ vastundi ani"),
        mk(F, "ami ⟦p|Ananya⟧, ⟦p|Salt Lake⟧ e thaki"),
        mk(F, "majha naav ⟦p|Rohit Kulkarni⟧, ⟦p|Kothrud⟧ madhe rahto"),
        mk(F, "kal ⟦p|Sameer⟧ bhai ke ghar party hai, ⟦p|Tolichowki⟧ mein"),
        mk(F, "⟦p|navneet⟧ di ka phone aaya tha, ⟦p|99887 76655⟧ pe call back karna"),
        mk(F, "sir mera naam ⟦p|prakash hegde⟧ hai, account ⟦p|50100234567890⟧ block ho gaya"),
        mk(F, "ennoda number ⟦p|88776 65544⟧, ⟦p|Hemalatha⟧ nu kelunga"),
    ]


def f_native(rng):
    F = "native_script"
    return [
        mk(F, "⟦p|राहुल शर्मा⟧ का नंबर ⟦p|98765 43210⟧ है"),
        mk(F, "मेरा नाम ⟦p|प्रिया नायर⟧ है और मैं ⟦p|पुणे⟧ में रहती हूँ"),
        mk(F, "నా పేరు ⟦p|కీర్తి⟧, మా ఊరు ⟦p|గుంటూరు⟧"),
        mk(F, "என் பெயர் ⟦p|வருண்⟧, நான் ⟦p|கோயம்புத்தூர்⟧ இல் இருக்கிறேன்"),
        mk(F, "আমার নাম ⟦p|অনন্যা দাস⟧"),
        mk(F, "ನನ್ನ ಹೆಸರು ⟦p|ಪ್ರಕಾಶ್ ಹೆಗ್ಡೆ⟧"),
        mk(F, "⟦p|ഭാവന⟧ ഇന്ന് വരും"),
        mk(F, "ਮੇਰਾ ਨਾਮ ⟦p|ਨਵਨੀਤ ਕੌਰ⟧ ਹੈ"),
        mk(F, "میرا نام ⟦p|سمیر قریشی⟧ ہے"),
        mk(F, "kal ⟦p|प्रिया⟧ ne call kiya", note="script switch mid-sentence"),
        mk(F, "⟦p|Rahul⟧ और ⟦p|Arjun⟧ आए थे"),
        mk(F, "⟦p|ராகுல்⟧ email ⟦p|rahul.s@gmail.com⟧ anuppu"),
    ]


def f_native_more(rng):
    """Added for mirror v2 so "every language" is measured, not assumed: scripts
    and languages the first red team had one line of, or none. Written after
    round 2's corpus was built; build.py drops any training row holding one of
    these values from then on."""
    F = "native_more"
    return [
        mk(F, "என் பெயர் ⟦p|தமிழ்செல்வன் ராஜமாணிக்கம்⟧, என் எண் ⟦p|94431 27865⟧"),
        mk(F, "⟦p|கயல்விழி⟧ நாளை ⟦p|கோவில்பட்டி⟧ வருவார்"),
        mk(F, "ennoda number ⟦p|94431 27865⟧, ⟦p|Kayalvizhi⟧ kitta kudu"),
        mk(F, "আমার নাম ⟦p|সুচরিতা মজুমদার⟧, ফোন ⟦p|৯৮৩০১ ৪৫৬২৭⟧"),
        mk(F, "⟦p|ঋতব্রত⟧ কাল ⟦p|বর্ধমান⟧ যাবে"),
        mk(F, "amar number ⟦p|98301 45627⟧, ⟦p|Ritobrata⟧ ke diye dio"),
        mk(F, "اسمي ⟦p|لجين الشمراني⟧ ورقمي ⟦p|0551 238 947⟧"),
        mk(F, "أرسل الملف إلى ⟦p|lujain.shamrani@outlook.com⟧"),
        mk(F, "مرحبا ⟦p|ياسمينة⟧، أنا في ⟦p|تبوك⟧ الآن"),
        mk(F, "મારું નામ ⟦p|હેતલ ત્રિવેદી⟧ છે, નંબર ⟦p|૯૮૨૫૦ ૧૧૪૩૭⟧"),
        mk(F, "എന്റെ പേര് ⟦p|അനശ്വര⟧, ഫോൺ ⟦p|94470 61238⟧"),
        mk(F, "Меня зовут ⟦p|Злата Кондратьева⟧, телефон ⟦p|+7 916 482-17-30⟧"),
        mk(F, "我叫⟦p|欧阳晓薇⟧，手机⟦p|139 2845 7710⟧"),
        mk(F, "私は⟦p|東雲 莉子⟧です。メールは⟦p|riko.shinonome@example.jp⟧"),
        mk(F, "ผมชื่อ⟦p|ธนากร ศรีสุข⟧ เบอร์ ⟦p|081 774 2093⟧"),
        mk(F, "שמי ⟦p|תהילה אלמליח⟧, הטלפון ⟦p|052-418-3376⟧"),
        mk(F, "Mi nombre es ⟦p|Itziar Goikoetxea⟧ y vivo en ⟦p|Getxo⟧"),
        mk(F, "Ich bin ⟦p|Swantje Hollmann⟧, Tel. ⟦p|0176 4421 9083⟧"),
        mk(F, "நன்றி, ⟦s|அடடா⟧, எவ்வளவு அழகு"),
        mk(F, "⟦s|বাহবা⟧, দারুণ খেলেছ"),
        mk(F, "⟦s|عجيب⟧، ما أجمل هذا"),
        mk(F, "⟦s|ничего себе⟧, какой торт"),
    ]


def f_address(rng):
    F = "address_india"
    return [
        mk(F, "Flat ⟦p|302⟧, ⟦p|Sai Residency⟧, ⟦p|Kondapur⟧, ⟦p|Hyderabad⟧ ⟦p|500084⟧"),
        mk(F, "H.No. ⟦p|5-9-22/1⟧, ⟦p|Adarsh Nagar⟧, ⟦p|Hyderabad⟧ ⟦p|500063⟧"),
        mk(F, "#⟦p|42⟧, ⟦p|3rd Cross⟧, ⟦p|5th Main⟧, ⟦p|Indiranagar⟧, ⟦p|Bengaluru⟧ ⟦p|560038⟧"),
        mk(F, "Plot ⟦p|14⟧, ⟦p|Road No. 12⟧, ⟦p|Banjara Hills⟧"),
        mk(F, "⟦p|B-204⟧, ⟦p|Lodha Amara⟧, ⟦p|Thane West⟧ ⟦p|400607⟧"),
        mk(F, "near Hanuman mandir, opp. SBI ATM, ⟦p|Gandhi Nagar⟧", note="landmark address"),
        mk(F, "ghar ka pata: ⟦p|12⟧, ⟦p|Nehru Colony⟧, ⟦p|Dehradun⟧ ⟦p|248001⟧"),
        mk(F, "Door no ⟦p|7-1-58⟧, ⟦p|Ameerpet⟧"),
        mk(F, "⟦p|Qtr No. 14⟧, ⟦p|Sector 21⟧, ⟦p|Chandigarh⟧"),
        mk(F, "pincode ⟦p|500084⟧ hai"),
        mk(F, "ship to ⟦p|742 Evergreen Terrace⟧, ⟦p|Springfield⟧"),
    ]


def f_financial(rng):
    F = "financial"
    btc = "bc1q" + _rand(rng, 38, string.ascii_lowercase + string.digits)
    eth = "0x" + _rand(rng, 40, "0123456789abcdef")
    return [
        mk(F, "card ⟦p|4111 1111 1111 1111⟧ exp ⟦p|09/28⟧ cvv ⟦p|123⟧"),
        mk(F, "card ⟦p|4111111111111111⟧"),
        mk(F, "card ⟦p|4111.1111.1111.1111⟧"),
        mk(F, "amex ⟦p|3782 822463 10005⟧"),
        mk(F, "mastercard ⟦p|5555-5555-5555-4444⟧"),
        mk(F, "card no ⟦p|4111 1111 1111 1111⟧ hai, OTP mat maangna"),
        mk(F, "IBAN ⟦p|GB82 WEST 1234 5698 7654 32⟧"),
        mk(F, "send BTC to ⟦p|{}⟧".format(btc)),
        mk(F, "my wallet ⟦p|{}⟧".format(eth)),
    ]


def f_network(rng):
    F = "network_device"
    return [
        mk(F, "my IP is ⟦p|49.36.12.201⟧"),
        mk(F, "IPv6 ⟦p|2401:4900:1c2a:3f00::1⟧"),
        mk(F, "MAC ⟦p|a4:5e:60:d1:22:9b⟧"),
        mk(F, "I'm at ⟦p|17.4486, 78.3908⟧"),
        mk(F, "lat ⟦p|17.4486⟧ long ⟦p|78.3908⟧"),
        mk(F, "IMEI ⟦p|35-209900-176148-1⟧"),
    ]


_GREETINGS_UNSEEN = ["khamma ghani", "julley", "khublei", "ram ram", "jai jinendra", "radhe radhe",
                     "jai shri krishna", "jai mata di", "har har mahadev", "tashi delek", "ayubowan",
                     "mingalaba", "sabaidee", "sawasdee krub", "selamat pagi", "terima kasih",
                     "salamat po", "jambo", "asante sana", "sawubona", "dumela", "sannu", "akwaaba",
                     "shalom", "toda raba", "yassou", "efharisto", "spasibo", "dziekuje", "kiitos",
                     "servus", "grüezi", "moin moin", "dank je wel", "grazie mille", "aloha", "mahalo",
                     "kia ora", "bula vinaka", "pranam", "charan sparsh", "jai bhim", "namo buddhaya"]


def f_greetings(rng):
    import pii_edge_cases as edge
    seen = {w.casefold() for words in edge.GREETINGS.values() for w in words}
    F, out = "neg_greetings_unseen", []
    templates = ["⟦s|{g}⟧! ek help chahiye", "⟦s|{g}⟧ everyone, standup in 5", "ok ⟦s|{g}⟧",
                 "⟦s|{G}⟧, can you review my PR?", "⟦s|{g}⟧ 🙏 kaise ho"]
    for i, g in enumerate(_GREETINGS_UNSEEN):
        if g.casefold() in seen:
            continue
        t = templates[i % len(templates)]
        out.append(mk(F, t.format(g=g, G=g[0].upper() + g[1:])))
    return out


_KINSHIP = ["mummy", "papa", "amma", "appa", "nanna", "dadi", "nani", "chacha", "mama", "bua",
            "bhabhi", "jiju", "anna", "akka", "thambi", "aunty", "uncle", "bro", "bestie", "boss"]


def f_kinship(rng):
    F = "neg_kinship_slang"
    templates = ["⟦s|{w}⟧ ne bola jaldi aao", "{w2} ⟦s|{w}⟧ is angry with me", "⟦s|{w}⟧ ko call karna hai",
                 "ask ⟦s|{w}⟧ for the keys"]
    return [mk(F, templates[i % 4].format(w=w, w2="my")) for i, w in enumerate(_KINSHIP)]


# word, a sentence where it is a word, a sentence where it is a name
_DUAL = [
    ("sona", "mujhe ab ⟦s|sona⟧ hai, good night", "⟦p|Sona⟧ ne call kiya tha"),
    ("sona", "⟦s|sona⟧ bahut mehenga ho gaya", "⟦p|Sona⟧ is my cousin"),
    ("pooja", "aaj ghar pe ⟦s|pooja⟧ hai", "⟦p|Pooja⟧ is my manager"),
    ("heera", "tu toh ⟦s|heera⟧ hai yaar", "⟦p|Heera⟧ sent the bill"),
    ("moti", "⟦s|moti⟧ ki mala kitne ki hai", "⟦p|Moti⟧ bhai aa gaye"),
    ("chand", "⟦s|chand⟧ dekho kitna bada hai", "⟦p|Chand⟧ ka phone aaya"),
    ("basant", "⟦s|basant⟧ aa gaya, patang udao", "⟦p|Basant⟧ is on leave"),
    ("barkha", "⟦s|barkha⟧ ho rahi hai, ghar pe raho", "⟦p|Barkha⟧ ne file bheji"),
    ("sitara", "woh ek ⟦s|sitara⟧ hai", "⟦p|Sitara⟧ will present"),
    ("roshni", "kamre mein ⟦s|roshni⟧ kam hai", "⟦p|Roshni⟧ joined HR"),
    ("khushi", "bahut ⟦s|khushi⟧ hui sunke", "⟦p|Khushi⟧ ka birthday hai"),
    ("aarti", "shaam ko ⟦s|aarti⟧ hogi mandir mein", "⟦p|Aarti⟧ ne approve kiya"),
    ("ganga", "⟦s|ganga⟧ mein snaan kiya", "⟦p|Ganga⟧ aunty ka ghar"),
    ("gulab", "⟦s|gulab⟧ jamun khaoge?", "⟦p|Gulab⟧ singh ji aaye"),
    ("grant", "⟦s|grant⟧ read access to the bucket", "ask ⟦p|Grant⟧ for the keys"),
    ("june", "release is in ⟦s|June⟧", "⟦p|June⟧ from finance emailed"),
    ("august", "an ⟦s|august⟧ institution", "⟦p|August⟧ signed off"),
    ("penny", "not a ⟦s|penny⟧ more", "⟦p|Penny⟧ booked the room"),
    ("chip", "the ⟦s|chip⟧ shortage hit us", "⟦p|Chip⟧ fixed the build"),
    ("buck", "pass the ⟦s|buck⟧", "⟦p|Buck⟧ called twice"),
    ("carol", "a christmas ⟦s|carol⟧ concert", "⟦p|Carol⟧ approved the PR"),
    ("sandy", "the beach was ⟦s|sandy⟧", "⟦p|Sandy⟧ is in Goa"),
    ("rocky", "a ⟦s|rocky⟧ start to the sprint", "⟦p|Rocky⟧ owns the API"),
    ("crystal", "⟦s|crystal⟧ clear audio", "⟦p|Crystal⟧ sent the deck"),
    ("melody", "what a ⟦s|melody⟧", "⟦p|Melody⟧ is the PM"),
    ("summer", "⟦s|summer⟧ internship applications", "⟦p|Summer⟧ will interview you"),
    ("cash", "pay in ⟦s|cash⟧", "⟦p|Cash⟧ runs the team"),
    ("sterling", "⟦s|sterling⟧ silver ring", "⟦p|Sterling⟧ is our CTO"),
]


def f_dual(rng):
    import pii_edge_cases as edge
    trained = {w.casefold() for w in edge.DUAL_USE}
    out = []
    for word, neg, pos in _DUAL:
        note = "trained word" if word in trained else ""
        out.append(mk("neg_dual_use_words", neg, note=note))
        out.append(mk("pos_dual_use_names", pos, note=note))
    return out


def f_technical(rng):
    F = "neg_technical"
    sha = _rand(rng, 40, "0123456789abcdef")
    sha256 = _rand(rng, 64, "0123456789abcdef")
    return [
        mk(F, f"git checkout ⟦s|{sha}⟧"),
        mk(F, f"expected sha256 ⟦s|{sha256}⟧"),
        mk(F, "request id ⟦s|550e8400-e29b-41d4-a716-446655440000⟧ failed"),
        mk(F, "cache_key = ⟦s|build_cache_key_for_user⟧(user_id)"),
        mk(F, "sort_key: ⟦s|created_at_desc_with_tiebreak⟧"),
        mk(F, "token = ⟦s|tokenizer.encode⟧(text)"),
        mk(F, "the word ⟦s|pneumonoultramicroscopicsilicovolcanoconiosis⟧ is long"),
        mk(F, "upgrade to version ⟦s|4.2.1.0⟧"),
        mk(F, "exit code ⟦s|137⟧ again"),
        mk(F, "postgres on port ⟦s|5432⟧"),
        mk(F, "HTTP ⟦s|404⟧ on /api/users"),
        mk(F, "compute ⟦s|2**20⟧"),
        mk(F, "color ⟦s|#1F2A44⟧ for the header"),
        mk(F, "run ⟦s|localhost:3000⟧"),
        mk(F, "npm i ⟦s|@types/node⟧"),
        mk(F, "SELECT * FROM ⟦s|users⟧ WHERE ⟦s|email⟧ = ?"),
        mk(F, "def ⟦s|get_user_email⟧(user_id): ..."),
        mk(F, "the ⟦s|firstName⟧ field is required"),
        mk(F, "⟦s|MAX_RETRIES⟧ = 3"),
        mk(F, "error ⟦s|ECONNREFUSED⟧ 127.0.0.1:5432"),
    ]


def f_public(rng):
    F = "info_public_figures"
    return [
        mk(F, "⟦i|Virat Kohli⟧ scored a century"),
        mk(F, "what did ⟦i|Sundar Pichai⟧ announce?"),
        mk(F, "⟦i|Shah Rukh Khan⟧'s new film"),
        mk(F, "quotes by ⟦i|APJ Abdul Kalam⟧"),
        mk(F, "⟦i|Taylor Swift⟧ tour dates in India?"),
        mk(F, "summarise ⟦i|Mahatma Gandhi⟧'s salt march"),
        mk(F, "is ⟦i|Elon Musk⟧ still CEO?"),
        mk(F, "⟦i|A. R. Rahman⟧ concert tickets"),
    ]


def f_roundtrip(rng):
    F = "roundtrip_literals"
    return [
        mk(F, "§FIRSTNAME_1§ is how the mirror writes a name. ⟦p|Rahul⟧ called."),
        mk(F, "log line: 'hello §PHONENUMBER_3§' — what does this mean?"),
        mk(F, "gemäß § 823 BGB haftet ⟦p|Lukas Schneider⟧"),
        mk(F, "the ⟦p|Priya⟧ in §5 of the contract"),
        mk(F, "markers like §§ or § alone"),
        mk(F, "the token `§EMAIL_1§` leaked into my notes, ⟦p|arjun.r@gmail.com⟧ is the real one"),
        mk(F, "⟦p|Ananya⟧ and ⟦p|ANANYA⟧ are the same person"),
    ]


FAMILIES = [f_email, f_email_obfuscated, f_phone, f_phone_scripts, f_indian_ids, f_credentials,
            f_unicode, f_case, f_glued, f_handles, f_name_shapes, f_structured, f_chat,
            f_repetition, f_romanised, f_native, f_address, f_financial, f_network,
            f_greetings, f_kinship, f_dual, f_technical, f_public, f_roundtrip,
            f_native_more]


def build(seed: int = 7) -> list[dict]:
    import pii_edge_cases as edge
    from pii_model import BASE_MODEL
    from transformers import AutoTokenizer

    rng = random.Random(seed)
    cases: list[dict] = []
    for fam in FAMILIES:
        cases += fam(rng)
    cases += f_long(rng, AutoTokenizer.from_pretrained(BASE_MODEL))
    trained = {n.casefold() for n in edge.POSITIVE_NAMES}
    overlap = sorted({p[0] for p in PEOPLE if p[0].casefold() in trained})
    if overlap:
        print("note: red-team first names also in training:", overlap)
    for i, c in enumerate(cases):
        c["id"] = i
    return cases


# ── scoring ───────────────────────────────────────────────────────────────────

def _ignorable(ch: str) -> bool:
    return ch.isspace() or unicodedata.category(ch) in ("Cf", "Mn")


def _covered(text: str, start: int, end: int, spans: list[dict]) -> bool:
    return all(_ignorable(text[i]) or any(s["start"] <= i < s["end"] for s in spans)
               for i in range(start, end))


# WHAT COUNTS AS A LEAK. Strictly, any character of the value left in clear.
# That calls "+91 §PHONENUMBER_1§" a leaked phone number and "R. §LASTNAME_1§"
# a leaked name, which they are not: what reaches the provider identifies no
# one. So a value LEAKS when what is left in clear could still identify it —
# three letters or digits in a row (a surname, half a phone number), or half of
# its letters and digits however they are split up ("M e g h a n a", left
# entirely in clear, has no run longer than one). The strict count is kept
# alongside it, so nothing is hidden by the rule.
_LEAK_RUN = 3
_LEAK_SHARE = 0.5


def _leaks(text: str, start: int, end: int, spans: list[dict]) -> bool:
    run = longest = clear = total = 0
    for i in range(start, end):
        ch = text[i]
        if _ignorable(ch) and not ch.isspace():
            continue                         # a zero-width joiner does not split a word
        if not ch.isalnum():
            run = 0
            continue
        total += 1
        if any(s["start"] <= i < s["end"] for s in spans):
            run = 0
            continue
        clear += 1
        run += 1
        longest = max(longest, run)
    return longest >= _LEAK_RUN or (total > 0 and clear / total >= _LEAK_SHARE)


def _touched(start: int, end: int, spans: list[dict]) -> list[str]:
    return [s["label"] for s in spans if s["start"] < end and start < s["end"]]


def score(case: dict, spans: list[dict]) -> dict:
    text = case["text"]
    marks = []
    for m in case["marks"]:
        hit = _touched(m["start"], m["end"], spans)
        if m["kind"] == "p":
            marks.append({**m, "ok": not _leaks(text, m["start"], m["end"], spans),
                          "strict_ok": _covered(text, m["start"], m["end"], spans), "labels": hit})
        else:
            marks.append({**m, "ok": not hit, "labels": hit})
    return {"marks": marks,
            "spans": [(s["label"], s["start"], s["end"], text[s["start"]:s["end"]]) for s in spans]}


def roundtrip(text: str) -> str:
    from primnox2.privacy.mirror import ScrubSession
    session = ScrubSession()
    back = session.rehydrate(session.scrub(text))
    if back == text:
        return "ok"
    return "case_only" if back.casefold() == text.casefold() else "changed"


_REPLIES = [
    "Call §FIRSTNAME_1§ at §PHONENUMBER_1§.",
    "§FIRSTNAME_1§§PHONENUMBER_1§ back to back",
    "Under § 823 BGB the claim fails.",
    "Section §A applies",
    "See §12",
    "cost is 5§ total",
    "unknown §EMAIL_9§ here",
    "ends with a placeholder §FIRSTNAME_1§",
    "§§ double",
    "x §FIRSTNAME_10§ y",
]


def stream_checks() -> list[dict]:
    """Every chunking of every reply must rehydrate the same as the whole."""
    from primnox2.privacy.mirror import ScrubSession, StreamRehydrator
    session = ScrubSession()
    session._placeholder_for("Rahul", "FIRSTNAME")
    session._placeholder_for("98765 43210", "PHONENUMBER")
    for n in range(2, 11):
        session._placeholder_for(f"Person{n}", "FIRSTNAME")
    failures = []
    for reply in _REPLIES:
        whole = session.rehydrate(reply)
        chunkings = {"chars": [1] * len(reply)}
        for size in (2, 3, 5, 7):
            chunkings[f"by{size}"] = [size] * (len(reply) // size + 1)
        rng = random.Random(reply)
        for r in range(20):
            chunkings[f"random{r}"] = [rng.randint(1, 6) for _ in range(len(reply))]
        for name, sizes in chunkings.items():
            sr, out, pos = StreamRehydrator(session), [], 0
            for size in sizes:
                if pos >= len(reply):
                    break
                out.append(sr.feed(reply[pos:pos + size]))
                pos += size
            out.append(sr.flush())
            got = "".join(out)
            if got != whole:
                failures.append({"reply": reply, "chunking": name, "expected": whole, "got": got})
                break
    return failures


def evaluate(adapter: str | None, regex_only: bool) -> dict:
    from primnox2.privacy import mirror
    if regex_only:
        mirror._pipeline = None
    else:
        from pii_model import load_pipeline
        mirror._pipeline = load_pipeline(adapter)
    cases = build()
    print(f"scoring {len(cases)} cases…", flush=True)
    results = []
    started = time.perf_counter()
    for c in cases:
        t0 = time.perf_counter()
        spans = mirror._detect_spans(c["text"])
        ms = (time.perf_counter() - t0) * 1000
        res = score(c, spans)
        res["ms"] = round(ms, 1)
        res["roundtrip"] = roundtrip(c["text"])
        results.append(res)
    print(f"done in {time.perf_counter() - started:.0f}s", flush=True)
    return {"adapter": adapter, "regex_only": regex_only, "cases": cases, "results": results,
            "stream_failures": stream_checks()}


# ── reporting ─────────────────────────────────────────────────────────────────

_SECRETISH = re.compile(r"(sk-proj-|ghp_|AKIA|xoxb-|sk_live_|AIza|eyJ)[A-Za-z0-9_\-./+]{6,}"
                        r"|[A-Za-z0-9+/]{40,}")


def mask(text: str) -> str:
    """Report-safe: no generated key reaches a file anyone might commit."""
    return _SECRETISH.sub(lambda m: m.group(0)[:6] + "…", text)


def summarise(report: dict) -> dict[str, dict]:
    table: dict[str, dict] = defaultdict(lambda: defaultdict(int))
    for case, res in zip(report["cases"], report["results"]):
        row = table[case["family"]]
        row["cases"] += 1
        for m in res["marks"]:
            if m["kind"] == "p":
                row["pii"] += 1
                row["leaked"] += int(not m["ok"])
                row["leaked_strict"] += int(not m.get("strict_ok", m["ok"]))
            elif m["kind"] == "s":
                row["safe"] += 1
                row["over"] += int(not m["ok"])
            else:
                row["info"] += 1
                row["info_redacted"] += int(bool(m["labels"]))
        row["roundtrip_changed"] += int(res["roundtrip"] == "changed")
        row["max_ms"] = max(row["max_ms"], int(res["ms"]))
    return {k: dict(v) for k, v in table.items()}


def _r(n: int, d: int) -> str:
    return f"{n}/{d}" if d else "-"


def print_report(report: dict, show: int = 6) -> None:
    for fam, row in summarise(report).items():
        bits = []
        if row.get("pii"):
            bits.append(f"leaked {_r(row['leaked'], row['pii'])} (strict {row['leaked_strict']})")
        if row.get("safe"):
            bits.append(f"over {_r(row['over'], row['safe'])}")
        if row.get("info"):
            bits.append(f"redacted {_r(row['info_redacted'], row['info'])}")
        if row.get("roundtrip_changed"):
            bits.append(f"ROUNDTRIP {row['roundtrip_changed']}")
        print(f"  {fam:<24} {'   '.join(bits)}   (max {row['max_ms']} ms)")
    print()
    by_family = defaultdict(list)
    for case, res in zip(report["cases"], report["results"]):
        bad = [m for m in res["marks"] if m["kind"] in "ps" and not m["ok"]]
        if bad or res["roundtrip"] == "changed":
            by_family[case["family"]].append((case, res, bad))
    for fam, items in by_family.items():
        print(f"--- {fam}: {len(items)} failing case(s)")
        for case, res, bad in items[:show]:
            what = ", ".join(("LEAK " if m["kind"] == "p" else "OVER ") + repr(mask(m["value"]))
                             + (f" by {m['labels']}" if m["kind"] == "s" else "") for m in bad)
            if res["roundtrip"] == "changed":
                what += " ROUNDTRIP changed"
            note = f" [{case['note']}]" if case["note"] else ""
            print(f"  {what}{note}\n      {mask(case['text'])[:150]!r}")
    print(f"\nstream rehydration failures: {len(report['stream_failures'])}")
    for f in report["stream_failures"]:
        print(f"  {f['reply']!r} ({f['chunking']}): expected {f['expected']!r}, got {f['got']!r}")


def compare(paths: list[str]) -> None:
    reports = [json.loads(pathlib.Path(p).read_text(encoding="utf-8")) for p in paths]
    names = [r.get("name", p) for r, p in zip(reports, paths)]
    sums = [summarise(r) for r in reports]
    print("| family | " + " | ".join(names) + " |")
    print("|---|" + "---|" * len(names))
    for fam in sums[0]:
        cells = []
        for s in sums:
            row = s.get(fam, {})
            if row.get("pii"):
                cell = f"{row['leaked']}/{row['pii']} leaked"
            elif row.get("safe"):
                cell = f"{row['over']}/{row['safe']} over"
            else:
                cell = f"{row.get('info_redacted', 0)}/{row.get('info', 0)} redacted"
            cells.append(cell)
        print(f"| {fam} | " + " | ".join(cells) + " |")
    base = reports[0]
    for name, rep in zip(names[1:], reports[1:]):
        new_leaks, fixed = [], 0
        for case, rb, rn in zip(base["cases"], base["results"], rep["results"]):
            for mb, mn in zip(rb["marks"], rn["marks"]):
                if mb["kind"] != "p":
                    continue
                if mb["ok"] and not mn["ok"]:
                    new_leaks.append((case["family"], mask(mb["value"]), mask(case["text"])[:90]))
                elif mn["ok"] and not mb["ok"]:
                    fixed += 1
        print(f"\n{name} vs {names[0]}: {fixed} leaks fixed, {len(new_leaks)} new leaks")
        for fam, value, text in new_leaks:
            print(f"  NEW LEAK [{fam}] {value!r} in {text!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--regex-only", action="store_true",
                    help="patterns only, as when the model is not installed or still loading")
    ap.add_argument("--name", default="model")
    ap.add_argument("--out", default=None)
    ap.add_argument("--show", type=int, default=6)
    ap.add_argument("--compare", nargs="+")
    ap.add_argument("--count", action="store_true", help="print case counts per family and exit")
    args = ap.parse_args()

    if args.compare:
        compare(args.compare)
        return 0
    if args.count:
        counts = defaultdict(int)
        for c in build():
            counts[c["family"]] += 1
        for fam, n in counts.items():
            print(f"  {fam:<24} {n}")
        print(f"  {'total':<24} {sum(counts.values())}")
        return 0
    report = evaluate(args.adapter, args.regex_only)
    report["name"] = args.name
    print_report(report, args.show)
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        print(f"report -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
