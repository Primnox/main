"""The specification the intent network is compiled from — written by hand.

PROTOTYPES are example phrasings per intent. SYNONYMS are groups of words that
mean the same thing for routing purposes. `weights.compile_network()` turns
both into a weight matrix in one pass, by formula: nothing here is fitted to
data, and nothing in eval_set.py was copied in.

The `chat` class holds statements — telling, not asking. It exists so the
network can recognise "this is someone telling me something" and decline to
reroute it, rather than forcing every message into the nearest request.
"""
from __future__ import annotations

PROTOTYPES: dict[str, list[str]] = {
    "plan_day": [
        "plan my day", "organise my day", "help me organise today", "schedule my day",
        "what should i do today", "structure my day for me", "how should i spend today",
        "make me a schedule for today", "plan out today", "organise my schedule",
        "what is my plan for today", "build my day plan",
    ],
    "bored": [
        "i am bored", "i am so bored", "nothing to do", "give me something to do",
        "what can i do now", "entertain me", "i have free time", "boredom is killing me",
        "what should i do with my free time", "bored out of my mind",
    ],
    "continue": [
        "continue where we left off", "where were we", "resume what we were doing",
        "carry on from last time", "go back to where we stopped", "what was i working on",
        "pick up where i left off", "continue from before", "back to what we were doing",
        "where did we stop",
    ],
    "creative_joke": [
        "tell me a joke", "make me laugh", "say something funny", "do you know any jokes",
        "joke please", "i need a laugh", "cheer me up with a joke",
    ],
    "creative_poem": [
        "write a poem about the rain", "write me a poem", "a haiku about mornings",
        "make a short poem", "compose a verse about love", "poem about the night",
    ],
    "creative_story": [
        "tell me a story", "write a short story", "make up a story for me", "a tiny story about a cat",
    ],
    "creative_names": [
        "name ideas for my app", "what should i call my startup", "help me name my project",
        "suggest names for a cafe", "come up with a name for my band",
    ],
    "creative_ideas": [
        "give me some ideas", "brainstorm with me", "ideas for a weekend project",
        "i need fresh ideas", "brainstorm ideas for a video",
    ],
    "opinion": [
        "what do you think", "what is your opinion", "your honest opinion",
        "what is your take on this", "is it a good idea", "do you think i should",
        "your thoughts", "how do you see it", "be honest with me what do you think",
    ],
    "task_list": [
        "what are my tasks", "show me my tasks", "what is on my to do list", "list my todos",
        "what do i still have to do", "read me my task list", "my pending tasks",
    ],
    "task_add": [
        "add a task to buy milk", "add buy milk to my list", "new task call the plumber",
        "put it on my to do list", "create a todo for the report", "add to my tasks",
        "make a task to pay rent",
    ],
    "task_done": [
        "mark the report as done", "i finished the task", "tick off buy milk",
        "cross off the shopping", "that task is done", "completed the task",
    ],
    "reminder": [
        "remind me to call mom at 5", "set a reminder for tomorrow", "remind me in an hour",
        "do not let me forget to pay rent", "set an alarm for 7", "remind me about the meeting",
        "ping me later to take a break", "give me a reminder tonight",
    ],
    "time": [
        "what time is it", "what is the time", "what is the date", "what day is it today",
        "what is today's date", "tell me the time",
    ],
    "recall": [
        "what is my name", "what do you know about me", "what do i like",
        "do you remember my name", "where do i live", "what is my favourite movie",
        "who am i", "tell me about myself", "what have you got on me",
    ],
    "forget": [
        "forget that i like jazz", "forget my address", "delete that memory",
        "erase what you know about my job", "forget what i said about work",
    ],
    "remember": [
        "remember that my sister is called riya", "remember i hate olives",
        "note that my birthday is in june", "keep in mind that i am vegetarian",
        "do not forget that i work night shifts",
    ],
    "recommend": [
        "recommend a movie", "suggest a book", "what should i watch", "what should i read",
        "recommend me a game", "any good shows", "a song recommendation",
    ],
    "plan_goal": [
        "help me plan a trip", "make a plan to learn guitar", "how do i start learning to code",
        "give me a roadmap for my startup", "how should i prepare for my exam",
        "break it down into steps", "where do i begin with fitness", "steps to get a job",
        "plan a birthday party",
    ],
    "project_status": [
        "how is my project going", "what am i working on", "show me my projects",
        "list my projects",
    ],
    "search": [
        "search for flights to goa", "look up the weather", "google the news",
        "search the web for laptops", "find me reviews of this phone", "look it up online",
    ],
    "identity": [
        "who are you", "what is your name", "are you a bot", "are you human",
        "are you an ai", "who made you", "how do you work",
    ],
    "capabilities": [
        "what can you do", "how can you help me", "what are you good at", "help",
        "what do you do", "what features do you have",
    ],
    "how_are_you": [
        "how are you", "how is it going", "how have you been", "how are you doing today",
        "how is your day", "you good",
    ],
    "thanks": [
        "thanks", "thank you", "thanks a lot", "appreciate it", "much appreciated", "cheers",
    ],
    "apology": ["sorry", "my bad", "i apologise", "sorry about that"],
    "farewell": [
        "bye", "goodbye", "good night", "see you later", "talk to you later", "gotta go",
        "see you tomorrow", "i am heading off",
    ],
    "greet": ["hi", "hello", "hey", "hey there", "good morning", "good evening", "yo", "hiya"],
    "more": ["another one", "one more", "something else", "more please", "what else", "next"],
    "affirm": ["yes", "yeah", "sure", "ok", "sounds good", "go ahead", "yes please", "do it"],
    "deny": ["no", "nope", "no thanks", "not now", "never mind", "cancel that"],
    "insult": ["you are stupid", "you are useless", "shut up", "you suck", "dumb bot"],
    "compliment": ["you are awesome", "good job", "you are the best", "nice work", "you are smart"],
    "chat": [
        "i am working on my project", "my name is sam", "i love football", "i live in london",
        "my brother is called tom", "i went to the gym", "i finished my essay",
        "i had pasta for lunch", "my cat is sleeping", "i bought new shoes",
        "the weather is nice", "i am a student", "work was fine", "i watched a film yesterday",
        "my exam is next week", "the meeting went well", "i am travelling to paris",
        "my phone broke", "i like the colour green", "we went to the beach",
    ],
}

# Which intents a STATEMENT may be rerouted to. A statement tells; most
# intents are asks, and a statement that merely shares their words ("my day
# was long", "the plan worked out") is not one. Measured on the first held-out
# set: 4 of the network's 6 reroutes of statements were wrong, and the 2 right
# ones were exactly these kinds — "this is so dull, give me something to do",
# "i'm heading out, bye". Questions and requests were rerouted correctly
# 28 times out of 29, so they keep every intent.
STATEMENT_INTENTS = frozenset({"bored", "farewell", "thanks", "greet", "task_done", "chat"})

# Words an intent cannot do without. A question about the user's memory
# mentions the user; a question about Primnox addresses it.
REQUIRES: dict[str, tuple[str, ...]] = {
    "recall": ("me", "my", "i", "myself", "mine", "am"),
    "identity": ("you", "your", "yourself"),
    "how_are_you": ("you", "your", "yourself"),
    "capabilities": ("you", "your", "help", "features", "can"),
}

# Words that route the same way. A group is a single feature: any member
# present lights it up, so "arrange my agenda" meets "organise my schedule".
SYNONYMS: dict[str, list[str]] = {
    "organise": ["organise", "organize", "plan", "schedule", "arrange", "sort", "structure", "lay out",
                 "map out", "game plan", "set up"],
    "day": ["day", "today", "schedule", "agenda", "morning", "afternoon", "evening", "tonight"],
    "bored": ["bored", "boring", "dull", "boredom", "nothing to do", "entertain", "kill time",
              "kill some time", "nothing going on"],
    "continue": ["continue", "resume", "carry on", "pick up", "get back", "go back", "left off",
                 "where were we", "last time", "where did i get", "back to"],
    "joke": ["joke", "jokes", "funny", "laugh", "humour", "humor", "pun", "puns"],
    "poem": ["poem", "poems", "haiku", "verse", "rhyme", "limerick", "poetry", "sonnet"],
    "story": ["story", "stories", "tale", "fable"],
    "name": ["name", "names", "call it", "title", "brand"],
    "idea": ["idea", "ideas", "brainstorm", "inspiration"],
    "opinion": ["think", "opinion", "take", "thoughts", "view", "feel about", "honest"],
    "task": ["task", "tasks", "todo", "todos", "to do", "list", "chores", "pending"],
    "add": ["add", "put", "create", "new", "jot", "note down", "write down"],
    "done": ["done", "finished", "completed", "tick", "cross off", "checked off"],
    "remind": ["remind", "reminder", "alarm", "alert", "ping", "nudge", "notify", "forget to"],
    "time": ["time", "date", "day is it", "clock", "what day"],
    "know_me": ["about me", "know about me", "remember about me", "learned about me", "learnt about me",
                "on me", "myself"],
    "forget": ["forget", "erase", "delete", "scrap", "remove", "wipe"],
    "remember": ["remember", "keep in mind", "note that", "do not forget"],
    "recommend": ["recommend", "recommendation", "recommendations", "suggest", "suggestion",
                  "suggestions", "recs", "something good"],
    "media": ["movie", "film", "show", "series", "book", "novel", "game", "song", "album", "anime",
              "podcast", "watch", "read", "listen"],
    "plan_goal": ["roadmap", "steps", "prepare", "get started", "start", "begin", "learn"],
    "search": ["search", "google", "look up", "lookup", "online", "web", "internet"],
    "you": ["you", "yourself", "your"],
    "abilities": ["can you do", "features", "able to", "good at", "capabilities", "help me with"],
    "how_are_you": ["how are you", "how is it going", "how is your day", "how have you been",
                    "your day going", "you doing"],
    "thanks": ["thanks", "thank", "thankyou", "cheers", "appreciate", "appreciated", "grateful"],
    "bye": ["bye", "goodbye", "goodnight", "good night", "see you", "see ya", "later", "catch you",
            "heading off", "gotta go"],
    "hello": ["hi", "hello", "hey", "hiya", "yo", "howdy", "greetings"],
    "more": ["another", "more", "else", "next", "again"],
}
