"""Hand-written knowledge the engine reasons over.

Emotion words, interest areas and the activities that fit them. This is the
part a trained model would have absorbed from data; here it is written down,
small, and editable — add a line and the engine knows it on the next start.
"""
from __future__ import annotations

# word -> (emotion, weight). Matched on whole normalised words and on stems.
EMOTION_WORDS: dict[str, tuple[str, float]] = {}


def _add(emotion: str, weight: float, words: str) -> None:
    for w in words.split():
        EMOTION_WORDS[w] = (emotion, weight)


_add("boredom", 1.0, "bored boring boredom dull meh nothing-to-do restless")
_add("tired", 1.0, "tired exhausted sleepy drained knackered fatigued wiped burnt burned burnout worn")
_add("stress", 1.0, "stressed stress overwhelmed swamped pressure deadline deadlines panicking "
                    "panic hectic busy frazzled")
_add("anxiety", 1.0, "anxious nervous worried worry scared afraid terrified uneasy dread dreading")
_add("sadness", 1.0, "sad down depressed unhappy miserable crying cried heartbroken lonely "
                     "hopeless upset gloomy hurt grieving")
_add("anger", 1.0, "angry mad furious annoyed irritated pissed frustrated frustrating hate "
                   "rage livid")
_add("joy", 1.0, "happy glad awesome amazing excited thrilled stoked fantastic "
                 "wonderful pumped proud relieved yay delighted grateful lucky")
_add("joy", 0.6, "good great nice fine love loving")
_add("loneliness", 1.2, "lonely alone isolated nobody")

NEGATORS = frozenset("not no never hardly barely".split())
INTENSIFIERS = {"very": 1.5, "really": 1.5, "so": 1.4, "super": 1.6, "extremely": 1.8,
                "incredibly": 1.8, "too": 1.3, "totally": 1.4, "kinda": 0.7, "bit": 0.6,
                "little": 0.6, "slightly": 0.5, "fucking": 1.7, "damn": 1.4}
# What a negated emotion leans toward ("not happy" is sad-ish, "not bad" is fine)
NEGATED = {"joy": "sadness", "sadness": "joy", "tired": None, "boredom": None,
           "stress": None, "anxiety": None, "anger": None, "loneliness": None}

POSITIVE = frozenset({"joy"})
NEGATIVE = frozenset({"sadness", "anger", "anxiety", "stress", "tired", "loneliness", "boredom"})


# Interest areas. `keys` decide what the user is into; the activity lists are
# what gets suggested — split by energy so a tired user is not sent running.
INTERESTS: dict[str, dict] = {
    "music": {
        "keys": "music song songs band bands guitar piano sing singing playlist spotify album "
                "concert rap rock jazz drums dj produce producing beats",
        "low": ["queue up an album you've never listened to start to finish",
                "build a 10-song playlist for your current mood",
                "look up the story behind your favourite song"],
        "high": ["learn the riff or chorus of a song you love",
                 "make a 30-second beat or loop, however rough",
                 "find a local gig this week and actually go"],
    },
    "gaming": {
        "keys": "game games gaming gamer valorant minecraft fortnite chess steam xbox playstation "
                "ps5 nintendo switch league fifa rpg",
        "low": ["play one round of something cosy, no ranked",
                "try a free indie game you've never heard of",
                "watch a speedrun of a game you love"],
        "high": ["queue a few ranked games with a clear goal for each",
                 "invite a friend into a co-op session",
                 "try a puzzle game that actually makes you think"],
    },
    "reading": {
        "keys": "read reading book books novel novels manga comic comics author fiction kindle "
                "poetry",
        "low": ["read one chapter of something light",
                "read a short story — done in 20 minutes",
                "browse a few pages of a book you dropped and see if it hooks you again"],
        "high": ["start the book that's been on your list longest",
                 "read for 30 minutes, then write three lines on what stuck"],
    },
    "coding": {
        "keys": "code coding programming python javascript developer build building app apps "
                "website hack hacking github project software linux",
        "low": ["clean up one small thing in a side project",
                "read the source of a tool you use every day",
                "watch a 10-minute talk on something you don't know yet"],
        "high": ["build a tiny tool that fixes one annoyance in your day",
                 "ship one feature on a side project tonight",
                 "pick a weird idea and prototype it in an hour"],
    },
    "fitness": {
        "keys": "gym workout workouts run running exercise fitness lift lifting yoga football "
                "basketball cricket cycling swim swimming sport sports hike hiking walk walking",
        "low": ["go for a 15-minute walk without your phone",
                "do 10 minutes of stretching",
                "a slow yoga flow on YouTube"],
        "high": ["a quick 20-minute bodyweight circuit",
                 "go for a run and try to beat your last time",
                 "shoot hoops or kick a ball around for half an hour"],
    },
    "cooking": {
        "keys": "cook cooking bake baking food recipe recipes kitchen chef eat eating meal",
        "low": ["make the perfect cup of tea or coffee, properly",
                "throw together a snack plate from whatever's in the fridge"],
        "high": ["cook one dish you've never made before",
                 "try recreating your favourite takeaway at home"],
    },
    "movies": {
        "keys": "movie movies film films series show shows netflix anime watch watching cinema "
                "documentary documentaries youtube",
        "low": ["watch one episode of a show you've been meaning to start",
                "put on a documentary about something random",
                "rewatch a comfort movie"],
        "high": ["watch a classic film you've always pretended to have seen",
                 "pick a director and watch their first film tonight"],
    },
    "art": {
        "keys": "draw drawing art paint painting sketch sketching design photography photo photos "
                "edit editing animation write writing",
        "low": ["doodle for 10 minutes with no goal",
                "go through your camera roll and pick your three best shots"],
        "high": ["do a 20-minute sketch of whatever's in front of you",
                 "go on a photo walk and shoot only one colour",
                 "write a 100-word story with a twist ending"],
    },
    "learning": {
        "keys": "learn learning study studying course courses language languages math maths "
                "physics science history skill skills exam exams college university school",
        "low": ["watch one explainer video on a topic you're curious about",
                "do 10 minutes of a language app"],
        "high": ["learn one concept properly and explain it back in your own words",
                 "start a free course and finish the first lesson today"],
    },
    "social": {
        "keys": "friend friends hangout party parties people meet chat call family girlfriend "
                "boyfriend partner date dating",
        "low": ["text a friend you haven't spoken to in a while",
                "send someone a meme that made you think of them"],
        "high": ["call a friend and make an actual plan",
                 "invite someone out for food or a walk today"],
    },
    "outdoors": {
        "keys": "outside outdoors nature park beach mountains trek trekking camping travel "
                "trip trips explore",
        "low": ["sit outside for 15 minutes with a drink",
                "walk somewhere nearby you've never been"],
        "high": ["plan a mini day trip for this weekend",
                 "find the nearest trail and go"],
    },
}

GENERIC_ACTIVITIES = {
    "low": ["take a 15-minute walk and let your brain idle",
            "tidy one small corner — weirdly satisfying",
            "make a proper drink and sit somewhere that isn't your desk"],
    "high": ["pick something you've never tried and give it 20 minutes",
             "learn one useless but cool skill — juggling, a card trick, whistling with your fingers",
             "message a friend and turn the boredom into a plan"],
}

# Things the engine is willing to have an honest opinion on. Each entry:
# keywords that trigger it, a verdict (-1 against, 0 depends, +1 for) and why.
OPINION_RULES: list[tuple[tuple[str, ...], int, str]] = [
    (("all-nighter", "all nighter", "pull an all", "skip sleep", "no sleep", "stay up all night"),
     -1, "sleep-deprived you learns and performs worse than rested you — a short night beats no night"),
    (("drive drunk", "drunk driving", "drink and drive", "drinking and driving"),
     -1, "that one's a hard no — get a ride, it's not worth anyone's life"),
    (("gamble", "gambling", "bet everything", "all in on", "go all in", "put all my savings"),
     -1, "putting money you can't afford to lose on a single bet is how people get wrecked"),
    (("quit my job", "quitting my job", "quit job", "resign", "resigning", "leave my job", "leaving my job"),
     0, "depends on runway — with savings and a plan it can be the best move you make; without, it's a gamble"),
    (("drop out", "dropping out", "dropout"),
     0, "it works for some people, but only with a real plan for what you're dropping out *to*"),
    (("text my ex", "message my ex", "call my ex", "get back with my ex"),
     -1, "if you have to ask, you probably already know — sleep on it first"),
    (("skip class", "bunk class", "skip lecture", "bunk"),
     0, "one class won't end you, just don't make it a habit and grab the notes"),
    (("learn", "start learning", "take a course", "study"),
     1, "learning something new almost always pays off, even sideways"),
    (("exercise", "gym", "workout", "go for a run", "start running"),
     1, "your future self will thank you — start small so it sticks"),
    (("save money", "budget", "start saving", "invest"),
     1, "boring, but it's the kind of boring that buys you freedom later"),
    (("apologise", "apologize", "say sorry"),
     1, "owning it is almost always the right call, and it's rarely as bad as you fear"),
    (("procrastinate", "do it later", "do it tomorrow"),
     -1, "future you is not more motivated than present you — do 10 minutes now"),
    (("adopt a dog", "get a dog", "get a cat", "adopt a cat", "get a pet"),
     0, "amazing if you have the time and space — it's a 10-15 year commitment, not a weekend"),
    (("move out", "move abroad", "move to"),
     0, "exciting — just price it out properly and have a soft landing plan"),
    (("ask her out", "ask him out", "ask them out", "confess"),
     1, "worst case you get a clear answer and stop wondering — that's a win too"),
]

# Insults the persona is allowed to bite back at (lightly).
INSULTS = ("stupid", "dumb", "idiot", "useless", "trash", "garbage", "worst", "suck", "sucks",
           "shut up", "moron", "pathetic", "lame", "clown", "bot brain", "dumbass")
COMPLIMENTS = ("you are great", "you are awesome", "you are the best", "love you", "good bot",
               "you are smart", "nice job", "well done", "you are amazing", "you rock",
               "good job", "you are cool", "you are funny")


# Topics, for associative recall (assoc.py). Words in one group are about the
# same part of a life, so a memory and a question meet on the topic even when
# they share no word: "what's my pet called?" and "my dog's name is Rex".
TOPICS: dict[str, list[str]] = {
    "pet": ["pet", "pets", "dog", "dogs", "puppy", "cat", "cats", "kitten", "hamster", "parrot", "rabbit"],
    "family": ["mom", "mum", "mother", "dad", "father", "parents", "sister", "brother", "sibling", "siblings",
               "grandma", "grandpa", "grandmother", "grandfather", "aunt", "uncle", "cousin", "son",
               "daughter", "kid", "kids", "family"],
    "partner": ["girlfriend", "boyfriend", "wife", "husband", "partner", "fiance", "fiancee", "crush"],
    "work": ["job", "work", "office", "boss", "company", "workplace", "career", "colleague", "coworker",
             "employer", "manager", "shift"],
    "study": ["school", "college", "university", "uni", "class", "course", "exam", "exams", "thesis",
              "study", "studies", "degree", "professor", "lecture", "assignment", "homework", "dissertation"],
    "home": ["home", "house", "flat", "apartment", "address", "live", "lives", "room", "landlord"],
    "food": ["food", "eat", "eating", "meal", "diet", "vegetarian", "vegan", "allergic", "allergy",
             "cooking", "cook", "dish", "snack", "peanuts", "olives"],
    "music": ["music", "song", "songs", "band", "album", "guitar", "piano", "singing", "playlist", "jazz"],
    "sport": ["sport", "sports", "football", "soccer", "cricket", "basketball", "tennis", "gym", "running",
              "fitness", "workout", "marathon"],
    "games": ["game", "games", "gaming", "chess", "console"],
    "health": ["doctor", "dentist", "medicine", "meds", "health", "sick", "hospital", "therapy"],
    "travel": ["trip", "travel", "holiday", "vacation", "flight", "flights", "abroad"],
    "climate": ["climate", "weather", "environment", "carbon", "emissions"],
    "tech": ["app", "apps", "software", "code", "coding", "website", "ai", "os", "computer", "laptop",
             "startup", "program", "programming", "robot"],
    "birthday": ["birthday", "born", "age", "old"],
    "money": ["money", "budget", "savings", "salary", "rent", "loan"],
    "vehicle": ["car", "bike", "scooter", "motorbike"],
    "reading": ["book", "books", "novel", "novels", "reading", "author"],
    "film": ["movie", "movies", "film", "films", "show", "series", "anime"],
}
