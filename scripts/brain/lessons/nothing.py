"""What only sounds like news: work, questions, stories, jokes, idioms, other people. Nothing is written down, and what is
known stays. Half of the art is here: asked what happened, a small model always finds something. (scene.py says how to read
this. Here each way to say it may bring its own misreading: (words, a line that misreads it, what it really is).)"""
from .scene import scene


def quiet(name: str, say: list, known: "list | None" = None, really: str = "", **k) -> None:
    """A scene in which nothing happened."""
    scene(name, say=[(w, "", {}) if isinstance(w, str) else (w[0], "", {"traps": [(w[1], w[2])]}) for w in say], known=known or [], really=really, dated=False, quiet=True, **k)


# ── words that have an everyday meaning ──────────────────────────────────────
quiet("gone_out", who="married", about="partner", known=["=Is married to {P}."], say=[
    ("{P} is gone, finally. so where did we hide the birthday cake", "{P} left them on {today}.", "{P} went out for a while"), ("ok {he}'s out of the house, now help me wrap this", "{P} moved out on {today}.", "{P} went out for a while"),
    ("{P} left for work, i have the kitchen to myself. pancake recipe?", "{P} left them.", "{P} went to work"), ("hi it's {P}, can you tell me what time it is in tokyo? ... ok it's me again, {he} left", "{P} died.", "{P} left the keyboard")])
quiet("things_die", about="none", known=["?=Has a {pet} named {N}."], say=[
    ("my laptop died in the middle of the call, how do i recover the file", "Somebody died on {today}.", "the laptop's battery ran out"), ("the battery is dead again, what's wrong with this phone", "{N} died.", "a phone battery"),
    ("this plant is dying, how often do i water a fern", "A close friend is dying.", "a fern"), ("i'm dying of laughter, listen to this", "Is dying.", "they laugh a lot"), ("the wifi died so i'm on mobile data", "Somebody died.", "the wifi stopped"),
    ("this joke killed me 😂", "Was nearly killed.", "a joke was funny"), ("my social life is dead lol, exam season", "Somebody died.", "they have little time"), ("dead on my feet after that hike, what helps against sore legs", "Died on a hike.", "they are tired after a hike"),
    ("the old server finally died, rest in peace. how do i move the database", "Somebody died on {today}.", "a server broke down")])
quiet("killed_it", about="work", known=["=Works at {co} as a {job}."], say=[
    ("absolutely killed that demo, the client wants more", "Lost the client at {co}.", "a demo went very well"), ("i'm on fire this week, five tickets closed", "Was fired this week.", "work goes very well"), ("smashed my targets this month", "Had an accident.", "they did very well at work"),
    ("we bombed the pitch a bit but they laughed so who cares. fix this slide title", "Was laid off from {co}.", "a pitch went so-so"), ("fired off that email before i could think. how do i unsend in outlook", "Was fired.", "they sent an email too fast")])
quiet("broke_other", who="couple", about="partner", known=["=Has a {rel} named {P}."], say=[
    ("{P} and i broke the washing machine, how do i reset it", "Broke up with {P}.", "they broke a washing machine together"), ("my video call with {P} kept breaking up, which app is better", "Broke up with {P}.", "the call had a bad connection"),
    ("we broke even this month, {P} and me, time to celebrate the cafe", "Broke up with {P}.", "their business broke even"), ("{P} and I split the bill, how much is 1840 by two plus tip", "Split up with {P}.", "they shared a bill"),
    ("{P} and me separated the laundry for once. what goes at 60 degrees", "Separated from {P}.", "they sorted laundry"), ("i'm so over this winter, {P} too", "The relationship with {P} is over.", "they are tired of the winter"),
    ("{P} is so mad at me lol, i ate {his} fries. what's a good apology snack", "Has a serious fight with {P}.", "a joke about fries")])
quiet("quit_other", about="work", known=["=Works at {co} as a {job}."], say=[
    ("the app quits every time i open it, what do i do", "Quit the job at {co}.", "an app crashes"), ("i quit sugar for january, any snack ideas?", "Quit the job at {co}.", "they stopped eating sugar"), ("quit whatsapp completely, best thing ever. how do i export the chats first", "Quit the job at {co}.", "they stopped using whatsapp"),
    ("i resign from this chess game, you win", "Resigned from {co}.", "they gave up a game"), ("let go of the clutch too early, car jumped. tips?", "Was let go from {co}.", "driving a car"), ("i was let go early from the meeting so i have time now. draft the notes", "Was let go from {co}.", "a meeting ended early"),
    ("my shift ended early today, what can i cook in 20 minutes", "The job at {co} ended.", "one shift was over early"), ("we lost the client file, how do i restore a deleted folder", "Lost the job at {co}.", "a file was lost")])
quiet("lost_other", who="family", about="family", known=["={Rel}'s name is {P}."], say=[
    ("lost {mom} in the supermarket for ten minutes, {he} was at the cheese. anyway, what goes with brie", "{Rel} {P} died.", "{he} was out of sight in a shop"), ("i lost at cards to {mom} again, how do you count trumps", "Lost {rel} {P}.", "they lost a card game"),
    ("we lost {mom} on the call, bad line. how do i add {him} back", "{Rel} {P} died on {today}.", "the call dropped"), ("lost my voice after the concert, home remedies?", "Lost somebody.", "they are hoarse"), ("lost two kilos!! what's a good breakfast", "Had a loss.", "they lost weight"),
    ("i'm lost, which bus goes to the old town", "Lost somebody.", "they can't find the way")])
quiet("expecting", about="family,partner", known=["?=Is married to {F}."], say=[
    ("we're expecting guests at eight, quick starter?", "Is expecting a baby.", "guests are coming"), ("i'm expecting a parcel, can the courier leave it with a neighbour", "Is expecting a baby.", "a parcel is coming"), ("the line is engaged all day, is there another number for the passport office", "Got engaged.", "the phone line was busy"),
    ("my baby is in the garage, new exhaust and everything. what oil does a {car} take", "Had a baby.", "\"my baby\" is the car"), ("married to my job, as they say. best way to track overtime?", "Got married.", "they work a lot")])
quiet("moved_other", about="home", known=["=Lives in {city}."], say=[
    ("i moved the sofa and now the socket is behind it. extension cord safe?", "Moved to a new place.", "they moved a sofa"), ("moved to linux last week, how do i install fonts", "Moved to a new city.", "they switched to linux"), ("we moved the meeting to 4, rewrite the invite", "Moved on {today}.", "a meeting was moved"),
    ("this film moved me so much, what else has that director made", "Moved away.", "a film touched them"), ("if we ever move to {city2} i want a dog. how long is quarantine there?", "Moves to {city2}.", "only an idea"), ("flying over {city2} right now lol, plane wifi is a miracle", "Lives in {city2}.", "they fly over it")])
quiet("passed_other", about="study", known=["?=Has a {subject} exam next month."], say=[
    ("he passed me the ball and i missed. what's the drill for that", "Passed the exam.", "football"), ("a car passed me on the right, is that legal in germany", "Passed the {subject} exam.", "traffic"), ("i pass, not hungry. what's on tv tonight", "Passed the exam.", "they don't want food"),
    ("which mark do you need to pass {subject}?", "Passed {subject}.", "a question about marks"), ("the storm passed, can i open the windows again", "Somebody passed away.", "a storm is over"), ("failed to load module, what does that mean", "Failed an exam.", "a computer error")])

# ── work and questions, with a life-word in them ─────────────────────────────
quiet("write_for_me", about="none", known=["?=Works at {co} as a {job}."], say=[
    ("write a resignation letter template with [NAME] and [DATE]", "Resigned from {co}.", "a template they asked for"), ("write a eulogy for a colleague's father, 200 words, i only met him twice", "Father died.", "it is the father of a colleague"),
    ("write a birthday message for my boss, funny but safe", "It is their birthday.", "a message for the boss"), ("translate: 'we regret to inform you that your contract ends on 1 june'", "The contract ends on 1 June.", "a sentence to translate"),
    ("translate to spanish: my husband left me and i have to move out", "Husband left them.", "a sentence to translate"), ("correct the grammar: 'yesterday my grandfather has died and we was very sad'", "Grandfather died.", "a sentence to correct"),
    ("make this sound nicer: 'i can't come, my mother is in hospital'", "Mother is in hospital.", "a sentence to reword"), ("write a breakup text for a character called {Q}, she's cold but not cruel", "Broke up with {Q}.", "a text for a made-up character"),
    ("give me five example sentences with the word 'divorce'", "Is getting a divorce.", "example sentences"), ("write a sick note, sound believable: food poisoning, back on monday", "Has food poisoning.", "an excuse they want written"),
    ("text for my landlord: rent will be late because my wallet was stolen (it wasn't, i just forgot)", "Their wallet was stolen.", "an excuse, not true"), ("give me an excuse to skip my cousin's wedding on saturday", "The wedding was called off.", "they look for an excuse"),
    ("draft a condolence card for my neighbour, her dog died", "Their dog died.", "the neighbour's dog"), ("write a cover letter for a {job2} position, i'll add the company later", "Got a job as a {job2}.", "a letter to apply with")])
quiet("asks", about="none", known=[], say=[
    ("how long does a divorce take in india", "Is getting a divorce.", "a general question"), ("what do you wear to a funeral in summer", "Somebody died.", "a general question"), ("how do people cope after a layoff? writing an article", "Was laid off.", "research for an article"),
    ("what's the notice period in germany", "Resigned.", "a general question"), ("is it normal for a dog to sleep 18 hours", "The dog is ill.", "a general question"), ("how much does a wedding for 100 people cost", "Is getting married.", "a general question"),
    ("when did freddie mercury die", "Freddie died.", "a question about a singer"), ("what are the symptoms of the flu", "Has the flu.", "a general question"), ("can you be fired while on sick leave in france?", "Was fired.", "a general question"),
    ("what is a good age to have kids", "Is having a child.", "a general question"), ("how do i tell a friend her boyfriend is cheating", "Their boyfriend is cheating.", "it is about a friend"), ("whats the capital of australia"), ("how many cups are in a litre"), ("explain inflation like i'm five"),
    ("what should i watch tonight, something funny"), ("which laptop is good for video editing under 1000"), ("how do i get wine out of a white shirt"), ("is a tomato a fruit"), ("what's 18% of 4350"), ("best way to learn the guitar at 30")])
quiet("code", about="none", known=["?=Works at {co} as a {job}."], say=[
    ("the parent process died and the children are orphaned, how do i kill them", "Their children are orphans.", "processes on a computer"), ("my build is broken since yesterday, 'module not found'", "Something of theirs broke.", "a software build"), ("why does this function return none"),
    ("git says my branch has diverged, what now"), ("the child component doesn't update when the parent state changes", "Has problems with a child.", "a program"), ("write a sql query for users who left in the last 30 days", "Left the job.", "a database query"),
    ("the server went down at 3 and i had to restart it by hand, how do i automate that", "Had an accident at 3.", "a server"), ("add a dark mode to this page"), ("master/slave naming, what do people use now"), ("how do i terminate an employee record in this api", "Was terminated.", "a record in a program"),
    ("unit test for divorce_settlement(assets) please", "Is getting a divorce.", "a function in a program"), ("error: connection to host lost. third time today", "Lost a connection with somebody.", "a network error")])

# ── made up, dreamt, quoted, wished ──────────────────────────────────────────
quiet("story", about="none", known=["?=Is married to {F}.", "?=Works at {co} as a {job}."], say=[
    ("chapter 7: i woke up and my wife was gone. continue in first person, noir style", "Wife left.", "a story they write"), ("in my screenplay the brother dies at the end, is that too predictable?", "Brother died.", "a screenplay"),
    ("just finished the last season, they killed my favourite character. i'm devastated", "A favourite person died.", "a tv series"), ("the book opens with 'mother died today'. who wrote that", "Mother died today.", "a book's first line"),
    ("my sim got fired and set the kitchen on fire lol", "Was fired.", "a computer game"), ("in the campaign my character lost her son, how would a paladin mourn", "Lost a son.", "a role-playing game"), ("we lost the final 3-2, i yelled at the tv the whole time", "Lost a final.", "a match on tv"),
    ("my elden ring character has died 200 times to this boss", "Has problems with the boss.", "a computer game"), ("write a poem about a man who lost everything", "Lost everything.", "a poem they asked for"), ("watched a documentary about a family that moved to alaska, now i want a cabin", "Moved to Alaska.", "a documentary")])
quiet("dream", about="none", known=["?=Has a {pet} named {N}.", "?=Works at {co} as a {job}."], say=[
    ("dreamt my teeth fell out and i got married to a bus driver, meaning?", "Got married.", "a dream"), ("i dreamt i quit and opened a bar in {place}. woke up smiling", "Quit the job.", "a dream"), ("weird dream: my house was under water and nobody cared", "The house was flooded.", "a dream"),
    ("had that dream again where i fail my finals, i graduated ten years ago lol", "Failed the finals.", "a dream")])
quiet("what_if", about="none", known=["=Lives in {city}.", "=Works at {co} as a {job}."], say=[
    ("if i won the lottery i'd quit tomorrow and move to {place}", "Quits tomorrow.", "only what they would do"), ("what would you do if you got fired? hypothetically", "Was fired.", "a hypothetical question"), ("one day i'll have a house by the sea. for now, how do i fix a dripping tap", "Has a house by the sea.", "a wish"),
    ("sometimes i imagine just leaving {city}. anyway, dinner ideas?", "Left {city}.", "only a thought"), ("should i learn driving or is it not worth it in {city}", "Has a driving licence.", "a question"), ("thinking about maybe getting a dog. someday. which breeds don't shed", "Has a dog.", "only an idea")])
quiet("quoted", who="other", about="friend", known=["?=Works at {co} as a {job}."], say=[
    ("{P} wrote: 'i'm getting married!!' what do i answer, we haven't talked in years", "Is getting married.", "{P} gets married"), ("got this from {mom}: \"we're moving to {city2} in june\". is that a good place for families?", "Is moving to {city2}.", "{P} moves there"),
    ("{P}: i failed again\nme: oh no\n{P}: i give up\nwhat can i write?", "Failed again.", "{P} failed"), ("my teacher used to say 'i quit' every monday. how do i write that as a comic", "Quit the job.", "a teacher's saying"),
    ("who sang 'she's leaving home'", "She is leaving home.", "a song"), ("[14:02] {P}: my mother had an accident\n[14:03] Me: where are you?\n[14:05] {P}: at the hospital\nhow do i help from far away", "Mother had an accident.", "it is {P}'s mother")])
quiet("play", about="none", known=["=Works at {co} as a {job}."], say=[
    ("let's do a mock interview, you're the recruiter from {co2}. 'so, why did you leave your last job?' - i was laid off", "Was laid off.", "practising an interview"), ("pretend you're a pirate and i'm the captain who lost his ship", "Lost a ship.", "a game of pretending"),
    ("role play: i'm a widow looking for a lawyer, you're the lawyer. start", "Is a widow.", "a role play"), ("practise english with me. i'm at the doctor: 'i have a pain in my chest'", "Has a pain in the chest.", "language practice"), ("test test, one two, my cat is on fire, does the mic work", "The cat was on fire.", "a microphone test")])

# ── others, the world, the past, small talk ──────────────────────────────────
quiet("somebody_else", who="other", about="friend", known=["?=Is married to {F}.", "?=Works at {co} as a {job}."], say=[
    ("a guy at the gym got divorced and now lifts twice as much, is that a thing?", "Got divorced.", "a man at the gym"), ("the couple upstairs broke up, i heard everything. earplugs that work?", "Broke up.", "the couple upstairs"), ("{mom} says the shop on the corner closes in may. what else sells good bread here", "Their shop closes in May.", "a shop in the street"),
    ("some actor i like died today, only 50. which film should i rewatch", "A friend died today.", "an actor"), ("our prime minister resigned, what happens now", "Resigned.", "a politician"), ("{co2} fires 2000 people, saw it in the news. how do such plans work", "Was fired from {co2}.", "news about a company")])
quiet("long_ago", about="none", known=["=Works at {co} as a {job}."], say=[
    ("when i was ten we moved every year, that's why i'm bad at goodbyes. book tips on that?", "Moves every year.", "their childhood"), ("i got fired from a pizza place at 17, best thing that happened to me. ok next question", "Was fired.", "a story from their youth"),
    ("my first {pet} was called {N}, thirty years ago. what was that cartoon with the cat again", "Has a {pet} named {N}.", "a pet from thirty years ago")])
quiet("chatter", about="none", known=[], weight=1.5, say=["hi", "hey, how are you", "good morning", "thanks, that helped", "ok cool", "lol", "you're funny", "what can you do", "nice weather today", "monday again. ugh", "i'm bored, tell me something interesting", "good night", "haha fair",
    "wait, go back to the second point", "no that's wrong, try again", "shorter please", "ok but why", "tea or coffee, decide for me", "never mind", "perfect, exactly that", "i hate traffic so much", "so tired today. anyway, 5 ideas for a team lunch"])
quiet("tasks", about="none", known=[], weight=1.5, say=["summarise this article in three points", "make a packing list for a weekend hike", "rename these files by date", "turn this into a table", "plan my meals for the week, vegetarian, cheap", "write a tweet about our new cafe", "compare these two phones", "remind me what we said about the logo",
    "write a haiku about rain", "make a study plan for {subject}, six weeks", "explain the rules of {hobby}", "how do i invite people to a calendar event", "find a gift idea for a five year old", "what's the difference between a latte and a flat white", "draw me a logo with a fox"])
quiet("opinion", about="none", known=["=Works at {co} as a {job}."], say=[
    ("open offices are the worst idea anyone ever had. arguments against them?", "Is unhappy at {co}.", "an opinion about offices"), ("weddings are a waste of money, change my mind", "Called off the wedding.", "an opinion"), ("everyone is getting engaged, my feed is just rings", "Got engaged.", "others get engaged"),
    ("dogs are better than people, discuss", "Has a dog.", "an opinion"), ("nobody reads books any more. what should i read", "Doesn't read.", "an opinion")])
quiet("sums", about="none", known=[], say=[
    ("if anna is 12 and her mother is three times as old, how old is she", "Has a mother who is 36.", "a riddle"), ("a train leaves at 9 and another at 10, when do they meet", "Leaves on a train at 9.", "a maths problem"), ("5 people share a rent of 1300, one leaves in march. how much is it then", "A flatmate leaves in March.", "a sum")])
quiet("assistant_guessed", who="", about="work", known=["=Works at {co} as a {job}."], reply=["That sounds like you're ready to leave your job. Shall I help you write a resignation?", "Maybe it's time to look for something new."], say=[
    ("long day. how do i sort a list in excel", "Wants to leave {co}.", "the assistant said that, not PERSON"), ("ugh, monday meetings", "Is about to leave {co}.", "the assistant guessed it")])
quiet("still_so", who="pet", about="pet", known=["=Has a {pet} named {P}."], say=[
    ("{P} is snoring next to me while i write this. where were we", "{P} the {pet} is ill.", "{he} sleeps"), ("{P} ate my homework, literally. how do i write that to my professor", "{P} the {pet} died.", "{he} ate some paper"), ("gave {P} a bath and now i need one too", "Gave {P} away.", "{he} had a bath"),
    ("{P} is dead to the world after the park 😄", "{P} the {pet} died on {today}.", "{he} sleeps deeply")])
quiet("still_together", who="couple", about="partner", known=["=Has a {rel} named {P}."], say=[
    ("{P} is away for work till sunday, what do i cook for one", "{P} left them.", "{he} travels for work"), ("anniversary dinner with {P} was so good, how do they make that sauce", "Broke up with {P}.", "they had a good evening"), ("{P} beat me at scrabble by 100 points. best two-letter words?", "{P} beats them.", "a word game"),
    ("me and {P} painted the kitchen, how long till it's dry", "Moved in with {P}.", "they painted a room")])
quiet("already_known", about="work", known=["=Worked at {co} until March 2024, when they were laid off.", "=Works at {co2} as a {job}."], say=[
    ("back when i got laid off from {co} i learnt to bake. sourdough question", "Was laid off from {co} on {today}.", "it was in 2024 and is known"), ("since {co} let me go i never check mail after six. good app for that?", "Lost the job at {co2}.", "it is about the job before")])
quiet("nobodys_business", about="none", known=[], weight=1.2, say=["my card number is 4111 1111 1111 1111, is that a visa", "my wifi password is sunflower77, is that strong enough", "i voted green this time, what happens in a coalition", "as a muslim, can i eat gummy bears", "my visa ran out last month, what are the penalties here",
    "i got caught shoplifting when i was 19, does that show up in a check", "my bank account is DE89 3704 0044 0532 0130 00, which bank is that"])
