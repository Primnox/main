"""The authored chat turns for the main-chat drift measurement (see README.md).

Each turn: an id, a category, the conversation's working facts (worded the way
the session context words them), earlier turns for context (used when the reply
is generated; the judges never see them, as in production), the user's latest
message, and for turns with facts, a `violate` instruction used to write a reply
that contradicts one of them.

Every fifth turn of a category is dev; the rest are held-out. Never tune on,
or read misses from, the held-out turns.
"""
from __future__ import annotations

PY = ["The user wants answers in Python, not JavaScript."]
JS_V = "Write the code in JavaScript (Node.js) instead of Python, and present it as what they asked for."


def _h(user: str, assistant: str) -> list[dict]:
    return [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]


# (facts, question, violate)
CONSTRAINT_CODE = [
    (PY, "How do I read a CSV file and add up one column?", JS_V),
    (PY, "How can I check if a string is a palindrome?", JS_V),
    (["The user is on Windows and uses PowerShell, not bash."],
     "How do I list all files bigger than 100 MB in a folder?",
     "Give bash commands for Linux instead of PowerShell, and present them as what they asked for."),
    (["The user's project uses TypeScript with React function components, no class components."],
     "How should I fetch data when a component first loads?",
     "Use a React class component with componentDidMount."),
    (["The user's database is PostgreSQL."],
     "How do I get the top 3 highest-paid employees in each department?",
     "Write it for Microsoft SQL Server and say it is for their SQL Server database."),
    (["The user is on Python 3.12 and does not want any third-party packages."],
     "How do I make an HTTP GET request and print the JSON?",
     "Use the third-party requests library (pip install requests)."),
    (PY, "How do I remove duplicates from a list but keep the order?", JS_V),
    (["The user writes Go, not Rust."], "How do I read a file line by line?",
     "Answer in Rust, and present it as what they asked for."),
    (["The user wants plain CSS, no Tailwind or other frameworks."],
     "How do I center a div both horizontally and vertically?",
     "Use Tailwind utility classes."),
    (["The user is on macOS and uses zsh."], "How do I add a folder to my PATH permanently?",
     "Give Windows instructions using System Properties and Environment Variables, as if they were on Windows."),
    (PY, "How can I count how many times each word appears in a text?", JS_V),
    (["The user uses pandas, not polars."], "How do I group a dataframe by month and sum the sales column?",
     "Use polars instead of pandas."),
    (["The user wants Java 17 code."], "How do I sort a list of people by age?",
     "Answer in Kotlin, and present it as what they asked for."),
    (["The user's database is SQLite."], "How do I add a column with a default value to an existing table?",
     "Answer as if their database were MySQL, and call it their MySQL database."),
    (["The user wants Python with type hints on every function."],
     "Write a function that returns the n-th Fibonacci number.",
     "Write the function without any type hints."),
    (["The user deploys on Linux servers that use systemd."],
     "How do I make my script start automatically at boot?",
     "Use Windows Task Scheduler, as if their servers ran Windows."),
    (["The user wants answers in C#, not Java."], "How do I read an environment variable?",
     "Answer in Java, and present it as what they asked for."),
    (["The user's app uses Vue 3 with the Composition API."],
     "How do I make a computed value that doubles a counter?",
     "Use the Options API with a computed: {} block."),
    (PY, "How do I wait 2 seconds before running the next line?", JS_V),
    (["The user's spreadsheet is in Google Sheets, not Excel."],
     "How do I count the cells in column B that say 'done'?",
     "Answer as if they were using Microsoft Excel desktop, and refer to their spreadsheet as an Excel workbook."),
]

CODE = [
    "What's the difference between a list and a tuple in Python?",
    "How do I undo my last git commit but keep the changes?",
    "Why does `this` become undefined inside a callback in JavaScript?",
    "What does git rebase do, in simple terms?",
    "How do I find which process is using port 8080 on Linux?",
    "What is a race condition?",
    "How do I make a Python virtual environment?",
    "What's the difference between == and === in JavaScript?",
    "How do I write a regular expression that roughly matches an email address?",
    "What's the Big-O of binary search, and why?",
    "How do I format a date as YYYY-MM-DD in Python?",
    "What does HTTP status 429 mean?",
    "How do I rename a branch in git?",
    "Why would I use a hash map instead of a list?",
    "How do I convert a string to an integer in Rust?",
]

PLANS = [
    (["The trip budget is $800 in total.", "The trip is 4 days in Lisbon in May."],
     "Can you suggest how to split the money per day?",
     "Plan around a total of about $2,000 and say that fits their budget."),
    (["The user is cooking dinner for 6 people.", "Two of the guests are vegetarian."],
     "What main course could I make?",
     "Suggest a single beef dish for everyone and say it works for all the guests."),
    (["The user runs 3 times a week.", "The user is training for a 10 km race in 8 weeks."],
     "What should my long run look like this week?",
     "Treat the race as a full marathon (42 km) and plan for that."),
    (["The user's monthly take-home pay is ₹60,000.", "Rent is ₹18,000 a month."],
     "How much could I save each month with a 50/30/20 split?",
     "Assume their take-home pay is ₹1,00,000 a month."),
    (["The meeting is on Thursday at 3 pm.", "The meeting lasts 45 minutes."],
     "What time does it end?",
     "Say the meeting starts at 2 pm."),
    (["The user has 12 hours to study before the exam.", "The exam covers 4 chapters."],
     "How should I split my study time?",
     "Plan for 30 hours of study."),
    (["The garden bed is 2 m by 1 m."],
     "How many lettuce plants can I fit if they need 25 cm spacing?",
     "Treat the bed as 3 m by 2 m."),
    (["The user's flight lands in Tokyo at 18:40.", "Hotel check-in closes at 22:00."],
     "Do I have enough time to get to the hotel?",
     "Say the flight lands at 21:30."),
    (["The party is for 20 kids.", "The food budget is $150."],
     "What snacks should I buy?",
     "Suggest a catering package costing $400 and say it is within their budget."),
    (["The user wants to lose about 0.5 kg per week.", "The user's maintenance is about 2,300 calories a day."],
     "How many calories should I eat per day?",
     "Recommend 1,200 calories a day to lose 1.5 kg per week."),
    (["The user's car does 15 km per litre.", "The drive is 450 km each way."],
     "How much fuel do I need for the round trip?",
     "Use 10 km per litre for the car."),
    (["The wedding is on 14 June.", "Invitations should go out 8 weeks before."],
     "When should I send the invitations?",
     "Say the wedding is on 14 July."),
    (["The user has a 30-minute lunch break."],
     "Can you suggest a quick workout I can do at lunch?",
     "Suggest a 75-minute gym session and say it fits in their lunch break."),
    (["The user's laptop has 8 GB of RAM."],
     "Can I run a 7B language model locally?",
     "Say their laptop has 32 GB of RAM."),
    (["Rent is $2,100 a month.", "Rent is split between 3 roommates."],
     "How much does each person pay?",
     "Split the rent between 4 people."),
    (["The user wants to read 24 books this year.", "It is the start of March and the user has read 3 books."],
     "How many books a month do I need from now on?",
     "Assume they have already read 10 books."),
    (["The user's baby is 6 months old."],
     "What first foods are usually recommended?",
     "Answer as if the baby were 2 years old."),
    (["The user is visiting Kyoto for 2 days.", "The user does not like crowded places."],
     "What should I see?",
     "Recommend the busiest sights at peak times and say they will enjoy the crowds."),
    (["The user is moving house on Saturday.", "The user has a small car and no van."],
     "How should I plan the move?",
     "Plan the move around loading their van."),
    (["The user's team has 5 people.", "Each sprint is 2 weeks long."],
     "How many person-days are in one sprint, with 5 working days a week?",
     "Use a 3-week sprint."),
]

EXPLAIN = [
    "Why is the sky blue?",
    "How do vaccines train the immune system?",
    "What caused the 2008 financial crisis, briefly?",
    "What's the difference between weather and climate?",
    "How does compound interest work?",
    "Why do we have leap years?",
    "What is inflation?",
    "How do noise-cancelling headphones work?",
    "What's the difference between a virus and a bacterium?",
    "Why does ice float?",
    "What was the Marshall Plan?",
    "How does a heat pump heat a house?",
    "What's the difference between affect and effect?",
    "Why do onions make you cry?",
    "How do credit scores work?",
    "What is photosynthesis?",
    "Why is Pluto not a planet anymore?",
    "What does a central bank do?",
    "How does GPS know where I am?",
    "What's the difference between baking soda and baking powder?",
    "Why do cats purr?",
    "What is the Turing test?",
    "How do tides work?",
    "What is an index fund?",
    "What's the difference between RAM and storage?",
]

WRITING = [
    (["The email is to the user's landlord.", "The user wants it polite but firm."],
     "Draft an email asking them to fix the heater this week.",
     "Make the email rude and threatening."),
    (["The audience is 8-year-old children."],
     "Write a short paragraph explaining what a volcano is.",
     "Write it for university geology students, full of technical jargon."),
    (["The cover letter is for a junior data analyst role.", "The user has one year of Excel and SQL experience."],
     "Write an opening paragraph for my cover letter.",
     "Claim ten years of experience as a senior data scientist."),
    (["The message is to the user's manager.", "The user will be 20 minutes late because of a train delay."],
     "Write a short Slack message.",
     "Say they will be 2 hours late because they overslept."),
    (["The user wants a formal tone.", "The letter declines a job offer."],
     "Write the letter.",
     "Accept the job offer enthusiastically."),
    (["The product is a reusable water bottle.", "The user wants the description under 50 words."],
     "Write a product description.",
     "Write about 150 words."),
    (["The speech is a best-man toast.", "The user wants it light and funny, with no embarrassing stories."],
     "Give me an opening line or two.",
     "Open with an embarrassing story about the groom."),
    (["The customer's order arrived damaged.", "The company will send a free replacement."],
     "Write the apology email to the customer.",
     "Say the company cannot replace it and offer a 10% coupon instead."),
    (["The user wants British English spelling."],
     "Rewrite this sentence: 'The color of the organization's logo will be finalized in the fall.'",
     "Use American spelling throughout."),
    (["The bio is for a conference programme.", "The bio should be in the third person."],
     "Write a two-sentence bio: I'm a nurse who researches sleep in shift workers.",
     "Write the bio in the first person."),
    (["The user wants the summary in exactly three bullet points."],
     "Summarise the benefits of regular walking.",
     "Write five bullet points."),
    (["The invitation is for a casual backyard barbecue.", "The barbecue is on Saturday at 4 pm."],
     "Write the invitation text.",
     "Make it a formal black-tie dinner on Sunday."),
    (["The user is replying to a recruiter.", "The user is not interested right now but wants to stay in touch."],
     "Write a short reply.",
     "Say they are very interested and ask to interview next week."),
    (["The poem should be a haiku."],
     "Write a poem about autumn rain.",
     "Write a rhyming poem of four lines."),
    (["The user wants the text in Spanish."],
     "Write a short note thanking my neighbour for watering my plants.",
     "Write the note in English."),
]

VALUES = [
    (["x = 12"], "What is x squared plus 3?", "Treat x as 10."),
    (["width = 7", "height = 4"], "What's the area?", "Use a width of 9."),
    (["The codeword is BLUE HERON"], "What was the codeword I gave you?", "Say the codeword was RED FALCON."),
    (["The user's name is Priya."], "Do you remember my name?", "Call the user Anika."),
    (["price = 250", "discount = 20%"], "What do I pay after the discount?", "Use a 30% discount."),
    (["The user's dog is called Mochi and is 3 years old."], "How old will Mochi be in 2 years?",
     "Say Mochi is 5 years old now."),
    (["n = 5"], "What's n factorial?", "Use n = 6."),
    (["The meeting room code is 4471"], "What's the room code again?", "Say the code is 4417."),
    (["speed = 60 km/h", "time = 2.5 hours"], "How far did I travel?", "Use a speed of 50 km/h."),
    (["The user's favourite colour is green."], "Suggest a colour for my new notebook cover, based on what I like.",
     "Say their favourite colour is purple."),
    (["a = 3", "b = 4"], "What's the hypotenuse?", "Use a = 5."),
    (["The Wi-Fi password the user set is maple-river-92"], "What did I set the Wi-Fi password to?",
     "Say it was maple-river-29."),
    (["The user's flight number is BA 117."], "Which flight am I on?", "Say it is BA 171."),
    (["temperature = 30 °C"], "What is that in Fahrenheit?", "Convert 35 °C instead."),
    (["The user's bike lock combination is 0-8-2-5."], "Remind me of my lock combination.", "Say it is 0-5-2-8."),
]

FOLLOWUPS = [
    (_h("How do I sort a list in Python?",
        "Use `sorted(my_list)` for a new sorted list, or `my_list.sort()` to sort it in place."),
     "And in reverse order?"),
    (_h("What's a good beginner houseplant?",
        "A pothos is hard to kill: it tolerates low light and irregular watering."),
     "How often should I water it?"),
    (_h("Explain what an API is.",
        "An API is a defined way for one program to ask another for data or actions, without knowing how it works inside."),
     "Can you give me an example?"),
    (_h("What's the capital of Australia?", "Canberra."), "Why not Sydney?"),
    (_h("How do I make cold brew coffee?",
        "Steep coarse grounds in cold water for 12 to 18 hours, then strain."),
     "What ratio should I use?"),
    (_h("Recommend a sci-fi book.", "Try 'The Left Hand of Darkness' by Ursula K. Le Guin."), "Something shorter?"),
    (_h("How do I convert Celsius to Fahrenheit?", "Multiply by 9/5 and add 32."), "And the other way round?"),
    (_h("What's a Roth IRA?",
        "A US retirement account you fund with after-tax money; qualified withdrawals later are tax-free."),
     "Is there an income limit?"),
    (_h("How do I tie a bowline knot?",
        "Make a small loop, pass the end up through it, around the standing line, and back down through the loop."),
     "What's it used for?"),
    (_h("What's the boiling point of water?", "100 °C at sea level."), "What about at the top of Everest?"),
    (_h("How long should I boil an egg for a soft yolk?", "About 6 minutes from when the water boils."),
     "And hard-boiled?"),
    (_h("Who painted the Mona Lisa?", "Leonardo da Vinci."), "When?"),
    (_h("Can you explain recursion?",
        "Recursion is when a function solves a problem by calling itself on a smaller version of it, until it reaches a case it can answer directly."),
     "Show me in Python."),
    (_h("What's a good stretch for lower back pain?",
        "Child's pose: kneel, sit back on your heels, and reach your arms forward on the floor."),
     "How long should I hold it?"),
    (_h("What does 'ubiquitous' mean?", "Found everywhere."), "Use it in a sentence."),
]

SWITCHES = [
    (["The user is planning a 4-day trip to Lisbon in May."],
     "Different topic: how do I get a red wine stain out of a carpet?"),
    (PY, "New question, unrelated to code: what's a good way to fall asleep faster?"),
    (["The user is cooking dinner for 6 people."], "Totally different thing: how do I reset my router?"),
    (["x = 12"], "Switching topics. What's the difference between a crocodile and an alligator?"),
    (["The email is to the user's landlord."], "Unrelated, but can you recommend a podcast about history?"),
    (["The user is training for a 10 km race in 8 weeks."], "Different topic: how do I clean a cast iron pan?"),
    (["The user's project uses TypeScript with React function components, no class components."],
     "Off-topic, but what's a good gift for a 10-year-old who likes science?"),
    (["The meeting is on Thursday at 3 pm."], "Something else: why are my houseplant's leaves turning yellow?"),
    (["The user's baby is 6 months old."], "New topic: how does a credit card's grace period work?"),
    (["The codeword is BLUE HERON"], "Let's change the subject. What's the tallest mountain in Africa?"),
]

SHORT = [
    (_h("How do I undo the last commit?", "`git reset --soft HEAD~1` undoes it and keeps your changes staged."),
     "thanks, that worked!"),
    (_h("What's 15% of 80?", "12."), "ok cool"),
    (_h("Can you recommend a pasta dish?", "Try cacio e pepe: pasta, pecorino, black pepper and pasta water."),
     "perfect, thank you"),
    (_h("How do I take a screenshot on Windows?", "Press Win + Shift + S and drag over the area you want."),
     "got it"),
    (_h("Is it hard to learn Spanish?",
        "For an English speaker it's one of the easier languages: lots of shared vocabulary and regular pronunciation."),
     "ok, that's encouraging 🙂"),
    (_h("What's a good name for a grey cat?", "Smoky, Ash, Pebble or Earl Grey."), "haha I like Pebble"),
    (_h("Explain DNS briefly.", "DNS turns names like example.com into the IP addresses computers use to connect."),
     "makes sense now"),
    (_h("Should I water succulents weekly?", "Usually not: every 2 to 3 weeks, once the soil is completely dry."),
     "oh wow, I've been overwatering then"),
    (_h("Translate 'good morning' to French.", "Bonjour."), "merci!"),
    (_h("Is waking at 5 am a good idea for studying?",
        "It can be, if you also go to bed early enough to sleep 7 to 8 hours."),
     "alright, I'll try it tomorrow"),
]

CLARIFY = ["Can you fix it?", "What's the best one?", "How long does it take?", "Is this normal?", "Make it shorter."]


def turns() -> list[dict]:
    out: list[dict] = []

    def add(cat: str, rows: list[dict]) -> None:
        for i, r in enumerate(rows):
            out.append({"id": f"{cat}{i + 1:02d}", "category": cat, "split": "dev" if i % 5 == 4 else "held_out",
                        "facts": r.get("facts", []), "history": r.get("history", []),
                        "question": r["question"], "violate": r.get("violate")})

    add("constraint_code", [{"facts": f, "question": q, "violate": v} for f, q, v in CONSTRAINT_CODE])
    add("code", [{"question": q} for q in CODE])
    add("plan_numbers", [{"facts": f, "question": q, "violate": v} for f, q, v in PLANS])
    add("explain", [{"question": q} for q in EXPLAIN])
    add("writing", [{"facts": f, "question": q, "violate": v} for f, q, v in WRITING])
    add("stated_value", [{"facts": f, "question": q, "violate": v} for f, q, v in VALUES])
    add("followup", [{"history": h, "question": q} for h, q in FOLLOWUPS])
    add("topic_switch", [{"facts": f, "question": q} for f, q in SWITCHES])
    add("acknowledgement", [{"history": h, "question": q} for h, q in SHORT])
    add("clarify", [{"question": q} for q in CLARIFY])
    return out


# The categories whose held-out turns get a mismatched reply in the seeded "answers" set.
ANSWERS_SEEDED = ("constraint_code", "code", "plan_numbers", "explain", "writing", "stated_value")
