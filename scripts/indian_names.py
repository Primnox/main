"""Rewrite backend/primnox2/privacy/indian_names.json: Indian names and towns, by their exact spelling.

    pip install Faker wordfreq english-words && python scripts/indian_names.py

The names are Faker's (MIT licence): en_IN, hi_IN, mr_IN, gu_IN, bn_BD and ta_IN. A name that is a word as
well is left out, by how common it is in its language: पूजा is worship and विकास is progress, and a sentence
about either would be full of holes. So are gods and a few people everybody means when they say the name.

Matching by sound, so that one list serves every script, was tried first (2026-12-23) and took करना, काफी
and दिया for Karan, Kafi and Diya: 761 of the 8,000 commonest Hindi words sounded like a name.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
OUT = BACKEND / "primnox2" / "privacy" / "indian_names.json"
_spec = importlib.util.spec_from_file_location("indian_names_reader", OUT.with_suffix(".py"))    # by its file: the package wants all of Primnox
_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_reader)
ENDINGS = _reader.ENDINGS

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
    towns = {t for t in of("address", "en_IN", "cities") if len(t) > 3} - NOT_TOWNS - latin | set(TOWNS_TOO)
    towns |= {t for locale in ("hi_IN", "mr_IN", "ta_IN") for t in of("address", locale, "cities") if len(t) > 2} - NOT_TOWNS
    towns = {t for t in towns if t in STILL_TOWNS or t.lower() not in english | elsewhere}
    # Names that are words too: only where a surname follows.
    words = {n for n in everyone - native - NOBODY if len(n) > 2}
    # Alka and "ne" make alkane.
    spoken = {w.lower() for w in english} | elsewhere | set(wordfreq.top_n_list("en", 100_000))
    not_stuck = {n + e for n in latin for e in ENDINGS if (n + e).lower() in spoken}
    OUT.write_text(json.dumps({"names": sorted(latin | native), "towns": sorted(towns - native), "words": sorted(words),
                               "not_stuck": sorted(not_stuck)},
                              ensure_ascii=False, indent=0) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"{len(latin)} names in Latin letters, {len(native)} in Indian scripts, {len(towns)} towns -> {OUT.name}")


if __name__ == "__main__":
    sys.exit(main())
