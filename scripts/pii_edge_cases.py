"""Edge cases for the privacy-mirror adapter, split so the evaluation means something.

WHAT IS HERE. Five families, each a way the shipped detector is wrong or could
be made wrong by fixing the first:

  multilingual_negative  greetings, thanks and interjections in ~30 languages,
                         romanised. The measured failure: `namaste` FIRSTNAME
                         at 0.999.
  codemixed_negative     whole Hinglish / Tanglish / Tenglish chat lines with no
                         PII in them, so the model sees the words in their own
                         sentences rather than only in English templates.
  dual_use               words that are a name only in context: "Will you
                         check?" vs "Will pushed the fix", "bahut sundar hai"
                         vs "Sundar ne PR merge kiya". Both sides, same word.
  name_positive          real names in the places the negatives teach the model
                         to relax: straight after a greeting, before an
                         honorific, lowercase, inside romanised Hindi. Short
                         names (Li, Bo, Om) on purpose.
  romanised_pii          phone numbers, emails and cities inside romanised
                         sentences, with their suffixes glued on ("Chennaila").

WHY THE SPLIT IS BY WORD AND BY LANGUAGE. An eval that reuses the training
words measures memory, and a model that memorised `namaste` has not learned
anything about `vanakkam`. So every word, name and city is assigned to train
or eval by a stable hash of the word itself, and a set of languages is held
out entirely. The eval reports three numbers that mean different things:

  known_failure      the words measured as false positives before training —
                     trained on, so this is "did it learn the fix", not
                     generalisation
  unseen_word        a new word from a language the model was trained on
  unseen_language    a word from a language it never saw in training

Eval sentences use their own templates too, so a template is never the thing
being recognised.

THE BENCHMARK STAYS CLEAN. backend/bench_scrubber.py is the measurement this
repo already trusts. Every name it uses and every dual-use word in its clean
text is kept out of training, so its numbers after training are still a
held-out measurement rather than a score on the training set.

Nothing here is real PII. Phones are random digits, emails use the reserved
example.* domains, and the names are common given names with no surname.
"""
from __future__ import annotations

import hashlib
import pathlib
import random
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# ── the split ────────────────────────────────────────────────────────────────

EVAL_FRACTION_OF_256 = 64          # 25% of words go to eval


def _hash_bucket(word: str) -> str:
    digest = hashlib.md5(word.casefold().encode("utf-8")).digest()
    return "eval" if digest[0] < EVAL_FRACTION_OF_256 else "train"


# Whole languages never seen in training. Kannada is held out deliberately:
# it is close to Telugu, which the transliterated corpus does train on, so it
# measures whether that transfers.
HELD_OUT_LANGUAGES = {
    "swahili", "korean", "turkish", "filipino", "zulu", "greek", "polish",
    "kannada", "vietnamese",
}

# ── multilingual negatives ───────────────────────────────────────────────────
# Only words that are NOT also a common given name. Left out on purpose:
# "anna" (Tamil elder brother, and Anna), "ben" (Gujarati sister, and Ben),
# "guru", "mitra", "ayo", "ty", "kollam" (a city), "jai shri krishna".
GREETINGS: dict[str, list[str]] = {
    "hindi": ["namaste", "namaskar", "shukriya", "dhanyavaad", "yaar", "bhai",
              "behen", "acha", "accha", "theek hai", "thik hai", "arre", "arey",
              "chalo", "chaliye", "bas", "kya", "haan", "haanji", "nahi", "nahin",
              "matlab", "waise", "phir", "bilkul", "zaroor", "shabash", "wah",
              "wah wah", "oye", "abey", "dekho", "suno", "badhiya", "bahut badhiya",
              "mast", "jhakaas", "bindaas", "pakka", "sahi hai", "koi baat nahi",
              "chalta hai", "arre baap re", "uff", "haye", "oho", "bhaiya", "didi",
              "dost", "ji", "ji haan", "kaise ho", "kya haal hai", "jugaad"],
    "urdu": ["salaam", "assalam alaikum", "walaikum assalam", "mashallah",
             "alhamdulillah", "khuda hafiz", "jazakallah", "subhanallah", "adaab",
             "inshallah"],
    "tamil": ["vanakkam", "nandri", "romba nandri", "seri", "illa", "aamaa", "enna",
              "machan", "macha", "paravaillai", "dei", "aiyo", "akka", "poda"],
    "telugu": ["namaskaram", "dhanyavaadalu", "emandi", "baagunnara", "ledu",
               "avunu", "sare", "ayyo", "bava", "enti"],
    "kannada": ["namaskara", "dhanyavadagalu", "houdu", "illa", "maga", "swalpa",
                "banni", "chennagide"],
    "malayalam": ["namaskaram", "nanni", "sheri", "alle", "chetta", "chechi", "mone",
                  "adipoli", "enthu"],
    "bengali": ["nomoshkar", "dhonnobad", "kemon acho", "bhalo", "khub bhalo",
                "dada", "ki khobor", "thik ache"],
    "marathi": ["namaskar", "dhanyavad", "kasa kay", "bara", "aho", "bhau", "chhan",
                "nako"],
    "gujarati": ["kem cho", "majama", "aavjo", "aabhar", "saru"],
    "punjabi": ["sat sri akal", "paaji", "veere", "balle balle", "chak de", "kidda",
                "changa", "oye hoye", "shukriya"],
    "arabic": ["marhaba", "shukran", "yalla", "habibi", "ahlan", "ahlan wa sahlan",
               "wallah", "khalas", "mabrouk", "inshallah"],
    "persian": ["salam", "mamnoon", "khodahafez", "chetori", "merci"],
    "japanese": ["arigato", "arigatou", "konnichiwa", "sayonara", "ohayo",
                 "sumimasen", "sugoi", "oyasumi", "ganbatte", "itadakimasu",
                 "otsukaresama", "yoroshiku", "daijoubu", "naruhodo", "hai", "iie"],
    "chinese": ["nihao", "xiexie", "zaijian", "meiguanxi", "duibuqi", "jiayou",
                "aiya", "haode"],
    "korean": ["annyeong", "annyeonghaseyo", "kamsahamnida", "gomawo", "aniyo",
               "daebak", "aigoo", "hwaiting", "jinjja", "mianhae"],
    "spanish": ["hola", "gracias", "buenos dias", "buenas", "vale", "claro", "pues",
                "venga", "órale", "qué tal", "adiós", "chévere", "de nada",
                "hasta luego", "porfa"],
    "portuguese": ["obrigado", "obrigada", "oi", "tchau", "beleza", "valeu",
                   "tudo bem", "saudade", "falou"],
    "french": ["merci", "bonjour", "salut", "bonsoir", "voilà", "d'accord", "bisous",
               "enchanté", "oui", "merci beaucoup", "à plus", "bon courage", "allez"],
    "german": ["hallo", "danke", "tschüss", "servus", "moin", "genau", "prost",
               "bitte", "danke schön", "alles klar", "na ja"],
    "italian": ["ciao", "grazie", "prego", "buongiorno", "allora", "dai", "magari",
                "bravo", "boh", "arrivederci", "va bene"],
    "russian": ["privet", "spasibo", "poka", "davai", "khorosho", "zdravstvuyte",
                "nichego", "konechno", "bolshoe spasibo"],
    "hebrew": ["shalom", "toda", "toda raba", "sababa", "achla", "boker tov",
               "lehitraot", "yalla"],
    "indonesian": ["terima kasih", "selamat pagi", "apa kabar", "sampai jumpa",
                   "tak apa", "sama sama"],
    "thai": ["sawasdee", "khob khun", "krub", "mai pen rai", "sabai sabai"],
    "hawaiian": ["aloha", "mahalo"],
    "swahili": ["jambo", "habari", "asante sana", "karibu", "sawa", "hakuna matata",
                "pole sana", "mambo", "poa"],
    "zulu": ["sawubona", "ngiyabonga", "yebo", "hamba kahle"],
    "turkish": ["merhaba", "teşekkürler", "tamam", "haydi", "abi", "abla",
                "günaydın", "kolay gelsin", "eyvallah"],
    "filipino": ["salamat", "kumusta", "opo", "ingat", "sige", "maraming salamat",
                 "magandang umaga"],
    "greek": ["yassou", "efharisto", "kalimera", "opa", "yamas"],
    "polish": ["cześć", "dziękuję", "dzień dobry", "siema", "na zdrowie"],
    "vietnamese": ["xin chao", "cam on", "khong sao", "tam biet"],
    "english_slang": ["hiya", "howdy", "sup", "yo", "cheers", "ta", "mate", "bruh",
                      "fam", "dude", "bro", "lol", "lmao", "omg", "welp", "yikes",
                      "oof", "meh", "nah", "yep", "yup", "thx", "np", "brb", "ngl",
                      "tbh", "aight", "innit", "ayy", "heya", "g'day", "ahoy",
                      "toodles", "laters"],
}

# The words measured as false positives before any training (see the module
# docstring of pii_adapter_data.py). Always trained on, reported on their own.
KNOWN_FAILURES = [
    "namaste", "namaskar", "shukriya", "dhanyavaad", "yaar", "bhai", "behen",
    "acha", "theek hai", "arre", "chalo", "bas", "kya", "haan", "nahi",
    "arigato", "konnichiwa", "sayonara", "ciao", "hola", "gracias", "merci",
    "salaam", "shalom", "aloha", "hiya", "howdy", "sup", "oye", "abey",
    "matlab", "waise", "phir", "bilkul", "zaroor", "shabash", "wah",
]

NEGATIVE_TEMPLATES = {
    "train": [
        "{G}, how are you doing?",
        "{G} — can you help me with this?",
        "just wanted to say {G}",
        "{G}! that worked perfectly",
        "ok {G}, let's move on to the next step",
        "he replied {G} and closed the ticket",
        "{G} for all the help",
        "{G}, quick question about the build",
        "and then she said {G} and left",
        "{G} {G}, finally it compiles",
        "lol {G} that's hilarious",
        "{G}. can you explain recursion simply?",
    ],
    "eval": [
        "{G}! could you review my essay?",
        "my friend always says {G} when we meet",
        "{G}, the tests are green now",
        "she texted {G} and a thumbs up",
        "honestly, {G}. I did not expect that",
    ],
}

# ── code-mixed negatives ─────────────────────────────────────────────────────
ADDRESS_TERMS = ["bhai", "yaar", "bhaiya", "didi", "dost", "ji", "machan", "boss",
                 "guys"]

CODEMIXED_BODIES = [
    # Hinglish
    "ye code chal nahi raha", "build fail ho gaya", "mujhe samajh nahi aaya",
    "thoda help kar do", "kya scene hai", "deploy ho gaya kya?", "server down hai",
    "ek baar check kar lo", "PR merge kar do", "saare test pass ho gaye",
    "error aa raha hai", "isko thoda simple karo", "ye wala function dekh lo",
    "laptop hang ho gaya", "net slow chal raha hai", "mast kaam kiya",
    "isme bug hai shayad", "ye kaise karte hain?", "docs padh ke batao",
    "logs mein kuch nahi dikh raha", "API response galat aa raha hai",
    "naya feature bana do", "UI thoda ajeeb lag raha hai",
    "branch pull kar lo pehle", "cache clear karke dekho",
    "mera dimaag kharab ho gaya", "ye toh kamaal ho gaya",
    # Tanglish
    "code work aagala", "romba nalla irukku", "build fail aayiduchu",
    "konjam help pannu", "idhu eppadi pannradhu?", "semma work",
    "server down aa irukku",
    # Tenglish
    "code pani cheyyatledu", "chala bagundi", "konchem help cheyyi",
    "idi ela cheyyali?", "build fail ayyindi",
    # Banglish
    "code ta cholche na", "khub bhalo hoyeche", "ektu help koro",
]

CODEMIXED_TEMPLATES = {
    "train": ["{O} {A}, {B}", "{B} {A}", "{A} {B}, {O}", "{O}, {B}"],
    "eval": ["{A}, {B} — {O}", "{O} {O}, {B}"],
}

# ── dual-use words ───────────────────────────────────────────────────────────
# (word as it appears in a name position, [sentences where it is NOT a name]).
# The name side is generated from NAME_TEMPLATES with this word as the name.
DUAL_USE: dict[str, list[str]] = {
    "Will": ["Will this work on Windows?", "I will send it over."],
    "May": ["May I ask a question about the API?", "It may fail on the first run."],
    "Hope": ["Hope this helps with the migration.", "There is still hope for this build."],
    "Grace": ["There's a grace period on the license.", "She handled it with grace."],
    "Bill": ["Bill me for the extra hours.", "The bill came out higher than expected."],
    "Mark": ["Mark the task as done.", "Put a question mark at the end."],
    "Rose": ["The rose garden needs watering.", "Prices rose again."],
    "Sunny": ["It's sunny outside, let's go for a walk.", "Sunny weather all along the coast."],
    "Faith": ["I have faith in this approach.", "They acted in good faith."],
    "Joy": ["What a joy to finally ship this.", "The demo brought a lot of joy."],
    "Frank": ["Let me be frank about the timeline.", "That was a frank conversation."],
    "Rich": ["Use rich text in the editor.", "The soil is rich in nitrogen."],
    "Iris": ["The iris scanner failed to read.", "Light enters through the iris."],
    "Amber": ["The status light turned amber.", "A fly trapped in amber."],
    "Ruby": ["Ruby on Rails needs an upgrade.", "The ruby gems install is broken."],
    "Chase": ["Chase the flaky test down.", "It was a long chase through the logs."],
    "Drew": ["She drew a diagram of the pipeline.", "He drew the short straw."],
    "Pat": ["Give the team a pat on the back.", "Pat the dough flat."],
    "Rob": ["Don't rob yourself of sleep.", "They tried to rob the bank."],
    "Max": ["Set max connections to the pool size.", "Turn the volume to max."],
    "Ivy": ["Poison ivy is all over the trail.", "The wall is covered in ivy."],
    "Lily": ["A lily pad floated past.", "She planted a lily by the door."],
    "Jasmine": ["Jasmine tests are failing in CI.", "The jasmine tea is too strong."],
    "Angel": ["We found an angel investor.", "You're an angel for fixing that."],
    "Gene": ["Gene expression data is noisy.", "A single gene can change that."],
    "Sue": ["They might sue over the patent.", "We will not sue anyone."],
    "Holly": ["The holly bush is prickly.", "Holly berries are toxic to dogs."],
    "Dawn": ["It finally dawned on me.", "The dawn of a new framework."],
    "Pearl": ["A pearl of wisdom from the docs.", "The pearl earrings were a gift."],
    "Hunter": ["The bug hunter found three issues.", "A treasure hunter's map."],
    # romanised Hindi: an ordinary word, and also a common given name
    "Sundar": ["yeh design bahut sundar hai", "kitna sundar view hai"],
    "Asha": ["mujhe asha hai ki yeh chalega", "asha mat chhodo"],
    "Prem": ["prem se bolo, gussa mat karo", "unka prem sachcha hai"],
    "Raja": ["woh apne ghar ka raja hai", "raja aur rani ki kahani"],
    "Deepak": ["mandir mein deepak jalao", "ek deepak jal raha tha"],
    "Kamal": ["talaab mein kamal khila hai", "kamal ka phool sundar hai"],
    "Aman": ["sab jagah aman aur shanti ho", "shahar mein aman hai"],
    "Suraj": ["suraj nikal aaya", "suraj bahut tez hai"],
    "Jyoti": ["diye ki jyoti jal rahi hai", "aankhon ki jyoti kam ho gayi"],
    "Kiran": ["dhoop ki kiran andar aa rahi hai", "ummeed ki ek kiran"],
    "Anand": ["bahut anand aaya", "is kaam mein anand hai"],
    "Sagar": ["sagar ka paani khara hai", "gyaan ka sagar hai woh"],
    "Shanti": ["thodi shanti rakho", "ghar mein shanti hai"],
    "Vijay": ["sach ki vijay hoti hai", "yeh hamari vijay hai"],
    "Dhruv": ["dhruv tara uttar mein hai", "dhruv pradesh bahut thanda hai"],
}

# ── names ────────────────────────────────────────────────────────────────────
POSITIVE_NAMES = [
    # the original positives (bench names removed — see the docstring)
    "Aniketh", "Sundar", "Meera", "Kavya", "Li", "Xi", "Wu", "Bo", "Jo", "Al", "Ed",
    "Aditya", "Ishaan", "Rohan", "Neha", "Vikram", "Sneha",
    # wider
    "Karthik", "Lakshmi", "Venkat", "Divya", "Harsha", "Srinivas", "Gayathri",
    "Pranav", "Tanvi", "Siddharth", "Nikhil", "Shreya", "Arnav", "Ritika", "Manoj",
    "Pallavi", "Abhishek", "Swati", "Gaurav", "Ayesha", "Imran", "Farhan", "Zoya",
    "Gurpreet", "Harpreet", "Simran", "Jaspreet", "Manpreet", "Baljit", "Ming",
    "Haruto", "Sakura", "Minji", "Jisoo", "Hyun", "Om", "Ram", "Ali", "Eva", "Ian",
    "Kai", "Mo", "Yu", "Lu", "Ola", "Uma", "Ira", "Ava", "Leo", "Zia", "Noor",
    "Kofi", "Nkechi", "Thandiwe", "Lucía", "Joaquín", "Inès", "Björn", "Agnieszka",
    "Tariq", "Yasmin", "Rania", "Mehmet", "Elif", "Bilal", "Sana", "Ritu", "Anil",
    "Sunil", "Rekha", "Geeta", "Mahesh", "Ramesh", "Suresh", "Kumar", "Vani",
    "Madhavi", "Lalitha", "Revathi", "Murali", "Balaji", "Subbu", "Chitra",
    # Round 3. Round 2 still leaked bench_scrubber's lowercase "wei", "mei",
    # "ingrid" and "kwame": short or non-English names, which in lowercase look
    # like the romanised words the adapter learned to leave alone. Names of the
    # same kinds — never those four, which bench_scrubber measures — so the
    # model learns the class rather than the benchmark.
    "Jun", "Lei", "Hao", "Yan", "Ling", "Fang", "Jie", "Xin", "Bao", "Qing", "Tao",
    "Hui", "Kofi", "Ama", "Kwesi", "Adwoa", "Chidi", "Emeka", "Zola", "Sipho",
    "Nia", "Femi", "Astrid", "Sigrid", "Lars", "Henrik", "Freya", "Anneli", "Mats",
    "Solveig", "Yusuf", "Layla", "Hamza", "Samir", "Nadia", "Rui", "Ines", "Tiago",
]

NAME_TEMPLATES = {
    "train": [
        "my name is {N}", "my name is {n}",
        "{N} sent me the report",
        "please cc {N} on that thread",
        "I spoke to {N} about the migration",
        "ask {N} to review the change",
        "this was {N}'s idea originally",
        "{G} {N}, are we still on?",
        "{G} {N} ji, kaise ho?",
        "{N} bhai ne bola tha ki build theek hai",
        "{N} ko bolo PR dekh le",
        "maine {N} se baat ki",
        "{N} ka message aaya tha",
        "ok {n}, done",
        "{n} pls check this",
        "arre yaar {N}, kya kar raha hai",
        "hi {N}! {G}",
        "{N} pushed the fix to the branch.",
        "{N} and I paired on the bug",
        "thanks {N}, that helped",
        "{N} ne PR merge kar diya",
    ],
    "eval": [
        "I'm {N}, nice to meet you",
        "{N} said the demo went well",
        "{G} {N}! long time",
        "{N} didi ne approve kar diya",
        "{n} here, can you help?",
        "forward this to {N} please",
        "{N} se baat karke batata hoon",
        "{N} is out sick, ping someone else",
    ],
}

# Lowercase names and a name said twice in one sentence. The first adapter run
# learned "lowercase = not a name" — every greeting it was taught to leave
# alone is lowercase — and bench_scrubber's "jake called me." shape went from
# 1/30 leaked to 17/30. These are the counterweight. They are deliberately NOT
# the benchmark's own sentences ("{n} called me.", "I told {N} that {N} was
# right.") so the benchmark stays a held-out measurement of the same failure.
LOWERCASE_NAME_TEMPLATES = {
    "train": [
        "{n} rang me about the invoice",
        "{n} says the build is green",
        "{n} will be late, start without them",
        "i talked to {n} about it",
        "{n} and i fixed it together",
        "{n} ne bola tha ki ho jayega",
        "{n} ko call karo",
        "{n} ka phone aaya tha",
        "{n} bhi aa raha hai",
        "tell {n} i said hi",
        "{n} and {m} are both coming",
        "{n} aur {m} aa rahe hain",
        "{N} said {N} would handle the deploy",
        "{n} asked whether {n}'s laptop got fixed",
        "{G} {n}, {n} here again",
        "ping {n}, {n} knows the password reset flow",
        # English chat lines, lowercase, the name first — the shape that leaked.
        "{n} texted me just now",
        "{n} emailed me the slides.",
        "{n} replied to the thread.",
        "{n} messaged me. {n} is stuck on the build.",
        "{n} rang back. then {n} sent the file.",
        "{n} left a voicemail",
    ],
    "eval": [
        "{n} is on leave",
        "{n} sent a voice note",
        "{n} se pooch ke batao",
        "{n} thinks {n} can finish it",
        "{n} and {m} reviewed it",
    ],
}

# ── romanised PII ────────────────────────────────────────────────────────────
CITIES = ["Pune", "Chennai", "Hyderabad", "Bengaluru", "Kolkata", "Jaipur",
          "Lucknow", "Indore", "Kochi", "Nagpur", "Mysuru", "Vijayawada", "Surat",
          "Bhopal", "Patna", "Coimbatore", "Madurai", "Visakhapatnam", "Ranchi",
          "Dehradun", "Guwahati", "Amritsar", "Ludhiana", "Nashik", "Mangaluru",
          "Thiruvananthapuram", "Warangal", "Tirupati", "Udaipur", "Varanasi"]

PII_TEMPLATES = {
    "train": [
        "mera number {P} hai",
        "{P} pe call karo",
        "isko {P} pe whatsapp kar do",
        "mail {E} pe bhej do",
        "mera email {E} hai, wahan bhejna",
        "main {C} mein rehta hoon",
        "{N} ka number {P} hai",
        "{N} {C} se hai",
        "naan {C}la irukken",
        "nenu {C}lo unnanu",
        "{N} ka mail id {E} hai",
    ],
    "eval": [
        "mujhe {P} pe message karo",
        "{E} pe details bhej dena",
        "hum log {C} shift ho rahe hain",
        "{N} ka email {E} hai",
        "{C} wale office mein {N} se milo",
    ],
}

EMAIL_DOMAINS = ["example.com", "example.org", "example.net", "mail.example.com"]


# ── construction ─────────────────────────────────────────────────────────────

_PLACEHOLDER = re.compile(r"(\{[A-Za-z]\})")


def fill(template: str, values: dict[str, tuple[str, str | None]]) -> tuple[str, list[dict]]:
    """Build the sentence piece by piece so every span is exact by construction.

    `values` maps "{N}" -> (text, label or None). Never `text.index(value)` —
    "Al" is inside "Also", and the first occurrence is not always the one meant.
    """
    text, spans = "", []
    for part in _PLACEHOLDER.split(template):
        if part in values:
            value, label = values[part]
            if label:
                spans.append({"start": len(text), "end": len(text) + len(value),
                              "label": label})
            text += value
        else:
            text += part
    return text, spans


def _excluded_by_bench() -> tuple[set[str], set[str]]:
    """Names and dual-use words bench_scrubber.py measures — never trained on."""
    import bench_scrubber as bench
    names = {n.casefold() for n in bench.FIRST_NAMES + bench.LAST_NAMES}
    corpus = " ".join(bench.CLEAN_SNIPPETS + [t for t, _, _ in bench.V1_CORPUS])
    words = {w.casefold() for w in re.findall(r"[A-Za-z]+", corpus)}
    for _, must_redact, _ in bench.V1_CORPUS:
        for item in must_redact:
            names |= {w.casefold() for w in re.findall(r"[A-Za-z]+", item)}
    return names, words


def greeting_split() -> dict[str, list[tuple[str, str]]]:
    """{"train": [(word, lang)], "eval": [(word, group)]} — see the docstring."""
    langs_of: dict[str, set[str]] = {}
    for lang, words in GREETINGS.items():
        for word in words:
            langs_of.setdefault(word, set()).add(lang)
    known = {w.casefold() for w in KNOWN_FAILURES}
    missing = known - {w.casefold() for w in langs_of}
    assert not missing, f"known failures absent from GREETINGS: {sorted(missing)}"
    out: dict[str, list[tuple[str, str]]] = {"train": [], "eval": []}
    for word, langs in langs_of.items():
        if word.casefold() in known:
            out["train"].append((word, "known_failure"))
            out["eval"].append((word, "known_failure"))
        elif langs <= HELD_OUT_LANGUAGES:
            out["eval"].append((word, "unseen_language"))
        elif _hash_bucket(word) == "eval":
            out["eval"].append((word, "unseen_word"))
        else:
            out["train"].append((word, "seen"))
    return out


def _cap_first(text: str) -> str:
    return text[:1].upper() + text[1:]


def _phone(rng: random.Random) -> str:
    digits = str(rng.randint(6, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(9))
    shape = rng.randrange(4)
    if shape == 0:
        return f"{digits[:5]} {digits[5:]}"
    if shape == 1:
        return f"+91 {digits[:5]} {digits[5:]}"
    if shape == 2:
        return f"+91-{digits}"
    return digits


def _email(rng: random.Random, name: str) -> str:
    local = name.casefold().encode("ascii", "ignore").decode() or "user"
    style = rng.randrange(3)
    if style == 0:
        local = f"{local}{rng.randint(1, 99)}"
    elif style == 1:
        local = f"{local}.{rng.choice(['dev', 'work', 'k', 's', 'r'])}"
    return f"{local}@{rng.choice(EMAIL_DOMAINS)}"


def build(split: str, rng: random.Random) -> list[dict]:
    """Every edge-case row for `split` ("train" or "eval")."""
    assert split in ("train", "eval")
    bench_names, bench_words = _excluded_by_bench()
    greet = greeting_split()[split]
    # Greetings used INSIDE name sentences come from the same split, so an eval
    # name sentence never leans on a trained greeting being recognised.
    greet_words = [w for w, _ in greet]
    rows: list[dict] = []

    def add(text: str, spans: list[dict], kind: str, group: str, target: str) -> None:
        rows.append({"text": text, "spans": spans, "kind": kind, "group": group,
                     "target": target})

    # 1. multilingual negatives
    templates = NEGATIVE_TEMPLATES[split]
    per_word = 4 if split == "train" else 3
    for word, group in greet:
        for template in rng.sample(templates, k=min(per_word, len(templates))):
            text, _ = fill(template, {"{G}": (word, None)})
            if template.startswith("{G}") and rng.random() < 0.5:
                text = _cap_first(text)
            add(text, [], "multilingual_negative", group, word)

    # 2. code-mixed negatives (no PII anywhere in the line)
    bodies = [b for b in CODEMIXED_BODIES if _hash_bucket(b) == split]
    n_lines = 260 if split == "train" else 80
    for _ in range(n_lines):
        template = rng.choice(CODEMIXED_TEMPLATES[split])
        text, _ = fill(template, {"{O}": (rng.choice(greet_words), None),
                                  "{A}": (rng.choice(ADDRESS_TERMS), None),
                                  "{B}": (rng.choice(bodies), None)})
        add(text, [], "codemixed_negative", "codemixed", "")

    # 3. dual-use words, both sides
    for word, word_sentences in DUAL_USE.items():
        folded = word.casefold()
        in_bench = folded in bench_words or folded in bench_names
        word_split = "eval" if in_bench else _hash_bucket(word)
        if word_split != split:
            continue
        group = "bench_word" if in_bench else "unseen_word"
        for sentence in word_sentences:
            add(sentence, [], "dual_use_word", group, word)
        # Capitalised name positions only: "will pls check this" is a verb as
        # often as it is a person, and labelling it a name would be a lie.
        capitalised = [t for t in NAME_TEMPLATES[split] if "{n}" not in t]
        for template in rng.sample(capitalised, k=3):
            text, spans = fill(template, {"{N}": (word, "FIRSTNAME"),
                                          "{n}": (word.casefold(), "FIRSTNAME"),
                                          "{G}": (rng.choice(greet_words), None)})
            add(text, spans, "dual_use_name", group, word)

    # 4. names
    names = [n for n in POSITIVE_NAMES
             if n.casefold() not in bench_names and n not in DUAL_USE
             and _hash_bucket(n) == split]
    per_name = 6 if split == "train" else 4
    per_name_lower = 4 if split == "train" else 2
    for name in names:
        group = "short_name" if len(name) <= 3 else "name"
        other = rng.choice([n for n in names if n != name])
        values = {"{N}": (name, "FIRSTNAME"), "{n}": (name.casefold(), "FIRSTNAME"),
                  "{m}": (other.casefold(), "FIRSTNAME"),
                  "{G}": (rng.choice(greet_words), None)}
        for template in rng.sample(NAME_TEMPLATES[split], k=per_name):
            # A third of the capitalised sentences are typed in lowercase,
            # because that is how people type names in chat.
            if "{N}" in template and rng.random() < 0.33:
                template = template.replace("{N}", "{n}")
            text, spans = fill(template, values)
            add(text, spans, "name_positive", group, name)
        for template in rng.sample(LOWERCASE_NAME_TEMPLATES[split], k=per_name_lower):
            text, spans = fill(template, values)
            add(text, spans, "name_positive", "lowercase_name", name)

    # 5. romanised PII
    cities = [c for c in CITIES if _hash_bucket(c) == split]
    n_pii = 300 if split == "train" else 90
    for _ in range(n_pii):
        template = rng.choice(PII_TEMPLATES[split])
        name = rng.choice(names)
        values = {"{N}": (name, "FIRSTNAME"), "{P}": (_phone(rng), "PHONENUMBER"),
                  "{E}": (_email(rng, name), "EMAIL"), "{C}": (rng.choice(cities), "CITY")}
        text, spans = fill(template, values)
        add(text, spans, "romanised_pii", "romanised_pii", "")

    return rows


if __name__ == "__main__":
    from collections import Counter
    for split in ("train", "eval"):
        built = build(split, random.Random(17))
        print(split, len(built))
        for (kind, group), n in sorted(Counter((r["kind"], r["group"]) for r in built).items()):
            print(f"   {kind:<24}{group:<18}{n}")
