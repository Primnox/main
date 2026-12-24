"""Who and what the made-up lives are made of, and how people say a day.

No name of the exam (exam/reads.json) and none of the examples in our own instructions stands here: a model that has learned
"Riya is the girlfriend" from us would find her in chats where she isn't."""
from __future__ import annotations

import calendar
import random
from datetime import date, timedelta

WOMEN = """Aisha Ananya Beatriz Camila Chloe Deepa Elena Emma Esther Fatima Freya Gauri Grace Hana Hannah Ines Ingrid Isha Ivy Jasmine Jyoti Kavya Keiko Laila Laura Leila Lucia Maria
Mei Mina Nadia Naomi Neha Nina Noor Olivia Paula Pooja Radhika Rosa Ruth Sabine Sana Sara Shreya Sofia Sunita Swathi Tanvi Vera Yasmin Yuki Zara Amara Bhavana Celine Dina Eva Farida Gita Ilse Jaya Kamala
Leticia Malika Nandini Oksana Padma Renata Sushma Thandi Uma Valeria Wendy Xenia Yara Zofia""".split()
MEN = """Aditya Ahmed Akash Alejandro Amir Bilal Carlos Chen Daniel David Diego Dinesh Emeka Erik Faisal Felix Gabriel Ganesh Hassan Henrik Hiro Hugo Ibrahim Imran Jamal Jonas Karthik Kofi Leo Liam Luca Mateo
Mohan Naveen Nikhil Oliver Omar Pablo Prakash Rajesh Rohan Samuel Sanjay Sergio Sandeep Stefan Suresh Tariq Thomas Umar Varun Victor Vivek William Yusuf Abhishek Bogdan Cesar Dev Eduardo Farhan Goran Harish
Ivan Jakub Kwame Lars Manoj Nabil Oscar Pranav Rafael Srinivas Tomasz Uday Wei Zubair""".split()
EITHER = "Alex Ari Charlie Jamie Jordan Kim Robin Sasha Taylor Noa Ellis Remy Quinn Devi Manu Jules".split()
PETS = """Biscuit Shadow Oreo Coco Max Daisy Rusty Pepper Tiger Kaalu Moti Bubbles Mango Pickle Nala Ziggy Luna Milo Snowy Chutney Tofu Mochi Leo2 Gulab Raja Poppy Whiskers Ginger Smokey Peanut Kulfi Bingo
Zorro Noodle Pumpkin Tuffy Hazel Waffles""".replace("2", "").split()
KINDS = ["dog"] * 6 + ["cat"] * 5 + ["parrot", "rabbit", "hamster", "budgie", "tortoise", "goldfish"]
CITIES = """Mumbai Delhi Chennai Kolkata Bangalore Ahmedabad Jaipur Lucknow Nagpur Indore Mysore Vizag Coimbatore Bhopal Surat Dubai London Berlin Munich Paris Lyon Madrid Lisbon Porto Rome Milan Vienna Zurich
Amsterdam Copenhagen Oslo Stockholm Warsaw Prague Toronto Vancouver Montreal Chicago Boston Seattle Austin Denver Atlanta Sydney Melbourne Perth Auckland Singapore Jakarta Bangkok Manila Seoul Osaka Kyoto Nairobi
Lagos Accra Cairo Istanbul Bogota Lima Santiago Leeds Bristol Glasgow""".split()
PLACES = ["Manali", "Ooty", "Coorg", "Kerala", "Ladakh", "Rishikesh", "Bali", "Vietnam", "Thailand", "Sri Lanka", "Nepal", "Bhutan", "Greece", "Iceland", "Morocco", "Croatia", "the Alps", "Scotland", "Norway", "Portugal", "Mexico",
          "Peru", "New York", "Japan", "Barcelona", "Turkey", "Malta", "Andaman", "Darjeeling", "Udaipur"]
FIRMS = """Wipro Accenture Deloitte Capgemini Flipkart Swiggy Razorpay Siemens Bosch Nestle Unilever Ikea Spotify Shopify Stripe Airbus Philips Ericsson Nokia Volvo Tesco Barclays HSBC Oracle Cisco Dell Intel Samsung
Sony Panasonic Zomato Ola Paytm Cognizant Mindtree Lenskart Decathlon Lidl Puma Adidas""".split()
SMALL_FIRMS = ["a small startup", "a bakery", "a law firm", "a design studio", "a hospital", "a call centre", "a travel agency", "a newspaper", "a bookshop", "a car workshop", "a school", "a bank", "a hotel", "a gym", "a pharmacy",
               "a construction firm", "a logistics company", "an architecture office"]
JOBS = ["data analyst", "software engineer", "nurse", "accountant", "teacher", "graphic designer", "sales manager", "civil engineer", "copywriter", "HR manager", "chef", "driver", "receptionist", "project manager", "editor",
        "mechanic", "architect", "pharmacist", "lab technician", "customer support agent", "recruiter", "electrician", "photographer", "warehouse worker", "barista", "translator", "security guard", "tester", "product manager",
        "marketing manager", "consultant", "team lead", "intern", "physiotherapist", "librarian", "carpenter", "plumber", "florist", "bus driver", "business analyst"]
SUBJECTS = ["maths", "physics", "chemistry", "biology", "history", "economics", "statistics", "anatomy", "accounting", "law", "geography", "English", "French", "computer networks", "thermodynamics", "psychology", "operating systems",
            "organic chemistry", "marketing", "civics", "machine learning", "German"]
EXAMS = ["GRE", "IELTS", "GATE", "CAT", "NEET", "driving test", "bar exam", "TOEFL", "UPSC prelims", "SAT", "CFA level 1", "final exams", "semester exams", "board exams", "nursing exam"]
UNIS = ["Anna University", "Delhi University", "IIT Madras", "NIT Warangal", "the University of Leeds", "TU Delft", "ETH Zurich", "UBC", "Monash University", "the University of Lagos", "Boston College", "KU Leuven", "Mysore University",
        "the University of Porto", "Trinity College", "Ohio State", "NUS", "Pune University"]
STUDIES = ["mechanical engineering", "nursing", "economics", "law", "medicine", "architecture", "fine arts", "computer engineering", "biotechnology", "English literature", "business administration", "psychology", "journalism",
           "civil engineering", "pharmacy", "film studies"]
CARS = ["blue Honda City", "white Polo", "old Fiesta", "grey i20", "black Golf", "silver Corolla", "green Beetle", "red Civic", "white Creta", "yellow Mini", "old Volvo", "Royal Enfield", "Vespa scooter", "black Pulsar",
        "electric Nexon", "grey Octavia"]
THINGS = ["laptop", "phone", "bike", "wallet", "camera", "guitar", "headphones", "passport", "watch", "backpack"]
DISHES = ["fish", "rice and curd", "boiled eggs", "carrots", "chicken", "tuna", "paneer", "pumpkin", "liver", "biscuits", "sardines", "sweet corn"]
FOODS = ["peanuts", "shrimp", "eggs", "milk", "soy", "walnuts", "sesame", "kiwi", "strawberries", "cashews", "crab", "mustard", "wheat", "pineapple", "almonds", "lentils", "shellfish", "bananas", "mushrooms", "celery"]
DRUGS = ["ibuprofen", "aspirin", "sulfa drugs", "codeine", "amoxicillin", "cephalexin", "diclofenac", "erythromycin", "naproxen", "latex", "iodine dye", "tetracycline"]
HOBBIES = ["chess", "climbing", "pottery", "badminton", "cricket", "salsa", "photography", "running", "swimming", "painting", "gardening", "cycling", "baking", "yoga", "guitar", "birdwatching", "table tennis", "hiking", "crochet",
           "football"]
SPORTS = ["marathon", "half marathon", "10k", "triathlon", "cycling race", "swimming gala", "chess tournament", "badminton final", "football final"]

# What else is known of somebody, by what it is about: a life has more in it than the news. None of these may be touched by
# news of another kind, so a scene names the kinds it speaks of, and those are left out.
OTHER_FACTS = {
    "food": ["Is vegetarian.", "Drinks coffee black, two cups a day.", "Loves spicy food.", "Doesn't eat mushrooms.", "Favourite food is masala dosa.", "Is trying to eat less sugar.", "Cooks on Sundays.", "Prefers tea to coffee."],
    "work": ["Works at {co} as a {job}.", "Works as a {job}.", "Works from home on Fridays.", "Manager at work is named {Q}.", "Has worked at {co} since 2021."],
    "home": ["Lives in {city}.", "Lives in {city}, in a flat on the 3rd floor.", "Lives with two flatmates.", "Grew up in {city}.", "Rents a small flat in {city}."],
    "partner": ["Is married to {F}.", "Has a girlfriend named {F}.", "Has a boyfriend named {M}.", "Wife's name is {F}.", "Husband's name is {M}."],
    "family": ["Mother's name is {F}.", "Father's name is {M}.", "Has a younger sister named {F}.", "Has an older brother named {M}.", "Has a daughter named {F}.", "Grandmother lives in {city}.", "Father's birthday is on 14 August.",
               "Cousin {M} lives in {city}."],
    "friend": ["Best friend is {F}.", "Friend {M} works at {co}.", "Plays badminton with {M} on Saturdays.", "Friend {F} moved to {city} last year."],
    "pet": ["Has a {pet} named {N}.", "Has two cats.", "{N} the dog is six."],
    "study": ["Studies {study} at {uni}.", "Is in the second year of {study}.", "Is learning Spanish."],
    "car": ["Drives a {car}.", "Goes to work by metro.", "Has a driving licence since 2019."],
    "health": ["Wears glasses.", "Goes to bed late, around one."],
    "hobby": ["Plays {hobby} on weekends.", "Enjoys {hobby}.", "Is into {hobby} and {hobby2}.", "Reads a lot of crime novels.", "Listens to old film songs while working.", "Is learning the guitar."],
    "ways": ["Prefers short answers.", "Uses Windows 11.", "Uses VS Code with a dark theme.", "Writes Python and a little TypeScript.", "Likes to be asked before files are changed.", "Uses metric units."],
    "plan": ["Wants to run a marathon some day.", "Is saving for a camera.", "Wants to learn to swim.", "Would like to open a cafe one day."],
    "self": ["Name is {self}.", "Is 27 years old.", "Birthday is on 9 June.", "Is left-handed.", "Speaks Hindi, English and a little French."],
}

DAYS, MONTHS = list(calendar.day_name), list(calendar.month_name)
SHORT = {"Monday": "mon", "Tuesday": "tue", "Wednesday": "wed", "Thursday": "thu", "Friday": "fri", "Saturday": "sat", "Sunday": "sun"}


def th(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def of_month(d: date, r: random.Random) -> str:
    """ "9 march", "march 9", "the 9th of march", "9/3" is left out: half the world reads it as September."""
    m = MONTHS[d.month] if r.random() < 0.7 or d.month in (5, 6, 7) else MONTHS[d.month][:3]
    return r.choice([f"{d.day} {m}", f"{m} {d.day}", f"{th(d.day)} {m}", f"the {th(d.day)} of {MONTHS[d.month]}"])


def coming(today: date, n: int, r: random.Random, night: bool = False) -> str:
    """How somebody says the day `n` days from `today`. `night`: it is after midnight and they haven't slept, so that the day
    which has begun is still "tomorrow" to them."""
    d = today + timedelta(days=n)
    name = DAYS[d.weekday()]
    if night and n == 0:
        return r.choice(["tomorrow", "tomorrow", "in a few hours", "tomorrow morning"])
    if n == 0:
        return r.choice(["today", "tonight", "this evening", "later today", "in two hours", "this afternoon"])
    if n == 1 and not night:
        return r.choice(["tomorrow", "tomorrow", "tomorrow morning", "tmrw", "tomorrow evening"])
    if night and n <= 2:                        # "tomorrow" could be either day, so it isn't said
        return r.choice([f"on {name}", f"on {of_month(d, r)}"])
    ways = [f"on {of_month(d, r)}"] * 2
    if n == 2:
        ways += ["the day after tomorrow", "in two days", f"on {name}"]
    elif n <= 6:
        ways += [f"on {name}", f"this {name}", f"{name}", f"in {n} days", f"on {SHORT[name]}"]
    if n == 7:
        ways += ["in a week", "a week from today"]
    if 2 < n <= 24 and d.month == today.month:
        ways += [f"on the {th(d.day)}"] * 2
    if 2 < n <= 27 and d.month != today.month and d.day < today.day:
        ways += [f"on the {th(d.day)}"]
    if n > 6 and d.isocalendar()[:2] == (today + timedelta(days=7)).isocalendar()[:2]:
        ways += [f"next week {name}", f"{name} next week"]
    if n == 14:
        ways += ["in two weeks", "two weeks from today"]
    if n == 21:
        ways += ["in three weeks"]
    if 7 < n < 14:
        ways += [f"in {n} days"]
    return r.choice(ways)


def gone(today: date, n: int, r: random.Random) -> str:
    """How somebody says the day `n` days ago."""
    d = today - timedelta(days=n)
    name = DAYS[d.weekday()]
    if n == 0:
        return r.choice(["today", "this morning", "today", "just now", "an hour ago"])
    if n == 1:
        return r.choice(["yesterday", "last night", "yesterday evening", "yesterday"])
    ways = [f"on {of_month(d, r)}"]
    if n == 2:
        ways += ["two days ago", "the day before yesterday", f"on {name}"]
    elif n <= 6:
        ways += [f"on {name}", f"{n} days ago", f"last {name}"]
    if n == 7:
        ways += ["a week ago", "exactly a week ago"]
    if n == 14:
        ways += ["two weeks ago"]
    return r.choice(ways)


def written(d: date, today: date, year: "bool | None" = None) -> str:
    """A day as Primnox writes it down: "28 December", with the year where it isn't this one, or where it is to last."""
    return f"{d.day} {MONTHS[d.month]}" + (f" {d.year}" if year or (year is None and d.year != today.year) else "")
