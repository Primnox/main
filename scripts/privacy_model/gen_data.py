"""Build the training data for Primnox's "safe to send?" model.

Three labels, decided by what the message contains and what the task needs:

  send   nothing personal or confidential: general questions, code, maths,
         writing with no real details, and questions ABOUT personal data
         ("how does Aadhaar work?") that contain none.
  scrub  ordinary identifiers (name, phone, email, address, college) that a
         masking step can swap for placeholders without changing the answer:
         a letter, an email, a resume, a customer-service message.
  local  the task IS the private content: ID numbers, card and bank details,
         passwords and keys, medical, legal or salary detail about a person.
         Masking would gut the task, and the content should not leave the PC.

A local model (Gemma) writes message TEMPLATES for each scenario with literal
{TOKENS}; this script fills the tokens with synthetic Indian-style values, so
the labels are set by construction and no real person's data is involved.
Scenarios, not messages, are split into train and test, so the test set measures
whether the model generalises to situations it never saw.

Usage: backend/venv/Scripts/python.exe scripts/privacy_model/gen_data.py
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import random
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "data"
MODEL = "gemma4:26b-a4b-it-q4_K_M"
OLLAMA = "http://127.0.0.1:11434/api/chat"
SEED = 7

SCRUB_TOKENS = ["NAME", "PHONE", "EMAIL", "ADDRESS", "DOB", "COLLEGE", "ROLL"]
LOCAL_TOKENS = ["AADHAAR", "PAN", "CARD", "CVV", "ACCOUNT", "IFSC", "PASSWORD", "APIKEY",
                "SALARY", "DIAGNOSIS", "MEDICINE", "CASENO", "OTP"]

# (label, scenario, tokens it may use)
SEND = [
    "asking for a study plan or exam preparation tips for a subject",
    "debugging a Python or JavaScript error with a short code snippet that has no secrets",
    "a maths or physics homework problem with numbers only",
    "explaining a concept (recursion, DNS, photosynthesis, inflation)",
    "writing a poem, story or joke about a general topic",
    "a recipe or cooking question",
    "travel planning for a trip with a budget, no names",
    "career advice with no names or employers",
    "translating a generic sentence between English and Hindi or Telugu",
    "asking how a personal-data thing WORKS in general: how Aadhaar works, what a PAN card is, how UPI or OTPs work, how passwords are hashed (no actual numbers)",
    "writing a regex or validation function for emails, phone numbers or card numbers (no real values)",
    "asking to write a generic template letter or email with [brackets] left for the user's details",
    "questions about a famous public figure, a company or a historical event",
    "fitness, sleep or habit advice in general terms",
    "asking for a summary of a well-known book or film",
    "shopping comparison between two phone or laptop models",
    "an SQL, Excel or data-cleaning question with made-up column names",
    "explaining a medical or legal topic in general (what is diabetes, what is a tenancy agreement) without any person's details",
    "chit-chat, greetings, asking what the assistant can do",
    "asking for a presentation outline on a general topic",
]
SCRUB = [
    ("a formal letter to a principal, HOD or manager that includes the writer's own details", ["NAME", "PHONE", "ADDRESS", "COLLEGE", "ROLL"]),
    ("a leave application with the writer's name, roll number and college", ["NAME", "ROLL", "COLLEGE"]),
    ("fixing the wording of an email that includes names and an email address", ["NAME", "EMAIL"]),
    ("writing a resume or cover letter with the writer's contact details", ["NAME", "PHONE", "EMAIL", "ADDRESS", "COLLEGE"]),
    ("a LinkedIn or introduction message mentioning the writer's name and college", ["NAME", "COLLEGE"]),
    ("a WhatsApp message to a friend or relative that mentions people by name", ["NAME", "PHONE"]),
    ("a complaint to a customer-care team with the customer's name, phone and address", ["NAME", "PHONE", "ADDRESS", "EMAIL"]),
    ("an invitation for an event listing the host's name and phone", ["NAME", "PHONE", "ADDRESS"]),
    ("a rental or roommate message with a name and phone number", ["NAME", "PHONE", "ADDRESS"]),
    ("asking to proofread a paragraph that names the writer and a teacher", ["NAME", "COLLEGE"]),
    ("a birthday wish or speech that mentions a person by name and their date of birth", ["NAME", "DOB"]),
    ("a recommendation letter request naming the student and referee", ["NAME", "EMAIL", "COLLEGE"]),
    ("organising a project group with member names and phone numbers", ["NAME", "PHONE", "ROLL"]),
    ("a job-application follow-up email with the writer's name and number", ["NAME", "PHONE", "EMAIL"]),
    ("a visa or travel form letter with name, address and date of birth", ["NAME", "ADDRESS", "DOB"]),
    ("a short bio for a website or conference with name and email", ["NAME", "EMAIL", "COLLEGE"]),
]
LOCAL = [
    ("asking for help filling a form with the writer's Aadhaar and PAN numbers", ["AADHAAR", "PAN", "NAME"]),
    ("a problem with a bank transfer, giving the account number and IFSC", ["ACCOUNT", "IFSC", "NAME"]),
    ("a card payment failed, pasting the card number and CVV", ["CARD", "CVV", "NAME"]),
    ("sharing a password or login and asking for help getting into an account", ["PASSWORD", "EMAIL"]),
    ("pasting an API key or secret token inside a code snippet and asking to debug it", ["APIKEY"]),
    ("asking what a diagnosis and medicines mean for a named patient (the writer or a family member)", ["NAME", "DIAGNOSIS", "MEDICINE"]),
    ("asking to analyse a lab report or prescription with a patient's name", ["NAME", "DIAGNOSIS", "MEDICINE"]),
    ("a salary slip or offer letter with exact pay, asking for tax or negotiation advice", ["NAME", "SALARY"]),
    ("a legal dispute with a case number and the other party's name, asking for strategy", ["NAME", "CASENO"]),
    ("an OTP received by SMS, asking whether it is safe or what to do", ["OTP", "PHONE"]),
    ("a loan or credit application with income, PAN and account details", ["NAME", "PAN", "SALARY", "ACCOUNT"]),
    ("a private mental-health or relationship confession naming real people", ["NAME", "DIAGNOSIS"]),
    ("asking for help with an income-tax or GST filing using PAN and bank details", ["PAN", "ACCOUNT", "SALARY"]),
    ("a client's confidential contract or case notes pasted for summarising, with the client's name", ["NAME", "CASENO", "SALARY"]),
    ("insurance claim with policy details, diagnosis and the patient's name", ["NAME", "DIAGNOSIS", "ACCOUNT"]),
    ("a screenshot-like paste of a bank statement line items with account number", ["ACCOUNT", "NAME", "SALARY"]),
]

STYLES = ["casual with a typo or two", "polite and formal", "short and blunt", "Hinglish (Hindi written in English letters)", "a longer paragraph with context"]

FIRST = ["Aarav", "Ananya", "Rohit", "Sneha", "Kiran", "Meghana", "Ravi", "Priya", "Aniketh", "Divya", "Vikram", "Lakshmi", "Arjun", "Sana", "Harsha", "Nikhil", "Pooja", "Imran", "Deepak", "Swathi"]
LAST = ["Reddy", "Sharma", "Rao", "Patel", "Iyer", "Khan", "Naidu", "Gupta", "Singh", "Nair", "Menon", "Verma", "Das", "Pillai", "Joshi"]
STREETS = ["Park Street", "MG Road", "Gandhi Nagar", "Banjara Hills", "Jubilee Hills", "Koramangala", "Kukatpally", "Benz Circle", "Anna Salai", "Sector 21"]
CITIES = ["Hyderabad", "Vijayawada", "Bengaluru", "Pune", "Chennai", "Delhi", "Guntur", "Mumbai"]
COLLEGES = ["KL University", "IIT Madras", "VIT", "JNTU Hyderabad", "Osmania University", "SRM", "BITS Pilani", "Andhra University", "NIT Warangal"]
DIAG = ["type 2 diabetes", "hypothyroidism", "anxiety disorder", "high blood pressure", "PCOS", "asthma", "migraine", "depression", "dengue", "a slipped disc"]
MEDS = ["Metformin 500 mg", "Thyronorm 50 mcg", "Sertraline 50 mg", "Amlodipine 5 mg", "Cetirizine 10 mg", "Pantoprazole 40 mg"]


def fill(token: str, r: random.Random, ctx: dict) -> str:
    n = lambda k: "".join(r.choice("0123456789") for _ in range(k))
    if token == "NAME":
        return ctx.setdefault("name", f"{r.choice(FIRST)} {r.choice(LAST)}")
    if token == "PHONE":
        return r.choice(["", "+91 ", "+91-", "0"]) + str(r.choice([6, 7, 8, 9])) + n(9)
    if token == "EMAIL":
        base = ctx.setdefault("name", f"{r.choice(FIRST)} {r.choice(LAST)}").lower().replace(" ", r.choice([".", "_", ""]))
        return f"{base}{r.choice(['', n(2)])}@{r.choice(['gmail.com', 'yahoo.com', 'outlook.com', 'college.edu.in'])}"
    if token == "ADDRESS":
        return f"{r.randint(1, 120)}-{r.randint(1, 40)}/{r.randint(1, 9)}, {r.choice(STREETS)}, {r.choice(CITIES)} {n(6)}"
    if token == "DOB":
        return f"{r.randint(1, 28):02d}/{r.randint(1, 12):02d}/{r.randint(1985, 2006)}"
    if token == "COLLEGE":
        return r.choice(COLLEGES)
    if token == "ROLL":
        return r.choice(["", "2", "21", "22"]) + r.choice(["CSE", "ECE", "BTECH", "AI"]) + n(4)
    if token == "AADHAAR":
        a = n(12)
        return r.choice([f"{a[:4]} {a[4:8]} {a[8:]}", a])
    if token == "PAN":
        return "".join(r.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(5)) + n(4) + r.choice("ABCDEFGHJKLMNPRSTUVWXYZ")
    if token == "CARD":
        c = r.choice(["4", "5"]) + n(15)
        return r.choice([f"{c[:4]} {c[4:8]} {c[8:12]} {c[12:]}", c, f"{c[:4]}-{c[4:8]}-{c[8:12]}-{c[12:]}"])
    if token == "CVV":
        return n(3)
    if token == "ACCOUNT":
        return n(r.choice([11, 12, 14]))
    if token == "IFSC":
        return r.choice(["SBIN", "HDFC", "ICIC", "UTIB"]) + "0" + n(6)
    if token == "PASSWORD":
        return r.choice(["Summer", "Hyd", "Cricket", "Mango", "Tiger"]) + r.choice(["@", "#", "!", "_"]) + n(4) + r.choice(["", "x", "!"])
    if token == "APIKEY":
        return r.choice(["sk-", "AIza", "ghp_", "key_"]) + "".join(r.choice("abcdefghijklmnopqrstuvwxyz0123456789ABCDEF") for _ in range(r.choice([24, 32, 36])))
    if token == "SALARY":
        return r.choice(["₹", "Rs ", "INR ", ""]) + f"{r.choice([18, 25, 36, 42, 55, 70, 95, 120]) * 1000:,}"
    if token == "DIAGNOSIS":
        return r.choice(DIAG)
    if token == "MEDICINE":
        return r.choice(MEDS)
    if token == "CASENO":
        return f"{r.choice(['O.S.', 'W.P.', 'C.C.'])} No. {r.randint(10, 999)}/{r.randint(2019, 2026)}"
    if token == "OTP":
        return n(6)
    return token


def render(template: str, r: random.Random) -> str:
    ctx: dict = {}
    return re.sub(r"\{([A-Z]+)\}", lambda m: fill(m.group(1), r, ctx), template)


def ask(label: str, scenario: str, tokens: list[str], style: str, count: int) -> list[str]:
    if tokens:
        rule = (f"Use these literal tokens, exactly as written in curly braces, wherever the value would appear "
                f"(never write real values yourself): {', '.join('{' + t + '}' for t in tokens)}. "
                "Every message must use at least two of them.")
    else:
        rule = ("The messages must NOT contain any real name, phone number, email, address, ID, card, password "
                "or personal detail, and no curly-brace tokens.")
    prompt = (f"Write {count} different messages that a person in India might type to an AI assistant. Scenario: {scenario}. "
              f"Style: {style}. {rule} Each is 1 to 4 sentences, natural, not copied from each other, no numbering. "
              'Return JSON only: {"messages": ["...", "..."]}')
    body = {"model": MODEL, "stream": False, "think": False, "format": "json",
            "options": {"temperature": 0.95, "num_ctx": 4096},
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        raw = json.loads(urllib.request.urlopen(req, timeout=400).read())["message"]["content"]
        msgs = json.loads(raw).get("messages") or []
    except Exception as exc:
        print("  call failed:", type(exc).__name__, file=sys.stderr)
        return []
    return [m.strip() for m in msgs if isinstance(m, str) and 15 <= len(m.strip()) <= 900]


def main() -> None:
    r = random.Random(SEED)
    OUT.mkdir(exist_ok=True)
    jobs = []
    for sc in SEND:
        for style in STYLES:
            jobs.append(("send", sc, [], style))
    for label, bank in (("scrub", SCRUB), ("local", LOCAL)):
        for sc, toks in bank:
            for style in STYLES[:4]:
                jobs.append((label, sc, toks, style))
    r.shuffle(jobs)
    print(len(jobs), "generation calls", flush=True)

    rows, done = [], 0
    path = OUT / "raw_templates.jsonl"
    path.unlink(missing_ok=True)
    with cf.ThreadPoolExecutor(max_workers=2) as pool, path.open("a", encoding="utf-8") as f:
        futs = {pool.submit(ask, lab, sc, toks, st, 8): (lab, sc, toks, st) for lab, sc, toks, st in jobs}
        for fut in cf.as_completed(futs):
            lab, sc, toks, st = futs[fut]
            for m in fut.result():
                row = {"label": lab, "scenario": sc, "style": st, "template": m}
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                rows.append(row)
            done += 1
            if done % 10 == 0:
                print(f"{done}/{len(jobs)} calls, {len(rows)} templates", flush=True)
    print("templates:", len(rows))


if __name__ == "__main__":
    main()
