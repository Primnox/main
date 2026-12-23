"""Rewrite backend/primnox2/privacy/indian_names.json: Indian names and towns, by their exact spelling.

    pip install Faker wordfreq english-words && python scripts/indian_names.py FOLDER

Those in Latin letters are Faker's (MIT licence). Those in Indian scripts come from Naamapadam, news sentences with the
people in them marked (CC0; 360 MB, kept in FOLDER), with Faker's hi_IN, mr_IN, gu_IN, bn_BD and ta_IN. A name that is a word as
well is left out, by how common it is in its language: पूजा is worship and विकास is progress, and a sentence
about either would be full of holes. So are gods and a few people everybody means when they say the name.

Matching by sound, so that one list serves every script, was tried first (2026-12-23) and took करना, काफी
and दिया for Karan, Kafi and Diya: 761 of the 8,000 commonest Hindi words sounded like a name.
"""
import importlib.util
import json
import re
import sys
import unicodedata
import urllib.request
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
OUT = BACKEND / "primnox2" / "privacy" / "indian_names.json"
_spec = importlib.util.spec_from_file_location("indian_names_reader", OUT.with_suffix(".py"))    # by its file: the package wants all of Primnox
_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_reader)

# Common words of their language that are, all the same, somebody's name nearly always.
STILL_NAMES = set("""
    सिंह राहुल कुमार यादव शर्मा अमित कपूर राव चौधरी पटेल संजय अनिल राजीव वर्मा मोहन चौहान तिवारी मिश्रा सचिन मुकेश कपिल गुप्ता जोशी
    सिन्हा अरुण गोपाल रोहित श्याम दीपक रवि सुनील मेहता राजेश संदीप सुभाष अभिषेक सुरेश राकेश मीरा बनर्जी चक्रवर्ती रॉय सतीश आदित्य
    विक्रम गोयल नेहा अर्चना झा सिद्धार्थ दिलीप राजेन्द्र शुक्ला संजीव सुधीर अरविन्द प्रदीप द्विवेदी सक्सेना श्रीवास्तव सुशील जगदीश प्रिया
    दिनेश रेड्डी अनुष्का चतुर्वेदी प्रमोद राजन समीर घोष पंकज पवार ऐश्वर्या पाण्डेय हरीश रिया सैनी दामोदर प्रियंका
    চৌধুরী কুমার উদ্দিন সিং আবদুল্লাহ ঘোষ অভিষেক ইউসুফ ইকবাল মজুমদার আক্তার রাসেল দত্ত রাহুল লিটন তামিম বসু হোসাইন সাহা অজয়
    রহিম রাজু প্রদীপ সিনহা আয়েশা খাতুন রায়হান আলিয়া সুলতানা চট্টোপাধ্যায় সজীব শাহজাহান মন্ডল প্রিয়াঙ্কা
    சசிகலா ரவி நயன்தாரா கண்ணன் ராமசாமி ஐஸ்வர்யா ராஜீவ் கணேஷ் ரமேஷ் ஸ்ரீதேவி ராஜேஷ் நடராஜன் உமா பவானி சஞ்சய் ராதிகா நந்தினி ரம்யா
    ராகவன் சத்யா மணிவண்ணன்
    Agarwal Ahluwalia Amrita Arjun Bhandari Goel Harish Jagat Joshi Kapur Khatri Kulkarni Mitra Patel Reddy Rishi Rohan Sarkar
    Singh Shah Varsha Thakur Vedika Shanker Dayal Naik Prabhu Kumar Sharma Anita Gupta Ravi Rao Kapoor
""".split())
NOBODY = set("""
    Krishna Rama Lakshmi Laxmi Radha Ganesh Ganesha Shiva Vishnu Devi Durga Parvati Saraswati Hari Hanuman Indra Brahma Sita Chandra Veda
    Gandhi Modi Nehru Ambedkar Lanka Nazareth Mahal Nagar Tata Azad Maharaj Pandit Walla Ati Oni Kata Tak Kar Som Sem Sama Osha Gaba Garde
    Mann Pai Dara Kari Lala Lila Bala Lal Nath Jai Avi Ira Sami Rai Kant Suri Puri Jain Mahajan Aryan Arya Max Dani Dora Kara
    Kota Muni Bains Deo Bir Laban Nagy Panini Faris Rau Dua Samar Swamy Sani Dass Sagar Amara Nanda Neel Isha Nikita Anya Grover Issac
    गांधी मोदी नेहरू राम कृष्ण शिव विष्णु गणेश लक्ष्मी सरस्वती दुर्गा पार्वती राधा सीता हनुमान इंद्र ब्रह्मा
""".split())
TOWNS_TOO = "Vizag Trivandrum Calicut Cochin Pondicherry Baroda Mangalore Mysore Trichy Banaras Prayagraj Tirupati Warangal Vijayawada Hubli".split()
STILL_TOWNS = set("Bidar Satara Sikar Thane Delhi Mumbai Chennai Kolkata Bangalore Hyderabad Pune Jaipur Lucknow Kanpur Nagpur Goa".split())
NOT_TOWNS = set("Bally Erode Guna Mango Mau Pali Anand Sagar Kota Salem Una Sultan Amar Nagar Mira Sharif Navi Port Blair Raj".split()) | set(
    "कोटा आनंद सागर बाली पाली अन्तर्गत करना नगर हवेली மாவட்டம்".split())


# Naamapadam (AI4Bharat, CC0): six million sentences of news in eleven Indian languages with the people in them marked.
NAAMA = "https://huggingface.co/datasets/ai4bharat/naamapadam/resolve/9d4f21ac57d11ed4f9ea64854fdc9f5618e61acc/data"
BLOCK = {"hi": 0x900, "mr": 0x900, "bn": 0x980, "as": 0x980, "pa": 0xA00, "gu": 0xA80, "or": 0xB00, "ta": 0xB80, "te": 0xC00, "kn": 0xC80, "ml": 0xD00}
# A word is a name where at least this share of its uses is one, in five sentences or more. Chosen on the dataset's own
# tuning part: a lower share finds 4 in a hundred more and hides a third more ordinary words.
A_NAME, OFTEN = 0.8, 5
# And a word that isn't, a name where a name follows it: विकास is progress, and विकास यादव somebody.
BEFORE_A_NAME = 0.7
# Gods, prophets and people whose name alone means them, by how it sounds in any script.
MEANS_ONE = """modi modhi gandi gandhi neru nehru ambedkar kohli koli kohali doni dhoni tendulkar tendolkar tramp tranp obama putin baidan bidan
    klintan klinton hitlar hitler stalin lenin mandela kejrival kejriwal kejarival jayalalita jayalalitaa karunanidhi tyakre takre thakre
    jesu yesu yeshu yisu isu ishu isa krist khrist kristu christu allah alla allaha allahu yehova yahova yehovah jehova ishwar ishvar ishvara isvar
    parameshwar parameshvar parmeshvar budda budh ravan ravana sita hanuman bishma draupadi karna shiva shiv vishnu brahma krishna krishn krushna
    ram rama radha lakshmi saraswati durga parvati ganesha ganapati ganpati indra devi dev deva bhagavan bhagvan narayana ainstain ainstin nyutan
    nyuton shekspiar darvin mesi messi ronaldo neymar federar nadal jokovich vivekanand vivekananda tagor netanyahu mask jakarbarg zukerberg gets
    makron merkel mose mosha moshe musa shaitan saitan satan daivam deivam devan kadavul prabhu yohan paul paulu pol pavul daud davud yakob yakobu
    abraham abrahamu noah ishmael paigambar nabi""".split()
MR = {"sri", "hajrat", "hajarat", "hajarata", "mahatma"}      # said before a name, and no part of it
TITLES = set("श्रीमती सुश्री डॉक्टर शेख শ্রীমতী ডাঃ શ્રીમતી ਸ਼੍ਰੀਮਤੀ ਡਾਕਟਰ திருமதி டாக்டர் శ్రీమతి డాక్టర్ ಶ್ರೀಮತಿ ಡಾಕ್ಟರ್ ശ്രീമതി ഡോക്ടർ".split())
_VOWEL = {"A": "a", "AA": "a", "I": "i", "II": "i", "U": "u", "UU": "u", "E": "e", "EE": "e", "AI": "ai", "O": "o", "OO": "o", "AU": "au",
          "CANDRA E": "e", "CANDRA O": "o", "SHORT E": "e", "SHORT O": "o", "VOCALIC R": "ri"}
_LETTER = {"LLLA": "l", "NNNA": "n", "RRA": "r", "NYA": "n", "NGA": "n", "CA": "ch", "CHA": "ch"}


def sound(word: str) -> str:
    """How a word sounds, roughly: Unicode names the letters of every Indian script alike ("TELUGU LETTER KA")."""
    out: list[str] = []
    for name in (unicodedata.name(ch, "") for ch in word):
        if name.startswith("LATIN SMALL"):
            out.append(name[-1].lower())
        elif " LETTER " in name and "CHILLU" not in name:
            letter = name.split(" LETTER ", 1)[1]
            out += [_VOWEL[letter]] if letter in _VOWEL else [_LETTER.get(letter, letter[:-1].lower()), "a"]
        elif " VOWEL SIGN " in name or name.endswith("VIRAMA"):
            if out and out[-1] == "a":
                out.pop()
            out.append(_VOWEL.get(name.rpartition(" VOWEL SIGN ")[2], ""))
        elif "CHILLU" in name:
            out.append(name.rpartition(" ")[2][0].lower())
        elif any(dot in name for dot in ("CANDRABINDU", "ANUSVARA", "BINDI", "TIPPI")):
            out.append("n")
    said = "".join(out)
    for pattern, same in (("aa+", "a"), ("ee+|ii+", "i"), ("oo+", "u"), ("ya$", "y"), ("sh|ss|s", "s"), ("ch", "c"), ("([kgjtdb])h", r"\1"), ("ph", "f"),
                          ("w", "v"), ("z", "j"), ("y", "i"), (r"(.)\1+", r"\1")):
        said = re.sub(pattern, same, said)
    return said


def read_news(lang: str, folder: Path) -> tuple[Counter, Counter, Counter]:
    """How often each word names a person, how often it is said at all, and the full names."""
    file = folder / f"{lang}.zip"
    if not file.exists():
        with urllib.request.urlopen(f"{NAAMA}/{lang}_IndicNER_v1.0.zip", timeout=300) as r:
            file.write_bytes(r.read())
    person, said, whole = Counter(), Counter(), Counter()
    with zipfile.ZipFile(file).open(f"{lang}_train.json") as lines:
        for line in lines:
            row = json.loads(line)
            now: list[str] = []
            for word, tag in [*zip(row["words"] or (), row["ner"] or ()), ("", "O")]:
                said[word] += 1
                person[word] += tag.endswith("PER")
                if tag == "I-PER" and now:
                    now.append(word)
                    continue
                if len(now) > 1:
                    whole[" ".join(now)] += 1
                now = [word] if tag == "B-PER" else []
    return person, said, whole


def before_names(lang: str, folder: Path, names: set[str]) -> tuple[Counter, Counter]:
    """How often each word stands before a name, and how often it is part of it."""
    before, part = Counter(), Counter()
    with zipfile.ZipFile(folder / f"{lang}.zip").open(f"{lang}_train.json") as lines:
        for line in lines:
            row = json.loads(line)
            words, tags = row["words"] or (), row["ner"] or ()
            for word, tag, after in zip(words, tags, words[1:]):
                if after in names:
                    before[word] += 1
                    part[word] += tag.endswith("PER")
    return before, part


def from_the_news(folder: Path, listed: set[str]) -> dict[str, set[str]]:
    """Everything the news can tell, `listed` being the names another list already has."""
    with ProcessPoolExecutor(4) as pool:
        out = _from_the_news(listed, dict(zip(BLOCK, pool.map(read_news, BLOCK, [folder] * len(BLOCK)))))
        by_block = {b: {n for n in out["names"] if ord(n[0]) & ~0x7F == b} for b in set(BLOCK.values())}
        counts = dict(zip(BLOCK, pool.map(before_names, BLOCK, [folder] * len(BLOCK), [by_block[BLOCK[lang]] for lang in BLOCK])))
    for block in by_block:
        before, part = (sum((counts[lang][i] for lang in BLOCK if BLOCK[lang] == block), Counter()) for i in range(2))
        own = re.compile(f"[{chr(block)}-{chr(block + 0x7F)}\u200c\u200d]{{3,}}")
        out["words"] |= {w for w, times in before.items() if times >= OFTEN and part[w] >= BEFORE_A_NAME * times and own.fullmatch(w)}
        out["not_words"] |= {w for w, times in before.items() if times >= OFTEN and part[w] < 0.4 * times}
    out["words"] -= out["names"] | out["one"] | TITLES | {w for w in out["words"] if sound(w) in MR}
    return out


def _from_the_news(listed: set[str], read: dict) -> dict[str, set[str]]:
    means_one = {sound(n) for n in MEANS_ONE}
    out: dict[str, set[str]] = {k: set() for k in ("names", "words", "not_words", "one", "people", "not_stuck", "plain")}
    for block in sorted(set(BLOCK.values())):
        person, said, whole = (sum((read[lang][i] for lang in BLOCK if BLOCK[lang] == block), Counter()) for i in range(3))
        own = re.compile(f"[{chr(block)}-{chr(block + 0x7F)}\u200c\u200d]{{3,}}")
        names, one = set(), set()
        for word, times in person.items():
            if times < OFTEN or not own.fullmatch(word):
                continue
            if sound(word) in MR:
                out["not_words"].add(word)
            elif sound(word) in means_one or sound(word).rstrip("a") in means_one:
                if times >= 0.2 * said[word]:         # நேற்று sounds like Nehru, and is yesterday
                    one.add(word)
            elif times >= A_NAME * said[word]:
                names.add(word)
        # A listed name the news has only as a word (உத்தர், and உத்தரவை is an order) is one.
        names |= {n for n in listed - one if own.fullmatch(n) and (said[n] < OFTEN or person[n] >= 0.3 * said[n])}
        # The reader takes endings off by itself, so no name is needed with each of them.
        one |= {w for w in names if _reader.stem_of(w, one)}
        names -= one
        names -= {w for w in names if _reader.stem_of(w, names)}
        out["not_stuck"] |= {w for w, times in said.items() if times >= OFTEN and person[w] < 0.2 * times and own.fullmatch(w) and _reader.stem_of(w, names)}
        # In the news all the time, and most of what is said of the surname is said of them: Virat Kohli is one man,
        # Satish Kumar is thousands.
        with_last = Counter()
        for full, times in whole.items():
            with_last[full.split(" ")[-1]] += times
        for full, times in whole.items():
            parts = full.split(" ")
            if times >= 60 and len(parts) <= 3 and all(own.fullmatch(p) for p in parts) and times >= 0.25 * with_last[parts[-1]]:
                out["people"].add(full)
        out["people"] -= {full for full in out["people"] for end in [_reader.stem_of(full.split(" ")[-1], names | one)]
                          if end and " ".join([*full.split(" ")[:-1], end]) in out["people"]}
        # What stands after "Mrs." may be "and".
        out["plain"] |= {w for w, _ in said.most_common(900) if own.fullmatch(w) and person[w] < 0.1 * said[w]}
        out["names"] |= names
        out["one"] |= one
    return out


def main() -> None:
    import wordfreq
    from english_words import get_english_words_set
    from faker.providers import address, person  # noqa: F401 - says plainly what is missing

    english = get_english_words_set(["web2", "gcide"], lower=False)
    # Buch is a book, and a German sentence has it with a capital; Surat is a letter in Indonesian.
    elsewhere = {w for lang in ("de", "es", "fr", "it", "pt", "id", "fi", "tr", "nl", "pl", "sv", "ms", "ro", "cs", "da", "nb", "hu", "fil")
                 for w in wordfreq.top_n_list(lang, 10_000)}
    common = {lang: set(wordfreq.top_n_list(lang, 20_000)) for lang in ("hi", "bn", "ta")}

    def of(kind: str, locale: str, *starts: str) -> set[str]:
        module = __import__(f"faker.providers.{kind}.{locale}", fromlist=["Provider"])
        out: set[str] = set()
        for name, value in vars(module.Provider).items():
            if name.startswith(starts) and isinstance(value, (tuple, list, dict)):
                out |= {part for whole in value for part in re.split(r"[\s-]+", whole) if len(part) > 1}
        return out

    people = ("first_names", "last_names")
    everyone = {n for locale in ("hi_IN", "mr_IN", "bn_BD", "ta_IN", "gu_IN") for n in of("person", locale, *people)}
    latin = {n for n in of("person", "en_IN", *people)
             if len(n) > 2 and n not in NOBODY and (n in STILL_NAMES or (n.lower() not in english and n.lower() not in elsewhere
                                                                          and wordfreq.zipf_frequency(n.lower(), "en") < 3.35))}
    native: set[str] = set()
    for locale, lang in (("hi_IN", "hi"), ("mr_IN", "hi"), ("bn_BD", "bn"), ("ta_IN", "ta"), ("gu_IN", "hi")):
        for n in of("person", locale, *people):
            # Gujarati has no list of its own; letter for letter it is read as Hindi.
            read = "".join(chr(ord(c) - 0x180) if "\u0a80" <= c <= "\u0aff" else c for c in n)
            if len(n) > 2 and n not in NOBODY and read not in NOBODY and (n in STILL_NAMES or read not in common[lang]):
                native.add(n)
    news = from_the_news(Path(sys.argv[1]), native)
    native = news["names"]
    towns = {t for t in of("address", "en_IN", "cities") if len(t) > 3} - NOT_TOWNS - latin | set(TOWNS_TOO)
    towns |= {t for locale in ("hi_IN", "mr_IN", "ta_IN") for t in of("address", locale, "cities") if len(t) > 2} - NOT_TOWNS
    towns = {t for t in towns if t in STILL_TOWNS or t.lower() not in english | elsewhere}
    # Names that are words too: only where a surname follows.
    words = ({n for n in everyone - native - NOBODY if len(n) > 2} - news["not_words"] | news["words"]) - native - news["one"]
    # Alka and "ne" make alkane.
    spoken = {w.lower() for w in english} | elsewhere | set(wordfreq.top_n_list("en", 100_000))
    not_stuck = news["not_stuck"] | {n + e for n in latin for e in _reader.ENDINGS if (n + e).lower() in spoken}
    lists = {"names": latin | native, "towns": towns - native, "words": words, "one": news["one"], "not_stuck": not_stuck - native, "people": news["people"], "plain": news["plain"]}
    # A string each, split by the reader: as lists of strings it was half as big again.
    OUT.write_text(json.dumps({k: ("|" if k == "people" else " ").join(sorted(v)) for k, v in lists.items()}, ensure_ascii=False, indent=0) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"{len(latin)} names in Latin letters, {len(native)} in Indian scripts, {len(towns)} towns -> {OUT.name}")


if __name__ == "__main__":
    sys.exit(main())
