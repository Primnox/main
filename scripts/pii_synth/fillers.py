"""Values for the template slots, in the shapes each locale writes them.

Every function takes a random.Random and a language code and returns a list
of (text, label) pieces: label None for glue between parts (the space inside
a full name), so a slot like FULLNAME becomes two spans with exact offsets.

Names and places come from Faker's locales where Faker has them, from
transliteration of Faker's Hindi names into the scripts it lacks (Telugu,
Malayalam, Gurmukhi), and from the romanised lists below for the code-mixed
registers. Numbers and IDs are generated to the real formats (Indian mobile
prefixes, PAN's letter pattern, IFSC's fifth-character zero, Aadhaar's
four-four-four grouping, valid Luhn card numbers), because a model that learned
"ten random digits" would not learn what a phone number looks like.

LABELS are the PII model's own ai4privacy set. Slots with no label of their
own take the nearest: AADHAAR, PAN and PASSPORT are national IDs (SSN), UPI is
a payment handle (USERNAME), IFSC is a bank code (BIC), OTP is a PIN, an API
key is a PASSWORD, GPS is NEARBYGPSCOORDINATE.
"""
from __future__ import annotations

import functools
import random
import string

from faker import Faker

SLOT_LABEL = {
    "FIRSTNAME": "FIRSTNAME", "LASTNAME": "LASTNAME", "MIDDLENAME": "MIDDLENAME",
    "PREFIX": "PREFIX", "PHONENUMBER": "PHONENUMBER", "EMAIL": "EMAIL",
    "USERNAME": "USERNAME", "PASSWORD": "PASSWORD", "PIN": "PIN", "OTP": "PIN",
    "CITY": "CITY", "STATE": "STATE", "STREET": "STREET",
    "BUILDINGNUMBER": "BUILDINGNUMBER", "ZIPCODE": "ZIPCODE",
    "SECONDARYADDRESS": "SECONDARYADDRESS", "DATE": "DATE", "DOB": "DOB",
    "AGE": "AGE", "TIME": "TIME", "AADHAAR": "SSN", "PAN": "SSN", "SSN": "SSN",
    "PASSPORT": "SSN", "UPI": "USERNAME", "IFSC": "BIC",
    "ACCOUNTNUMBER": "ACCOUNTNUMBER", "IBAN": "IBAN",
    "CREDITCARDNUMBER": "CREDITCARDNUMBER", "CREDITCARDCVV": "CREDITCARDCVV",
    "AMOUNT": "AMOUNT", "IPV4": "IPV4", "IPV6": "IPV6", "MAC": "MAC", "URL": "URL",
    "VEHICLEVRM": "VEHICLEVRM", "COMPANYNAME": "COMPANYNAME", "JOBTITLE": "JOBTITLE",
    "GPS": "NEARBYGPSCOORDINATE", "APIKEY": "PASSWORD",
    "LAT": "NEARBYGPSCOORDINATE", "LONG": "NEARBYGPSCOORDINATE", "CARDEXP": "DATE",
    "DL": "SSN", "VOTERID": "SSN", "RATIONCARD": "SSN", "UAN": "ACCOUNTNUMBER",
    "IMEI": "PHONEIMEI", "LOCALITY": "CITY", "SOCIETY": "STREET", "DUALNAME": "FIRSTNAME",
    "ROADNO": "STREET", "QUARTER": "SECONDARYADDRESS",
}

# Language code -> Faker locales for names and places.
FAKER = {
    "en": ["en_US", "en_GB", "en_AU", "en_CA", "en_IE", "en_NZ", "en_NG", "en_KE"],
    "en-IN": ["en_IN"], "hi-Latn": ["en_IN"], "te-Latn": ["en_IN"], "ta-Latn": ["en_IN"],
    "bn-Latn": ["en_IN"], "hi": ["hi_IN"], "mr": ["mr_IN"], "ta": ["ta_IN"],
    "bn": ["bn_BD"], "gu": ["gu_IN"], "te": ["hi_IN"], "ml": ["hi_IN"], "pa": ["hi_IN"],
    "ur": ["ar_SA", "ar_PS", "ar_DZ"], "ar": ["ar_SA", "ar_PS", "ar_DZ"], "fa": ["fa_IR"],
    "he": ["he_IL"], "ru": ["ru_RU"], "uk": ["uk_UA"], "de": ["de_DE", "de_AT", "de_CH"],
    "fr": ["fr_FR", "fr_BE", "fr_CA"], "es": ["es_ES", "es_MX", "es_AR", "es_CO"],
    "pt": ["pt_BR", "pt_PT"], "it": ["it_IT"], "nl": ["nl_NL", "nl_BE"], "sv": ["sv_SE"],
    "cs": ["cs_CZ"], "ro": ["ro_RO"], "id": ["id_ID"], "th": ["th_TH"],
    "zh": ["zh_CN", "zh_TW"], "ja": ["ja_JP"],
}
INDIAN = {"en-IN", "hi-Latn", "te-Latn", "ta-Latn", "bn-Latn", "hi", "mr", "ta", "bn",
          "gu", "te", "ml", "pa"}
ROMAN_INDIAN = {"en-IN", "hi-Latn", "te-Latn", "ta-Latn", "bn-Latn"}
# Faker's city for these locales is an en_US template with local words
# ("Lake ليمtown"): use the place list below instead.
_BAD_CITY = {"gu_IN", "ar_SA", "ar_PS"}

# Romanised names for the code-mixed registers, beyond en_IN's (which leans
# North Indian). build.py drops any row that uses a name from the red team or
# the held-out eval, so overlap here costs a row, not a measurement.
ROMAN_FIRST = {
    "te-Latn": "Srikanth Venkatesh Lakshmi Sravani Harika Pavani Chaitanya Sai Teja Bhargav Vamsi "
               "Saketh Haritha Mounika Sindhu Ravindra Naveen Sreeja Pranay Tejaswini Yaswanth "
               "Keerthana Ramya Gopichand Anvesh Sahithi Vineela Manohar Bhavya Nagarjuna Sirisha "
               "Durga Prasanna Hemanth Likhitha Rohith Kalyan Swetha Mahesh Akhila Lokesh".split(),
    "ta-Latn": "Karthik Senthil Murugan Kavya Divya Arun Saravanan Lavanya Bharath Gokul "
               "Janani Vignesh Nandhini Prabhu Keerthi Selvi Dinesh Ilakkiya Manikandan Pavithra "
               "Sathish Revathi Hari Yamini Ezhil Thamizh Mathi Anbu Kumaran Malar Vasanth Indhu".split(),
    "bn-Latn": "Sourav Debjani Arnab Moumita Subhojit Rituparna Anirban Payel Tanmoy Sreemoyee "
               "Indranil Paromita Sayan Tithi Abhijit Mitali Shubhankar Sudipta Riya Kaushik".split(),
    "hi-Latn": "Ankit Pooja Rohit Neha Vikas Shalini Saurabh Kavita Manish Ritu Gaurav Sonam "
               "Abhishek Preeti Nitin Jyoti Deepak Komal Amit Swati Harsh Nidhi Tarun Megha".split(),
}
ROMAN_LAST = {
    "te-Latn": "Reddy Naidu Rao Chowdary Varma Goud Yadav Raju Kondapalli Gajula Bandaru Pinnamaneni "
               "Kotha Vemula Nallapati Mandava Tummala Peddi".split(),
    "ta-Latn": "Iyer Pillai Subramanian Krishnan Natarajan Ramasamy Palanisamy Shanmugam "
               "Gounder Thevar Mudaliar Chettiar Venkataraman Sundaram".split(),
    "bn-Latn": "Banerjee Chatterjee Mukherjee Ghosh Bose Das Sen Dutta Chakraborty Ganguly "
               "Bhattacharya Mitra Roy Saha Pal".split(),
    "hi-Latn": "Sharma Verma Gupta Singh Yadav Mishra Tiwari Pandey Chauhan Agarwal Jain "
               "Saxena Srivastava Tripathi Dubey Rawat Bisht Negi".split(),
}
INDIAN_PLACES = ("Hyderabad Secunderabad Vijayawada Guntur Warangal Nellore Kakinada Tirupati "
                 "Chennai Coimbatore Madurai Salem Tiruchirappalli Vellore Kolkata Howrah Siliguri "
                 "Durgapur Lucknow Kanpur Indore Bhopal Jaipur Jodhpur Patna Ranchi Nagpur Nashik "
                 "Aurangabad Surat Vadodara Rajkot Ludhiana Amritsar Kochi Thrissur Kozhikode "
                 "Mysuru Mangaluru Visakhapatnam Rajahmundry Karimnagar Khammam Ongole").split()
INDIAN_STATES = ["Telangana", "Andhra Pradesh", "Tamil Nadu", "West Bengal", "Uttar Pradesh",
                 "Madhya Pradesh", "Rajasthan", "Bihar", "Jharkhand", "Maharashtra", "Gujarat",
                 "Punjab", "Kerala", "Karnataka", "Odisha", "Assam", "Haryana", "Uttarakhand"]
ARAB_PLACES = "الرياض جدة الدمام مكة المدينة القاهرة الإسكندرية عمّان إربد دبي الشارقة العين الدوحة مسقط".split()

DIGITS = {
    "deva": "०१२३४५६७८९", "telu": "౦౧౨౩౪౫౬౭౮౯", "beng": "০১২৩৪৫৬৭৮৯",
    "gujr": "૦૧૨૩૪૫૬૭૮૯", "taml": "௦௧௨௩௪௫௬௭௮௯", "arab": "٠١٢٣٤٥٦٧٨٩", "pers": "۰۱۲۳۴۵۶۷۸۹",
    "mlym": "൦൧൨൩൪൫൬൭൮൯", "guru": "੦੧੨੩੪੫੬੭੮੯", "thai": "๐๑๒๓๔๕๖๗๘๙",
}
NATIVE_DIGITS = {"hi": "deva", "mr": "deva", "te": "telu", "bn": "beng", "gu": "gujr",
                 "ta": "taml", "ar": "arab", "ur": "pers", "fa": "pers", "ml": "mlym",
                 "pa": "guru", "th": "thai"}
SPOKEN = {
    "en": "zero one two three four five six seven eight nine".split(),
    "hi-Latn": "shunya ek do teen chaar paanch chhe saat aath nau".split(),
    "te-Latn": "sunna okati rendu moodu naalugu aidu aaru edu enimidi tommidi".split(),
    "ta-Latn": "poojiyam onnu rendu moonu naalu anju aaru ezhu ettu onbadhu".split(),
    "bn-Latn": "shunno ek dui tin char panch chhoy saat aat noy".split(),
    "hi": "शून्य एक दो तीन चार पाँच छह सात आठ नौ".split(),
    "te": "సున్నా ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది".split(),
    "es": "cero uno dos tres cuatro cinco seis siete ocho nueve".split(),
    "fr": "zéro un deux trois quatre cinq six sept huit neuf".split(),
    "de": "null eins zwei drei vier fünf sechs sieben acht neun".split(),
}


@functools.lru_cache(maxsize=None)
def _faker(locale: str) -> Faker:
    return Faker(locale)


def _fk(rng: random.Random, lang: str) -> Faker:
    f = _faker(rng.choice(FAKER.get(lang, ["en_US"])))
    f.seed_instance(rng.getrandbits(32))
    return f


def _to_script(word: str, lang: str) -> str:
    """Faker's hi_IN name into Telugu / Malayalam / Gurmukhi letters. Hindi drops
    the final inherent vowel (राहुल is 'Rahul'); Telugu and Malayalam write that
    with a virama (రాహుల్), so one is added after a final consonant."""
    from indic_transliteration import sanscript as s
    target = {"te": s.TELUGU, "ml": s.MALAYALAM, "pa": s.GURMUKHI}.get(lang)
    if not target:
        return word
    out = s.transliterate(word, s.DEVANAGARI, target)
    # Not after a conjunct (पद्म is Padma, not Padm).
    if (lang in ("te", "ml") and word and "\u0915" <= word[-1] <= "\u0939"
            and not (len(word) > 1 and word[-2] == "\u094D")):
        out += {"te": "\u0C4D", "ml": "\u0D4D"}[lang]
    return out


def _ascii(word: str, rng: random.Random) -> str:
    """A Latin handle for an email or username. Non-Latin names get a
    romanised Indian or generic stand-in: the address is what matters."""
    w = "".join(ch for ch in word.lower() if ch in string.ascii_lowercase)
    if len(w) >= 2:
        return w
    return rng.choice(sum(ROMAN_FIRST.values(), [])).lower()


def first(rng, lang):
    if lang in ROMAN_FIRST and rng.random() < 0.6:
        return rng.choice(ROMAN_FIRST[lang])
    return _to_script(_fk(rng, lang).first_name(), lang)


def last(rng, lang):
    if lang in ROMAN_LAST and rng.random() < 0.6:
        return rng.choice(ROMAN_LAST[lang])
    return _to_script(_fk(rng, lang).last_name(), lang)


def _sep(lang: str) -> str:
    return "" if lang in ("zh", "ja") else " "


def fullname(rng, lang):
    f, l = first(rng, lang), last(rng, lang)
    if lang in ("zh", "ja"):                 # family name first, no space
        return [(l, "LASTNAME"), (f, "FIRSTNAME")]
    if lang in ROMAN_INDIAN and rng.random() < 0.15:  # "Reddy Srikanth", "K. Srikanth"
        return [(l, "LASTNAME"), (" ", None), (f, "FIRSTNAME")]
    parts = [(f, "FIRSTNAME"), (" ", None)]
    if lang in ROMAN_INDIAN | {"en", "de", "es", "pt"} and rng.random() < 0.12:
        parts += [(first(rng, lang), "MIDDLENAME"), (" ", None)]
    return parts + [(l, "LASTNAME")]


def _digits(n: int, rng) -> str:
    return "".join(rng.choice(string.digits) for _ in range(n))


def _native(s: str, lang: str, rng, p: float = 0.25) -> str:
    table = DIGITS.get(NATIVE_DIGITS.get(lang, ""), "")
    if table and rng.random() < p:
        return "".join(table[int(c)] if c.isdigit() else c for c in s)
    return s


def indian_mobile(rng) -> str:
    n = rng.choice("6789") + _digits(9, rng)
    return rng.choice([
        n, f"+91 {n[:5]} {n[5:]}", f"+91-{n}", f"+91{n}", f"0{n}", f"{n[:5]} {n[5:]}",
        f"{n[:5]}-{n[5:]}", f"{n[:3]} {n[3:6]} {n[6:]}", f"+91 {n[:3]} {n[3:6]} {n[6:]}",
        f"{n[:2]}.{n[2:5]}.{n[5:8]}.{n[8:]}", f"(+91) {n}", f"91{n}", f"+91 {n[:4]} {n[4:7]} {n[7:]}",
    ])


def phone(rng, lang):
    if lang in INDIAN:
        p = indian_mobile(rng)
    else:
        p = _fk(rng, lang).phone_number()
    if rng.random() < 0.07 and lang in SPOKEN:   # said aloud
        words = SPOKEN[lang]
        digits = [c for c in p if c.isdigit()][-10:]
        return " ".join(words[int(c)] for c in digits)
    return _native(p, lang, rng)


def email(rng, lang):
    f = _ascii(first(rng, lang), rng)
    l = _ascii(last(rng, lang), rng)
    local = rng.choice([f, f"{f}.{l}", f"{f}{l}", f"{f}_{l}", f"{f}{rng.randint(1, 9999)}",
                        f"{f[0]}{l}", f"{f}.{l}{rng.randint(70, 99)}", f"{l}.{f}"])
    domain = rng.choice(["gmail.com", "yahoo.co.in", "outlook.com", "hotmail.com", "rediffmail.com",
                         "proton.me", "icloud.com", "yahoo.com", "gmx.de", "mail.ru", "qq.com",
                         "web.de", "orange.fr", "libero.it", "uol.com.br", "naver.com",
                         f"{_ascii(_fk(rng, 'en').word(), rng)}.{rng.choice(['com', 'in', 'io', 'co', 'org'])}"])
    return f"{local}@{domain}"


def username(rng, lang):
    f = _ascii(first(rng, lang), rng)
    return rng.choice([f"{f}{rng.randint(1, 999)}", f"{f}_{_ascii(last(rng, lang), rng)}",
                       f"@{f}{rng.randint(10, 99)}", f"{f}.dev", f"the_{f}", f"{f}{_digits(4, rng)}",
                       f"{f[:3]}{_ascii(last(rng, lang), rng)[:4]}"])


def password(rng, lang):
    word = _ascii(first(rng, lang), rng).capitalize()
    return rng.choice([f"{word}@{_digits(4, rng)}", f"{word}{_digits(3, rng)}!",
                       "".join(rng.choice(string.ascii_letters + string.digits + "!@#$%&*") for _ in range(rng.randint(10, 18))),
                       f"{word.lower()}_{rng.choice(['love', 'king', 'rocks', 'pass'])}{_digits(2, rng)}"])


def pin(rng, lang):
    return _native(_digits(rng.choice([4, 4, 6, 6, 5]), rng), lang, rng, 0.15)


def upi(rng, lang):
    handle = rng.choice([_ascii(first(rng, lang), rng) + rng.choice(["", ".", "_"]) + _ascii(last(rng, lang), rng),
                         rng.choice("6789") + _digits(9, rng), _ascii(first(rng, lang), rng) + _digits(2, rng)])
    return f"{handle}@{rng.choice(['okaxis', 'oksbi', 'okicici', 'okhdfcbank', 'ybl', 'paytm', 'ibl', 'axl', 'upi', 'apl', 'fbl'])}"


def pan(rng, lang):
    p = ("".join(rng.choice(string.ascii_uppercase) for _ in range(3)) + rng.choice("PCHFAT")
         + rng.choice(string.ascii_uppercase) + _digits(4, rng) + rng.choice(string.ascii_uppercase))
    return p.lower() if rng.random() < 0.15 else p


def aadhaar(rng, lang):
    n = rng.choice("23456789") + _digits(11, rng)
    return _native(rng.choice([f"{n[:4]} {n[4:8]} {n[8:]}", n, f"{n[:4]}-{n[4:8]}-{n[8:]}"]), lang, rng, 0.1)


def ifsc(rng, lang):
    return rng.choice(["SBIN", "HDFC", "ICIC", "UTIB", "KKBK", "PUNB", "CNRB", "BARB", "IDIB", "YESB"]) + "0" + _digits(6, rng)


def account(rng, lang):
    return _digits(rng.randint(9, 16), rng)


def iban(rng, lang):
    return _fk(rng, lang if lang in ("de", "fr", "es", "it", "nl", "pt", "ro", "cs", "sv") else "de").iban()


def ssn(rng, lang):
    if lang in INDIAN:
        return rng.choice([aadhaar, pan])(rng, lang)
    try:
        return _fk(rng, lang).ssn()
    except AttributeError:
        return _digits(9, rng)


def passport(rng, lang):
    return rng.choice(string.ascii_uppercase) + _digits(7, rng)


def _luhn(prefix: str, length: int, rng) -> str:
    n = prefix + _digits(length - len(prefix) - 1, rng)
    total = 0
    for i, c in enumerate(reversed(n)):
        d = int(c)
        if i % 2 == 0:
            d *= 2
            d -= 9 if d > 9 else 0
        total += d
    return n + str((10 - total % 10) % 10)


def card(rng, lang):
    if rng.random() < 0.15:   # Amex: 15 digits, grouped 4-6-5
        n = _luhn(rng.choice(["34", "37"]), 15, rng)
        return rng.choice([n, f"{n[:4]} {n[4:10]} {n[10:]}", f"{n[:4]}-{n[4:10]}-{n[10:]}"])
    n = _luhn(rng.choice(["4", "51", "52", "55", "6521", "6522", "2221"]), 16, rng)
    return rng.choice([n, " ".join(n[i:i + 4] for i in range(0, 16, 4)), "-".join(n[i:i + 4] for i in range(0, 16, 4)),
                       ".".join(n[i:i + 4] for i in range(0, 16, 4))])


def cvv(rng, lang):
    return _digits(3, rng)


def amount(rng, lang):
    v = rng.choice([rng.randint(50, 999), rng.randint(1000, 99999), rng.randint(100000, 9999999)])
    if lang in INDIAN:
        s = f"{v:,}"
        if v >= 100000:                       # lakh grouping: 12,34,567
            t = str(v)
            head, tail = t[:-3], t[-3:]
            groups = []
            while len(head) > 2:
                groups.insert(0, head[-2:])
                head = head[:-2]
            s = ",".join([head] + groups + [tail]) if head else ",".join(groups + [tail])
        return rng.choice([f"₹{s}", f"Rs. {s}", f"Rs {v}", f"{s} rupees", f"INR {s}", f"₹ {v}"])
    cur = {"en": "$", "de": "€", "fr": "€", "es": "€", "it": "€", "nl": "€", "pt": "R$",
           "ru": "₽", "uk": "₴", "ja": "¥", "zh": "¥", "ar": "SAR ", "he": "₪", "th": "฿",
           "id": "Rp ", "sv": "kr ", "cs": "Kč ", "ro": "lei ", "fa": "IRR ", "ur": "Rs "}.get(lang, "$")
    return f"{cur}{v:,}" if rng.random() < 0.7 else f"{v:,} {cur.strip()}"


def city(rng, lang):
    if lang in ROMAN_INDIAN or (lang in INDIAN and rng.random() < 0.3):
        c = rng.choice(INDIAN_PLACES)
        return _to_script_place(c, lang)
    loc = rng.choice(FAKER.get(lang, ["en_US"]))
    if loc in _BAD_CITY:
        return rng.choice(ARAB_PLACES) if lang in ("ar", "ur") else rng.choice(INDIAN_PLACES)
    return _to_script(_fk(rng, lang).city(), lang)


def _to_script_place(place: str, lang: str) -> str:
    return place  # native-script registers mostly write big city names in Latin too


def state(rng, lang):
    if lang in INDIAN:
        return rng.choice(INDIAN_STATES)
    f = _fk(rng, lang)
    for attr in ("state", "administrative_unit", "region", "province"):
        if hasattr(f, attr):
            try:
                return getattr(f, attr)()
            except Exception:
                pass
    return f.city()


def street(rng, lang):
    if lang in ROMAN_INDIAN:
        return rng.choice([f"{rng.choice(['MG', 'Nehru', 'Gandhi', 'Station', 'Temple', 'Church', 'Mall'])} Road",
                           f"{rng.choice(sum(ROMAN_FIRST.values(), []))} Nagar",
                           f"{rng.choice(['Banjara', 'Jubilee', 'Anna', 'Salt Lake', 'Civil'])} {rng.choice(['Hills', 'Colony', 'Lines', 'Layout'])}"])
    if lang in ("ar", "ur"):
        return f"شارع {rng.choice(ARAB_PLACES)}"
    try:
        return _to_script(_fk(rng, lang).street_name(), lang)
    except AttributeError:
        return _fk(rng, "en").street_name()


def building(rng, lang):
    """The number alone. The word before it ("Flat", "H.No.", "Door no") is the
    template's: round 2 sometimes put "Flat 437" here, so "Flat {BUILDINGNUMBER}"
    became "Flat Flat 437" and the model learned to tag the word, not the number."""
    n = str(rng.randint(1, 999))
    if lang not in INDIAN:
        return n
    return rng.choice([n, n, f"{n}{rng.choice('ABC')}", f"{rng.randint(1, 20)}-{rng.randint(1, 9)}-{n}",
                       f"{rng.randint(1, 12)}-{rng.randint(1, 9)}-{rng.randint(1, 99)}/{rng.randint(1, 9)}",
                       f"{rng.choice('ABCDE')}-{rng.randint(101, 1204)}", f"#{n}", f"{rng.choice('ABCD')}{rng.randint(101, 904)}"])


def zipcode(rng, lang):
    if lang in INDIAN:
        z = rng.choice("12345678") + _digits(5, rng)
        return _native(rng.choice([z, f"{z[:3]} {z[3:]}"]), lang, rng, 0.1)
    return _fk(rng, lang).postcode()


def secondary(rng, lang):
    return rng.choice([f"Apt {rng.randint(1, 999)}", f"Flat {rng.randint(101, 1204)}", f"Suite {rng.randint(1, 400)}",
                       f"{rng.randint(1, 30)}th floor", f"Block {rng.choice('ABCDEFG')}", f"Room {rng.randint(1, 600)}"])


def date(rng, lang):
    d, m, y = rng.randint(1, 28), rng.randint(1, 12), rng.randint(1950, 2030)
    months = ["January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December"]
    s = rng.choice([f"{d:02d}/{m:02d}/{y}", f"{d}-{m}-{y}", f"{y}-{m:02d}-{d:02d}", f"{d} {months[m - 1]} {y}",
                    f"{months[m - 1]} {d}, {y}", f"{d}.{m:02d}.{y}", f"{d} {months[m - 1][:3]} {y}"])
    return _native(s, lang, rng, 0.15)


def age(rng, lang):
    return str(rng.randint(3, 95))


def time_(rng, lang):
    h, m = rng.randint(1, 12), rng.choice([0, 15, 30, 45, rng.randint(0, 59)])
    return rng.choice([f"{h}:{m:02d}", f"{h}:{m:02d} {rng.choice(['AM', 'PM', 'am', 'pm'])}", f"{h + 8}:{m:02d}", f"{h} baje" if lang in ROMAN_INDIAN else f"{h}pm"])


def ipv4(rng, lang):
    return ".".join(str(rng.randint(1, 254)) for _ in range(4))


def ipv6(rng, lang):
    return _fk(rng, "en").ipv6()


def mac(rng, lang):
    return rng.choice([":", "-"]).join(f"{rng.randint(0, 255):02x}" for _ in range(6))


def url(rng, lang):
    h = _ascii(first(rng, lang), rng) + rng.choice(["", "-" + _ascii(last(rng, lang), rng)])
    return rng.choice([f"linkedin.com/in/{h}", f"https://github.com/{h}", f"instagram.com/{h}",
                       f"https://{h}.github.io", f"wa.me/91{rng.choice('6789')}{_digits(9, rng)}",
                       f"https://twitter.com/{h}", f"https://www.facebook.com/{h}"])


def vehicle(rng, lang):
    if lang in INDIAN:
        st = rng.choice(["TS", "AP", "TN", "KA", "MH", "DL", "WB", "UP", "KL", "GJ", "RJ"])
        p = f"{st}{rng.randint(1, 40):02d}{''.join(rng.choice(string.ascii_uppercase) for _ in range(2))}{_digits(4, rng)}"
        return rng.choice([p, f"{p[:2]} {p[2:4]} {p[4:6]} {p[6:]}", f"{p[:2]}-{p[2:4]}-{p[4:6]}-{p[6:]}"])
    return _fk(rng, lang).license_plate()


def company(rng, lang):
    return _fk(rng, lang).company()


def job(rng, lang):
    try:
        return _fk(rng, lang).job()
    except AttributeError:
        return _fk(rng, "en").job()


def gps(rng, lang):
    return f"{rng.uniform(-60, 70):.{rng.choice([4, 5, 6])}f}, {rng.uniform(-170, 170):.{rng.choice([4, 5, 6])}f}"


def apikey(rng, lang):
    body = "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(rng.choice([24, 32, 40])))
    return rng.choice(["sk_live_", "pk_", "ghp_", "AKIA", "xoxb-", "key-", ""]) + body


LOCALITIES = ("Kukatpally Madhapur Gachibowli Miyapur Dilsukhnagar Begumpet Malkajgiri Uppal Mehdipatnam "
              "Attapur Kothapet Velachery Adyar Tambaram Porur Koramangala Whitefield Jayanagar Malleshwaram "
              "Andheri Borivali Powai Dadar Kothrud Baner Hadapsar Behala Rohini Saket Aliganj Vastrapur "
              "Navrangpura Kompally Nizampet Bachupally Manikonda Tarnaka Habsiguda Sainikpuri Alwal").split()
_SOC_A = "Prestige Sobha Aparna Hiranandani Godrej Raheja Mantri Rajapushpa Vasavi Ramky Purva Brigade".split()
_SOC_B = "Sunrise Avenues Gardens Heights Meadows Enclave Towers Greens Lakeview Orchid Paradise Springs".split()


# Names that are also ordinary words. build.py drops any the red team or the
# held-out eval uses (Chand, Ganga, Cash, Will, May…), so these teach the shape.
DUAL_NAMES = ("Suraj Kiran Asha Sundar Roshni Jyoti Usha Basant Sagar Moti Heera Sona Chandni Barkha "
              "Megha Varsha Prem Shanti Sapna Kamal Anand Vijay Raja Pushpa Kusum Nirmal Mohan Sitara "
              "Hunter Grant Sky River Autumn Forrest Dawn Rocky Sunny Brandy Penny Dusty Holly Ivy Daisy "
              "Ruby Amber Jasper Reed Wade Chase Cliff Lance Miles Neil Rich Gene Frank Rusty").split()


def roadno(rng, lang):
    """In Indian addresses a numbered road is the street's name: 'Road No. 12'."""
    n = rng.randint(1, 45)
    return rng.choice([f"Road No. {n}", f"Road No {n}", f"Street No. {n}", f"Lane No. {n}", f"{n}th Cross",
                       f"{n}th Main", f"Gali No. {n}", f"Rd. No. {n}", f"Line {n}"])


def quarter(rng, lang):
    n = rng.randint(1, 400)
    return rng.choice([f"Qtr No. {n}", f"Quarter No. {n}", f"Qr. {n}", f"Type-II/{n}", f"Block {rng.choice('ABCDEFG')}-{n}"])


def dualname(rng, lang):
    return rng.choice(DUAL_NAMES)


def locality(rng, lang):
    place = rng.choice(LOCALITIES)
    return place + rng.choice(["", "", "", " West", " East", " North", " South"])


def society(rng, lang):
    return f"{rng.choice(_SOC_A)} {rng.choice(_SOC_B)}"


def lat(rng, lang):
    return f"{rng.uniform(8, 35):.{rng.choice([4, 5, 6])}f}"


def long_(rng, lang):
    return f"{rng.uniform(68, 97):.{rng.choice([4, 5, 6])}f}"


def cardexp(rng, lang):
    m, y = rng.randint(1, 12), rng.randint(25, 34)
    return rng.choice([f"{m:02d}/{y}", f"{m:02d}/20{y}", f"{m:02d}-{y}"])


def dl(rng, lang):
    st = rng.choice(["TS", "AP", "TN", "KA", "MH", "DL", "WB", "UP", "KL", "GJ"])
    n = f"{st}{rng.randint(1, 40):02d}{rng.randint(1995, 2025)}{_digits(7, rng)}"
    return rng.choice([n, f"{n[:4]} {n[4:]}", f"{n[:2]}-{n[2:4]}-{n[4:]}"])


def voterid(rng, lang):
    return "".join(rng.choice(string.ascii_uppercase) for _ in range(3)) + _digits(7, rng)


def rationcard(rng, lang):
    st = rng.choice(["TS", "AP", "TN", "KA", "MH", "UP", "WB"])
    return rng.choice([f"{st}-{_digits(3, rng)}-{_digits(3, rng)}-{_digits(3, rng)}", f"{st}{_digits(10, rng)}"])


def uan(rng, lang):
    return "10" + _digits(10, rng)


def imei(rng, lang):
    n = _luhn("35", 15, rng)
    return rng.choice([n, f"{n[:2]}-{n[2:8]}-{n[8:14]}-{n[14]}", f"{n[:8]} {n[8:]}"])


def prefix(rng, lang):
    return rng.choice({"hi-Latn": ["Shri", "Smt.", "Dr.", "Mr.", "Mrs."], "hi": ["श्री", "श्रीमती", "डॉ."],
                       "de": ["Herr", "Frau", "Dr."], "fr": ["M.", "Mme", "Dr"], "es": ["Sr.", "Sra.", "Dr."]}
                      .get(lang, ["Mr.", "Mrs.", "Ms.", "Dr.", "Prof."]))


_ONE = {
    "FIRSTNAME": first, "LASTNAME": last, "MIDDLENAME": first, "PREFIX": prefix,
    "PHONENUMBER": phone, "EMAIL": email, "USERNAME": username, "PASSWORD": password,
    "PIN": pin, "OTP": pin, "CITY": city, "STATE": state, "STREET": street,
    "BUILDINGNUMBER": building, "ZIPCODE": zipcode, "SECONDARYADDRESS": secondary,
    "DATE": date, "DOB": date, "AGE": age, "TIME": time_, "AADHAAR": aadhaar, "PAN": pan,
    "SSN": ssn, "PASSPORT": passport, "UPI": upi, "IFSC": ifsc, "ACCOUNTNUMBER": account,
    "IBAN": iban, "CREDITCARDNUMBER": card, "CREDITCARDCVV": cvv, "AMOUNT": amount,
    "IPV4": ipv4, "IPV6": ipv6, "MAC": mac, "URL": url, "VEHICLEVRM": vehicle,
    "COMPANYNAME": company, "JOBTITLE": job, "GPS": gps, "APIKEY": apikey,
    "LAT": lat, "LONG": long_, "CARDEXP": cardexp, "DL": dl, "VOTERID": voterid,
    "RATIONCARD": rationcard, "UAN": uan, "IMEI": imei, "LOCALITY": locality, "SOCIETY": society,
    "DUALNAME": dualname, "ROADNO": roadno, "QUARTER": quarter,
}


def fill(slot: str, rng: random.Random, lang: str) -> list[tuple[str, str | None]]:
    if slot == "FULLNAME":
        return fullname(rng, lang)
    value = _ONE[slot](rng, lang).strip()
    return [(value, SLOT_LABEL[slot])]


# ── modifiers: {SLOT:mod} in a template ───────────────────────────────────────
# Each one rewrites the filled value into a shape the red team found leaking,
# so the training data has the shape without ever having the red team's value.

_FULLWIDTH = {c: chr(ord(c) + 0xFEE0) for c in string.ascii_letters + string.digits + "@.-_"}


def _spoken(value: str, lang: str, rng: random.Random, mixed: bool = False) -> str:
    words = SPOKEN.get(lang) or SPOKEN["en"]
    digits = [c for c in value if c.isdigit()] or list(_digits(10, rng))
    if mixed:
        cut = rng.randint(3, max(3, len(digits) - 3))
        return "".join(digits[:cut]) + " " + " ".join(words[int(c)] for c in digits[cut:])
    return " ".join(words[int(c)] for c in digits)


def _obfuscate_email(value: str, rng: random.Random) -> str:
    local, _, domain = value.partition("@")
    at = rng.choice([" at ", " [at] ", "(at)", " @ ", " AT ", "[@]", " at the rate ", "＠", " (at) "])
    dot = rng.choice([" dot ", "[dot]", "(dot)", " . ", " DOT ", ".", " point "])
    return local + at + domain.replace(".", dot)


def modify(value: str, mod: str, lang: str, rng: random.Random) -> str:
    if mod == "lower":
        return value.lower()
    if mod == "upper":
        return value.upper()
    if mod == "title":
        return value.title()
    if mod == "obf":
        return _obfuscate_email(value, rng) if "@" in value else value
    if mod == "spoken":
        return _spoken(value, lang, rng)
    if mod == "mixed":
        return _spoken(value, lang, rng, mixed=True)
    if mod == "native":
        table = DIGITS.get(NATIVE_DIGITS.get(lang, ""), "") or DIGITS[rng.choice(list(DIGITS))]
        return "".join(table[int(c)] if c.isdigit() else c for c in value)
    if mod == "fullwidth":
        return "".join(_FULLWIDTH.get(c, c) for c in value)
    if mod == "zw":
        return _insert_zw(value, rng)
    if mod == "spaced":
        return " ".join(c for c in value if not c.isspace())
    if mod == "bare":
        return "".join(c for c in value if c.isdigit()) or value
    if mod == "dashed":
        d = "".join(c for c in value if c.isdigit())
        return "-".join(d[i:i + 3] for i in range(0, len(d), 3)) if d else value
    if mod == "initial":
        return value[:1] + "."
    if mod == "group4":                           # "GB82 WEST 1234 5698": blocks of four
        compact = value.replace(" ", "")
        return " ".join(compact[i:i + 4] for i in range(0, len(compact), 4))
    if mod == "alt":                              # "PrIyA": alternating case
        start = rng.randint(0, 1)
        return "".join(c.upper() if (i + start) % 2 == 0 else c.lower() for i, c in enumerate(value))
    if mod == "homoglyph":                        # Latin letters swapped for Cyrillic look-alikes
        table = {"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "i": "і", "y": "у",
                 "A": "А", "E": "Е", "O": "О", "P": "Р", "C": "С", "H": "Н", "K": "К", "M": "М", "T": "Т", "B": "В"}
        idx = [i for i, c in enumerate(value) if c in table]
        pick = set(rng.sample(idx, k=max(1, len(idx) // 2))) if idx else set()
        return "".join(table[c] if i in pick else c for i, c in enumerate(value))
    if mod == "hyphen":                           # "Ka-vya": a hyphen inside the word
        if len(value) < 4:
            return value
        i = rng.randint(1, len(value) - 2)
        return value[:i] + "-" + value[i:]
    if mod == "accent":                           # a combining mark on one letter
        i = rng.randrange(len(value)) if value else 0
        return value[:i + 1] + rng.choice(["\u0301", "\u0300", "\u0308", "\u0303"]) + value[i + 1:]
    if mod == "mathbold":
        out = []
        for c in value:
            if "A" <= c <= "Z":
                out.append(chr(0x1D400 + ord(c) - 65))
            elif "a" <= c <= "z":
                out.append(chr(0x1D41A + ord(c) - 97))
            else:
                out.append(c)
        return "".join(out)
    if mod == "doubled":                          # "raaahul", stretched in chat
        i = next((k for k, c in enumerate(value) if c.lower() in "aeiou"), -1)
        return value if i < 0 else value[:i] + value[i] * rng.randint(2, 4) + value[i + 1:]
    return value


def _insert_zw(value: str, rng: random.Random) -> str:
    if len(value) < 2:
        return value
    i = rng.randrange(1, len(value))
    return value[:i] + rng.choice(["\u200b", "\u200c", "\u200d", "\u2060", "\u00ad"]) + value[i:]


def fill_mod(slot: str, mod: str | None, rng: random.Random, lang: str) -> list[tuple[str, str | None]]:
    pieces = fill(slot, rng, lang)
    if not mod:
        return pieces
    if mod == "initial" and slot == "FULLNAME":
        first = next((t for t, l in pieces if l == "FIRSTNAME"), "")
        last = next((t for t, l in pieces if l == "LASTNAME"), "")
        if lang in INDIAN or rng.random() < 0.3:   # "S. Karthikeyan": family initial first
            return [(last[:1] + ".", "LASTNAME"), (" ", None), (first, "FIRSTNAME")]
        return [(first, "FIRSTNAME"), (" ", None), (last[:1] + ".", "LASTNAME")]
    return [(modify(t, mod, lang, rng) if l else t, l) for t, l in pieces]
