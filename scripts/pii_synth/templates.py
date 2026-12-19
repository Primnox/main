"""Sentence templates with {SLOT}s, written by an LLM and cached.

The LLM writes only the words around the PII. It never writes a value: a slot
is filled by fillers.py, so a span's offsets are known exactly and a value is
never something the model half-remembered from a real person.

Each (language, register) pair is asked for separately, so no language is
written as an English sentence with a few words swapped. The answers are
cached in data/pii_synth/templates.jsonl, one line per template, keyed by the
pair and batch, so a re-run asks only for what is missing and the corpus can
be rebuilt with no network.

The endpoint is any OpenAI-compatible chat API. The default is the router the
project already uses; the free models there were what had balance on
2026-12-19 (`free/glm-5.3-flash` first, the others as fallbacks).

Languages HELD OUT here because data/pii_eval.jsonl holds them out entirely
(its `unseen_language` slice): Swahili, Korean, Turkish, Filipino, Zulu, Greek,
Polish, Kannada, Vietnamese. Training on them would turn that slice into a
memory test.

Usage:
    python scripts/pii_synth/templates.py --batches 2 --workers 6
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import pathlib
import re
import threading
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "pii_synth" / "templates.jsonl"

ENDPOINT = os.environ.get("PII_SYNTH_ENDPOINT", "https://api.apinex.bond/v1/chat/completions")
MODELS = os.environ.get(
    "PII_SYNTH_MODELS", "free/qwen-3.8-max,free/glm-5.3-flash,free/glm-5.3").split(",")

# Slots the LLM may use. Each maps to one of the model's ai4privacy labels in
# fillers.py; the India-specific ones (AADHAAR, PAN, UPI, IFSC) have no label
# of their own in that set and take the nearest one.
SLOTS = [
    "FIRSTNAME", "LASTNAME", "FULLNAME", "MIDDLENAME", "PREFIX",
    "PHONENUMBER", "EMAIL", "USERNAME", "PASSWORD", "PIN", "OTP",
    "CITY", "STATE", "STREET", "BUILDINGNUMBER", "ZIPCODE", "SECONDARYADDRESS",
    "DATE", "DOB", "AGE", "TIME",
    "AADHAAR", "PAN", "UPI", "IFSC", "ACCOUNTNUMBER", "IBAN", "SSN", "PASSPORT",
    "CREDITCARDNUMBER", "CREDITCARDCVV", "AMOUNT",
    "IPV4", "IPV6", "MAC", "URL", "VEHICLEVRM", "COMPANYNAME", "JOBTITLE",
    "GPS", "APIKEY",
]
_SLOT_RE = re.compile(r"\{([A-Z0-9_]+)\}")

# (code, how to describe it to the LLM, script note)
LANGUAGES = [
    ("en", "English", ""),
    ("en-IN", "Indian English", "Latin script"),
    ("hi-Latn", "Hinglish (romanised Hindi mixed with English)", "Latin script only"),
    ("hi", "Hindi", "Devanagari script"),
    ("te-Latn", "Tenglish (romanised Telugu mixed with English)", "Latin script only"),
    ("te", "Telugu", "Telugu script"),
    ("ta-Latn", "Tanglish (romanised Tamil mixed with English)", "Latin script only"),
    ("ta", "Tamil", "Tamil script"),
    ("bn-Latn", "Banglish (romanised Bengali mixed with English)", "Latin script only"),
    ("bn", "Bengali", "Bengali script"),
    ("mr", "Marathi", "Devanagari script"),
    ("gu", "Gujarati", "Gujarati script"),
    ("ml", "Malayalam", "Malayalam script"),
    ("pa", "Punjabi", "Gurmukhi script"),
    ("ur", "Urdu", "Urdu (Perso-Arabic) script"),
    ("ar", "Arabic", "Arabic script"),
    ("fa", "Persian", "Persian script"),
    ("he", "Hebrew", "Hebrew script"),
    ("ru", "Russian", "Cyrillic"),
    ("uk", "Ukrainian", "Cyrillic"),
    ("de", "German", ""), ("fr", "French", ""), ("es", "Spanish", ""),
    ("pt", "Portuguese (Brazil)", ""), ("it", "Italian", ""), ("nl", "Dutch", ""),
    ("sv", "Swedish", ""), ("cs", "Czech", ""), ("ro", "Romanian", ""),
    ("id", "Indonesian", ""), ("th", "Thai", "Thai script"),
    ("zh", "Chinese", "Simplified Chinese characters"),
    ("ja", "Japanese", "Japanese, kana and kanji"),
]

REGISTERS = {
    "chat": "casual chat or WhatsApp messages between friends, family or coworkers; short, informal, emoji allowed",
    "email": "emails or email fragments (greeting, body, sign-off), work or personal",
    "form": "form-like or structured text: key: value lines, a profile, an invoice, a KYC form, a CSV row with a header",
    "assistant": "requests a person types to an AI assistant, asking it to do something that involves their own details",
    "tech": "developer text: a log line, a config or .env file, a JSON snippet, a stack trace, a SQL insert, a git commit, a support ticket",
    "voice": "speech-to-text transcripts of someone saying their details aloud, run-on, no punctuation, numbers as spoken",
}

NEGATIVE_KINDS = {
    "greetings": "everyday messages full of greetings, thanks, blessings, interjections, exclamations and kinship terms (mother, uncle, brother, sister-in-law, elder) - but with NO actual person's name, number, address or any other personal data",
    "lookalikes": "sentences using words that look like names or places but are used as ordinary words here (a month, a virtue, a colour, a flower, a weather word, a dish, a god's name used as an exclamation, a country or famous city mentioned as general knowledge) - with NO personal data about anyone",
    "tech": "developer text with identifiers, function names, variable names, product names, version numbers, timestamps in logs, hex hashes of commits, error codes, library names - and NO personal data",
    "public": "general-knowledge questions and statements about public figures, historical people, companies, brands, cities and countries (as topics, not as anyone's address) - with NO private person's data",
}

PROMPT = """You write training data for a privacy filter that must find personal data in text.

Write {n} different {lang_desc} texts. {script_line}
Register: {register_desc}.

Mark every piece of personal data with a slot in curly braces instead of writing a value. Allowed slots:
{slots}
FULLNAME is a whole name; FIRSTNAME / LASTNAME are parts. OTP and PIN are short codes. APIKEY is a secret token. GPS is coordinates.
Use 1 to 4 slots per text; vary which slots you use - do not use FIRSTNAME and PHONENUMBER in every text.
Put slots where real values would go in that language, including glued to a suffix or postposition if the language does that (e.g. "{{FIRSTNAME}}ko", "{{CITY}}lo", "{{CITY}}-ல்").
Never write an actual name, number, email or address yourself - only slots.
Vary length (3 to 60 words), tone and topic. Do not number them.

Return ONLY a JSON array of strings."""

NEG_PROMPT = """You write training data for a privacy filter. These are NEGATIVE examples: text with no personal data, which the filter must leave alone.

Write {n} different {lang_desc} texts. {script_line}
Kind: {kind_desc}.
Vary length (2 to 40 words), tone and topic. No curly braces. Do not number them.

Return ONLY a JSON array of strings."""

_lock = threading.Lock()
# The router's free tier allows 5 requests a minute for the whole account
# (measured 2026-12-19, "Max 5 requests per minute for this account"), so
# requests are spaced, not just retried.
_SPACING = float(os.environ.get("PII_SYNTH_SPACING", "12.5"))
_next_slot = [0.0]


def _wait_turn() -> None:
    with _lock:
        now = time.time()
        start = max(now, _next_slot[0])
        _next_slot[0] = start + _SPACING
    time.sleep(max(0.0, start - now))


def _ask(prompt: str, timeout: int = 180) -> list[str]:
    last = None
    for attempt in range(8):
        model = MODELS[attempt % len(MODELS)]
        body = json.dumps({"model": model, "temperature": 1.0,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        _wait_turn()
        req = urllib.request.Request(ENDPOINT, data=body, headers={
            "content-type": "application/json",
            # The session proxy replaces this; a real key goes in PII_SYNTH_KEY.
            "authorization": "Bearer " + os.environ.get("PII_SYNTH_KEY", "x")})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                content = json.load(resp)["choices"][0]["message"]["content"]
            match = re.search(r"\[.*\]", content, re.S)
            items = json.loads(match.group(0)) if match else []
            items = [s.strip() for s in items if isinstance(s, str) and s.strip()]
            if items:
                return items
            last = "empty answer"
        except Exception as exc:  # network, rate limit, bad JSON: try the next model
            last = exc
            if "429" in str(exc):   # spacing slipped (another client?): the turn queue waits
                continue
        time.sleep(2 + 3 * attempt)
    raise RuntimeError(f"no answer after retries: {last}")


def _valid(text: str, negative: bool) -> bool:
    slots = _SLOT_RE.findall(text)
    if negative:
        return "{" not in text and "}" not in text
    if not slots or any(s not in SLOTS for s in slots):
        return False
    # A stray brace means a slot the regex could not read ("{ FIRSTNAME }").
    return text.count("{") == len(slots) and text.count("}") == len(slots)


def jobs(batches: int, per_batch: int) -> list[dict]:
    out = []
    for code, desc, script in LANGUAGES:
        script_line = f"Write in {script}." if script else ""
        for reg, reg_desc in REGISTERS.items():
            for b in range(batches):
                out.append({"key": f"{code}|{reg}|{b}", "lang": code, "register": reg,
                            "negative": False,
                            "prompt": PROMPT.format(n=per_batch, lang_desc=desc,
                                                    script_line=script_line,
                                                    register_desc=reg_desc,
                                                    slots=", ".join(SLOTS))})
        for kind, kind_desc in NEGATIVE_KINDS.items():
            for b in range(batches):
                out.append({"key": f"{code}|neg-{kind}|{b}", "lang": code,
                            "register": f"neg-{kind}", "negative": True,
                            "prompt": NEG_PROMPT.format(n=per_batch, lang_desc=desc,
                                                        script_line=script_line,
                                                        kind_desc=kind_desc)})
    return out


def load() -> list[dict]:
    if not CACHE.exists():
        return []
    return [json.loads(l) for l in CACHE.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batches", type=int, default=2)
    ap.add_argument("--per-batch", type=int, default=30)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--only", default=None, help="comma-separated language codes")
    args = ap.parse_args()

    done = {row["key"] for row in load()}
    todo = [j for j in jobs(args.batches, args.per_batch) if j["key"] not in done]
    if args.only:
        keep = set(args.only.split(","))
        todo = [j for j in todo if j["lang"] in keep]
    print(f"{len(done)} keys cached, {len(todo)} to ask", flush=True)
    CACHE.parent.mkdir(parents=True, exist_ok=True)

    def run(job: dict) -> tuple[dict, list[str] | Exception]:
        try:
            return job, _ask(job["prompt"])
        except Exception as exc:
            return job, exc

    kept = bad = failed = 0
    with cf.ThreadPoolExecutor(args.workers) as pool:
        for i, (job, result) in enumerate(pool.map(run, todo), 1):
            if isinstance(result, Exception):
                failed += 1
                print(f"  FAILED {job['key']}: {result}", flush=True)
                continue
            rows = []
            for text in result:
                if _valid(text, job["negative"]):
                    rows.append({"key": job["key"], "lang": job["lang"],
                                 "register": job["register"], "negative": job["negative"],
                                 "template": text})
                else:
                    bad += 1
            kept += len(rows)
            with _lock, CACHE.open("a", encoding="utf-8") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            if i % 20 == 0:
                print(f"  {i}/{len(todo)}  kept {kept}  invalid {bad}  failed {failed}", flush=True)
    print(f"done: kept {kept}, invalid {bad}, failed jobs {failed}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
