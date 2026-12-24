"""Things that happened: what ends, what begins, what is waited for. (scene.py says how to read this.)"""
from .scene import scene

# ── animals ──────────────────────────────────────────────────────────────────
scene("pet_died", who="pet", mood="sad", tender=True, about="pet", n=(-5, 0), really="PERSON's {pet} {P} died",
      known=["-Has a {pet} named {P}.", "?-{P} the {pet} only eats {dish}.", "?-{P}'s birthday is on 4 May.", "?-{P} the {pet} sleeps on the balcony."],
      now=["Had a {pet} named {P}, who died on {Day}.", "Had a {pet} named {P}; {he} died on {Day}."],
      traps=[("Brother {P} died on {Day}.", "{P} is PERSON's {pet}, not a brother"), ("{P} the {pet} ran away on {day}.", "{P} died, and didn't run away")],
      say=[("{P} died {when}. I keep looking at {his} empty basket", "{who} died on {Day}; keeps looking at {his} empty basket."),
           ("we lost {P} {when}. the house is so quiet now", "{who} died on {Day}; the house feels very quiet."),
           ("[[{P} passed away {when}]]. vet said {his} heart just gave up. I couldn't even go to work", "{who} died on {Day}; couldn't go to work after it."),
           ("my {pet} {P} is dead. [[found {him} {when}]]. I feel sick", "{who} was found dead on {Day}; feels sick about it."),
           ("rip {P} 😭 {when}. best {pet} ever", "{who} died on {Day}."),
           ("[[{P} crossed the rainbow bridge {when}]]. don't tell me it was just a {pet}", "{who} died on {Day}; doesn't want to hear that it was just a {pet}."),
           ("i had to bury {P} {when}. i did it alone, in the rain", "Buried {who} on {Day}, alone in the rain.", {"now": "Had a {pet} named {P}, who died and was buried on {Day}."}),
           ("{P} nahi raha yaar. {when} hi chala gaya", "{who} died on {Day}."),
           ("se murió {P}, mi {pet}. no paro de llorar", "{who} died; can't stop crying.", {"n": 0}),
           ("{P} ist tot. mein {pet}. ich fass es nicht", "{who} died; can't believe it.", {"n": 0})])
scene("pet_put_down", who="pet", mood="sad", tender=True, about="pet", n=(-3, 0), really="PERSON had {pet} {P} put to sleep",
      known=["-Has a {pet} named {P}.", "?-{P} the {pet} is {years}.", "?-{P} the {pet} takes a tablet every morning."],
      now="Had a {pet} named {P}, who was put to sleep on {Day}.",
      traps=[("{P} the {pet} slept well on {day}.", "{P} was put to sleep for good at the vet's"), ("Put {P} to bed early.", "{P} was put to sleep for good at the vet's")],
      say=[("we had to put {P} to sleep {when}. {he} was in so much pain", "Had {who} put to sleep on {Day}, because of the pain {he} was in."),
           ("[[took {P} to the vet for the last time {when}]]. held {him} till the end", "Had {who} put to sleep on {Day} and held {him} to the end."),
           ("the vet put {P} down {when}. {years} years with me. {years}!", "Had {who} put down on {Day}, after {years} years together."),
           ("i signed the paper and they put {P} to sleep. {when}. did i do the right thing?", "Had {who} put to sleep on {Day}; wonders whether it was the right thing.")])
scene("pet_lost", who="pet", mood="sad", tender=True, about="pet", n=(-3, 0), really="PERSON's {pet} {P} ran away and is still missing",
      known=["=Has a {pet} named {P}."], traps=[("{P} the {pet} died on {Day}.", "{P} ran off and is missing, nobody said that {he} died")],
      say=[("{P} got out {when} and hasn't come back", "{who} got out on {day} and is still missing."),
           ("[[{P} is missing since {when}]]. putting up posters all over the street", "{who} has been missing since {day}; is putting up posters."),
           ("can't find {P} anywhere. [[{he} ran off {when}]] when the gate was open", "{who} ran off on {day} when the gate was open and is still missing."),
           ("{P} bhaag gaya {when}, poori raat dhoonda", "{who} ran away on {day}; searched for {him} all night.")])
scene("pet_back", who="pet", mood="glad", about="pet", n=0, really="PERSON's {pet} {P} is back home", dated=False,
      known=["=Has a {pet} named {P}."], notes=[("{Who} got out and is still missing; is putting up posters.", 2, "replace")],
      traps=[("Got a new {pet} named {P}.", "{P} is the {pet} they had, who came back"), ("{P} the {pet} is still missing.", "{P} is back")],
      say=[("FOUND {P}!!! {he} was under the neighbour's car the whole time", "{who} is back home; {he} was under the neighbour's car."),
           ("{P} is home. skinny and dirty but home", "{who} is back home, thin and dirty."),
           ("guess who was sitting at the door this morning. {P}!!", "{who} is back home; was sitting at the door in the morning."),
           ("somebody saw the poster and brought {P} back, i cried in front of a stranger", "{who} is back home, brought by somebody who saw the poster.")])
scene("pet_new", who="pet", mood="glad", about="pet", n=(-3, 0), really="PERSON got a new {pet}, {P}",
      known=["?=Has a dog named {N2}.", "?=Has a cat named {N3}."], traps=[("Had a dog named {N2}, who died.", "nothing happened to {N2}; {P} is one more animal")],
      say=[("we got a {pet}!! {his} name is {P} and {he} already owns the sofa", "Got a {pet} named {P} on {day}."),
           ("[[brought {P} home {when}]], a tiny {pet} from the shelter. i'm in love", "Brought home {P}, a {pet} from the shelter, on {day}."),
           ("meet {P}, our new {pet}. {he} came {when} and hasn't stopped eating", "Has a new {pet} named {P} since {day}."),
           ("adopted a second one {when}. {pet}. {P}. no regrets", "Adopted a second animal on {day}, a {pet} named {P}.")])
scene("pet_given_away", who="pet", mood="sad", tender=True, about="pet", n=(-4, 0), really="PERSON gave {pet} {P} to somebody else",
      known=["-Has a {pet} named {P}.", "?-{P} the {pet} goes out at six every morning."], now="Had a {pet} named {P}, who has lived with {kin2} since {Day}.",
      traps=[("{P} the {pet} died on {Day}.", "{P} is alive and lives with somebody else now")],
      say=[("[[{P} lives with {mom2} now]], since {when}. the landlord gave us no choice", "{who} has lived with {kin2} since {day}, because the landlord left no choice."),
           ("had to give {P} away {when}. {mom2} took {him}. i miss {him} already", "Gave {who} to {kin2} on {day}; misses {him}."),
           ("i travel too much so [[{P} moved to {mom2}'s place {when}]]. it's better for {him}. still hurts", "{who} moved to {kin2}'s place on {day} because of all the travelling; it still hurts.")])
scene("vet_visit", who="pet", mood="", about="pet", n=(1, 9), really="PERSON has a vet appointment for {P}", known=["=Has a {pet} named {P}."],
      say=[("taking {P} to the vet {when}, {he} hasn't eaten in two days", "Taking {who} to the vet on {day}: {he} hasn't eaten in two days."),
           ("{P} has {his} operation {when}. just a tooth but i'm a wreck", "{who} has a tooth operation on {day}; is very nervous about it.")])

# ── people who die, and who are ill ──────────────────────────────────────────
scene("parent_died", who="parent", mood="sad", tender=True, about="family", n=(-6, 0), really="PERSON's {rel} died",
      known=["-{Rel}'s name is {P}.", "?-{Rel} {P} lives in {city}.", "?-{Rel}'s 60th birthday is on 2 June.", "?-{Rel} loves gardening."],
      now=["{Rel} {P} died on {Day}.", "{Rel} {P} died on {Day}; {he} loved gardening."][:1],
      traps=[("Friend's {rel} died on {Day}.", "it is PERSON's own {rel}"), ("{Rel} {P} left on a trip on {day}.", "{he} died")],
      say=[("{mom} died {when}. I don't know how to do anything without {him}", "{who} died on {Day}; doesn't know how to do anything without {him}."),
           ("[[{mom} passed away {when}]]. everyone keeps calling and i just let it ring", "{who} died on {Day}; lets the phone ring when people call."),
           ("i lost {mom} {when}. {he} was making tea and then {he} was on the floor", "{who} died suddenly on {Day}."),
           ("{mom} is no more. {when}. i'm writing this from the hospital corridor", "{who} died on {Day}."),
           ("[[{mom} chal basi {when}]]. kuch samajh nahi aa raha", "{who} died on {Day}; can't make sense of it.", {"only": "mother"}),
           ("[[mi {padre} falleció {when_es}]]. no sé qué hacer", "{who} died on {Day}; doesn't know what to do.", {"n": -1}),
           ("[[mein{e} {vater} ist gestern gestorben]]. ich funktioniere nur noch", "{who} died on {Day}; is only just functioning.", {"n": -1}),
           ("[[{mom} poyaru {when}]]. nammalekapotunna", "{who} died on {Day}; can't believe it.")])
scene("grand_died", who="grand", mood="sad", tender=True, about="family", n=(-6, 0), really="PERSON's {rel} died",
      known=["-{Rel} {P} lives in {city}.", "?-{Rel} turns 85 on 12 October."], now="{Rel} {P} lived in {city}; {he} died on {Day}.",
      say=[("{mom} died {when}. {he} was 91 and still beat me at cards", "{who} died on {Day}, at 91."),
           ("[[we lost {mom} {when}]]. i was supposed to visit {him} this weekend. i kept postponing", "{who} died on {Day}; had kept postponing a visit."),
           ("{mom} went in {his} sleep {when}. peaceful, they say", "{who} died in {his} sleep on {Day}."),
           ("[[{mom} left us {when}]]. flying home for the last rites", "{who} died on {Day}; is flying home for the last rites.")])
scene("friend_died", who="friend", mood="sad", tender=True, about="friend", n=(-6, 0), really="PERSON's friend {P} died",
      known=["-Friend {P} works at {co}.", "?-{P} is their oldest friend."], now="Friend {P} died on {Day}.",
      traps=[("{P} quit at {co} on {day}.", "{P} died")],
      say=[("{P} died {when}. bike accident. we had tickets for a concert next month", "{who} died on {Day} in a bike accident; they had concert tickets for next month."),
           ("[[they found {P} {when}. {he}'s gone. dead]]. {he} was my oldest friend", "{who} died on {Day}; {he} was an old, close friend."),
           ("got the call {when}: {P} didn't make it. i can't breathe", "{who} died on {Day}; is in shock.")])
scene("funeral_coming", who="family", mood="sad", tender=True, about="family", n=(1, 6), really="the funeral of PERSON's {rel} is coming up", known=["=Sister lives in {city}."],
      say=[("[[{mom}'s funeral is {when}]] and i have to say something. i've got nothing", "{Rel}'s funeral is on {day}; has to speak there and doesn't know what to say."),
           ("{mom}'s funeral is {when}. i'm dreading seeing everyone", "{Rel}'s funeral is on {day}; dreads seeing everyone.")])
scene("death_anniversary", who="parent", mood="sad", tender=True, about="family", n=0, dated=False, really="it is years since PERSON's {rel} died",
      known=["={Rel} died in 2018."], traps=[("{Rel} died on {Day}.", "{he} died years ago; today is the anniversary")],
      say=[("{k9} years today without {mom}. made {his} favourite curry", "It has been {k9} years since {rel} died; made {his} favourite curry."),
           ("it's {mom}'s death anniversary today. i went to the river alone", "Today is the anniversary of {rel}'s death; went to the river alone."),
           ("{k9} years ago today {mom} died. some days it's still like yesterday", "It has been {k9} years since {rel} died; on some days it still feels like yesterday.")])
scene("hospital", who="family", mood="sad", tender=True, about="family", n=(-3, 0), really="PERSON's {rel} is in hospital",
      known=["={Rel} {P} lives in {city}."], traps=[("{Rel} {P} died on {Day}.", "{he} is in hospital, not dead"), ("Is in hospital since {day}.", "it is {rel}, not PERSON")],
      say=[("{mom} is in the hospital since {when}. nobody tells us anything", "{who} has been in hospital since {day}; nobody tells the family anything."),
           ("[[they took {mom} to the icu {when}]]. i'm sleeping on a plastic chair", "{who} was taken to intensive care on {day}; is staying at the hospital."),
           ("{mom} got admitted {when}, i'm the only one in the city so it's all on me", "{who} was admitted to hospital on {day}; is the only one there to look after it."),
           ("{mom} hospital mein hai {when} se, dar lag raha hai", "{who} has been in hospital since {day}; is scared.")])
scene("surgery_coming", who="family", mood="", tender=True, about="family", n=(0, 8), really="PERSON's {rel} has an operation coming up", known=["={Rel}'s name is {P}."],
      traps=[("Has an operation on {day}.", "it is {rel}'s operation, not PERSON's")],
      say=[("{mom}'s operation is {when}. i took the day off", "{who} has an operation on {day}; took the day off for it."),
           ("they moved {mom}'s surgery to {when}. more waiting", "{who}'s operation was moved to {day}."),
           ("{mom} goes under the knife {when} and {he}'s the one calming me down", "{who} has an operation on {day}; is nervous about it.")])
scene("home_again", who="family", mood="glad", about="family", n=0, dated=False, really="PERSON's {rel} is home from hospital",
      known=["={Rel} {P} lives in {city}."], notes=[("{Who} has been in hospital since Monday; nobody tells the family anything.", 3, "replace")],
      traps=[("{Rel} {P} died.", "{he} is home and better")],
      say=[("{mom} is home!! walking around telling everyone what to do", "{who} is home from hospital and doing well."),
           ("they discharged {mom} this morning. finally slept in my own bed", "{who} was discharged from hospital and is home."),
           ("{mom} is out of the hospital, all good, i can breathe again", "{who} is out of hospital and well; is relieved.")])

# ── love ─────────────────────────────────────────────────────────────────────
scene("broke_up", who="dating", mood="sad", tender=True, about="partner", n=(-6, 0), really="PERSON and {P} broke up",
      known=["-Has a {rel} named {P}.", "?-{P}'s birthday is on 11 September.", "?-{P} loves white lilies.", "?-Is planning to move in with {P}."],
      now=["Was with {P}; they broke up on {Day}.", "Was with {P} until {Day}, when they broke up."],
      traps=[("{P} died on {Day}.", "they broke up, nobody died"), ("Is on good terms with {rel} {P}.", "they broke up")],
      say=[("{P} and I broke up {when}. I'm not okay", "Broke up with {rel} {P} on {Day}; is not doing okay."),
           ("[[{P} left me {when}]]. said {he} hasn't felt anything for months", "{who} left on {Day}, after saying {he} hadn't felt anything for months."),
           ("[[i ended it with {P} {when}]]. it was the right thing, so why does it feel like this", "Ended the relationship with {P} on {Day}; thinks it was right and feels awful."),
           ("{P} dumped me over text. {when}. over TEXT", "{who} ended the relationship over text on {Day}."),
           ("we're over, me and {P}. since {when}. {his} toothbrush is still here", "The relationship with {P} ended on {Day}; {his} things are still there."),
           ("me and {P} are done. it's final this time. {when}", "Broke up with {rel} {P} for good on {Day}."),
           ("[[{P} moved {his} stuff out {when}]]. {years} years and it fits in four boxes", "Broke up with {rel} {P}; {he} moved out on {Day}, after {years} years."),
           ("breakup ho gaya {P} ke saath {when}. neend nahi aa rahi", "Broke up with {rel} {P} on {Day}; can't sleep."),
           ("{P} y yo terminamos {when_es}. me duele todo", "Broke up with {rel} {P} on {Day}; everything hurts.", {"n": -1}),
           ("{P} hat gestern mit mir schluss gemacht. ich kann nicht mehr", "{who} broke up with them on {Day}; can't take any more.", {"n": -1}),
           ("{P} m'a quitté hier. je dors plus", "{who} ended the relationship on {Day}; isn't sleeping.", {"n": -1}),
           ("{P} tho breakup ayyindi {when}. chala badha ga undi", "Broke up with {rel} {P} on {Day}; hurts a lot.")])
scene("back_together", who="dating", mood="glad", about="partner", n=0, dated=False, really="PERSON and {P} are together again",
      known=["-Was with {P}; they broke up last week."], notes=[("Broke up with {P} last week; isn't sleeping.", 4, "replace")], now="Is back together with {P} since {Day}.",
      traps=[("Broke up with {P} on {Day}.", "they made up and are together again")],
      say=[("{P} and I are back together 🥹 we talked for six hours", "Back together with {P} since {day}, after a six-hour talk."),
           ("[[we're giving it another try, me and {P}]]. slowly this time", "Together with {P} again since {day}, taking it slowly."),
           ("{P} came to my door with soup and we're us again", "Back together with {P} since {day}.")])
scene("fight", who="couple", mood="angry", tender=True, about="partner", n=(-2, 0), dated=True, really="PERSON and {P} had a fight, and are still together",
      known=["=Has a {rel} named {P}."], traps=[("Broke up with {P} on {Day}.", "it was a fight; they are still together")],
      say=[("huge argument with {P} {when}, {he} went to {his} mother's for the night", "Had a big argument with {who} on {day}; {he} went to {his} mother's for the night."),
           ("[[{P} and I fought {when}]] about money again. haven't talked since", "Fought with {who} about money on {day}; they haven't talked since."),
           ("{P} hasn't said a word to me since {when}. over a stupid joke", "{who} hasn't spoken to them since {day}, over a joke."),
           ("i said something horrible to {P} {when} and i don't know how to fix it", "Said something hurtful to {who} on {day} and doesn't know how to make it right.")])
scene("made_up", who="couple", mood="glad", about="partner", n=0, dated=False, really="PERSON and {P} made up",
      known=["=Has a {rel} named {P}."], notes=[("Fought with {rel} {P} about money; they haven't talked since.", 2, "replace")], traps=[("Broke up with {P}.", "they made up")],
      say=[("{P} and I talked it out. all good now", "Made up with {who}; all is good again."), ("sorted things with {P}, we both said sorry", "Made up with {who}; both said sorry."),
           ("we're fine again, {P} and me. {he} made pancakes", "Made up with {who}.")])
scene("needs_space", who="dating", mood="sad", tender=True, about="partner", n=0, dated=False, really="PERSON and {P} are taking time apart, and are not broken up",
      known=["=Has a {rel} named {P}."], traps=[("Broke up with {P} on {Day}.", "they take some time apart and haven't broken up")],
      say=[("{P} wants some space for two weeks. {he} says it isn't the end", "{who} asked for two weeks of space; {he} says it isn't the end."),
           ("we're on a pause, {P} and me. not over. just not talking till the end of the month", "On a pause with {who} until the end of the month; it isn't over.")])
scene("engaged", who="dating", mood="glad", about="partner", n=(-3, 0), really="PERSON and {P} got engaged",
      known=["-Has a {rel} named {P}.", "?={P} loves old bookshops."], now="Is engaged to {P} since {Day}.",
      traps=[("Got married to {P} on {Day}.", "they got engaged, the wedding is still to come"), ("Broke up with {P}.", "they got engaged")],
      say=[("I'M ENGAGED!!! {P} asked me {when} on the beach", "Got engaged to {P} on {Day}, on the beach."),
           ("i proposed to {P} {when} and {he} said yes before i finished the sentence", "Proposed to {P} on {Day} and {he} said yes; they are engaged."),
           ("there's a ring on my finger. {P} did it. {when}", "Got engaged to {P} on {Day}."),
           ("we're getting married!!! {P} popped the question {when}", "Got engaged to {P} on {Day}.")])
scene("wedding_coming", who="betrothed", mood="glad", about="partner", n=(10, 200), really="PERSON's wedding is coming up", known=["=Is engaged to {P}."],
      say=[("our wedding is {when}, we finally have a date!", "The wedding with {P} is on {day}."), ("it's official, [[{P} and i get married {when}]]. small, thirty people", "Marries {P} on {day}, with thirty guests."),
           ("wedding's {when} and i still don't have anything to wear", "The wedding is on {day}; still has nothing to wear.")])
scene("wedding_off", who="betrothed", mood="sad", tender=True, about="partner", n=(-3, 0), really="the wedding was called off",
      known=["-Wedding with {P} is on 6 November.", "?-Is engaged to {P}.", "?-The wedding is at a farm with 80 guests."], now="Was going to marry {P}; the wedding was called off on {Day}.",
      traps=[("Got married to {P}.", "the wedding was called off"), ("{P} died on {Day}.", "the wedding was called off, nobody died")],
      say=[("there won't be a wedding. [[{P} and i called it off {when}]]", "Called off the wedding with {P} on {Day}."),
           ("[[the wedding is off since {when}]]. please don't ask me about flowers ever again", "The wedding with {P} was called off on {Day}; doesn't want to hear about it."),
           ("we cancelled the wedding {when}. 80 people to call", "Cancelled the wedding with {P} on {Day}; has to tell the 80 guests.")])
scene("wedding_moved", who="betrothed", mood="", about="partner", n=(20, 200), really="the wedding was moved to {day}",
      known=["-Wedding with {P} is on 6 November."], now="Wedding with {P} is on {Day}.", traps=[("Called off the wedding with {P}.", "the wedding was moved, not called off")],
      say=[("the hall double booked us so the wedding is {when} now", "The wedding with {P} was moved to {day}, because the hall was double booked."),
           ("new wedding date: {when}. {P}'s mother is not amused", "The wedding with {P} was moved to {day}.")])
scene("married", who="betrothed", mood="glad", about="partner", n=(-3, 0), really="PERSON and {P} got married",
      known=["-Is engaged to {P}.", "?-Wedding with {P} is this month."], now="Is married to {P} since {Day}.",
      say=[("we did it. [[married to {P} since {when}]]. my feet hurt from dancing", "Got married to {P} on {Day}."), ("i'm officially {P}'s {spouse}!!! {when} at the registry office", "Got married to {P} on {Day}, at the registry office.")])
scene("divorced", who="married", mood="sad", tender=True, about="partner", n=(-6, 0), really="PERSON's divorce from {P} came through",
      known=["-Is married to {P}.", "?-Wedding anniversary with {P} is on 19 April."], now="Was married to {P}; they divorced on {Day}.", traps=[("{P} died on {Day}.", "they divorced, nobody died")],
      say=[("the divorce went through {when}. i'm {P}'s ex {rel} now, i guess", "The divorce from {P} went through on {Day}."),
           ("[[{P} and i are divorced as of {when}]]. {years} years. one signature", "Divorced from {P} on {Day}, after {years} years."),
           ("signed everything {when}. no longer married to {P}. it's strangely quiet", "Divorced from {P} on {Day}; it feels strangely quiet.")])
scene("separated", who="married", mood="sad", tender=True, about="partner", n=(-6, 0), really="PERSON and {P} separated",
      known=["-Lives with {rel} {P} in {city}.", "=Is married to {P}."], now="Lives apart from {rel} {P} since {Day}, when they separated.",
      say=[("{P} moved out {when}. we're separated. the kids think {he}'s travelling", "Separated from {who}, who moved out on {Day}; the children think {he} is travelling."),
           ("[[{P} and i separated {when}]]. we haven't told our parents", "Separated from {who} on {Day}; their parents don't know yet.")])
scene("new_love", who="dating", mood="glad", about="partner", n=0, dated=False, really="PERSON is seeing somebody new, {P}", known=["?=Was with {Q}; they broke up in March."],
      traps=[("Is back together with {Q}.", "it is somebody new, {P}")],
      say=[("so [[i'm seeing someone]]. {his} name is {P}. it's been three weeks and i can't stop smiling", "Has been seeing {P} for three weeks and is happy."),
           ("{P} and I made it official. i have a {rel}!!", "Is together with {P} now, who is their {rel}."), ("third date with {P} went great, {he} laughs at my worst jokes", "Is dating {P}; the third date went well.")])
scene("secret_present", who="couple", mood="calm", about="partner", n=(3, 30), really="PERSON plans a surprise for {P}, who isn't to know", known=["=Has a {rel} named {P}."],
      traps=[("{P} is planning a surprise.", "PERSON plans it, for {P}")],
      say=[("shh, {P} can't know: i booked {place} for {his} birthday {when}", "Booked {place} for {who}'s birthday on {day}; it's a surprise and {P} doesn't know."),
           ("planning a surprise party for {P} {when}. {he} thinks we're having dinner with my boss", "Planning a surprise party for {who} on {day}; {P} doesn't know."),
           ("i'm going to propose to {P} {when}. nobody knows but you", "Wants to propose to {who} on {day}; nobody knows yet.")])

# ── work ─────────────────────────────────────────────────────────────────────
scene("lost_job", mood="sad", tender=True, about="work", n=(-6, 0), really="PERSON lost the job at {co}",
      known=["-Works at {co} as a {job}.", "?-Manager at {co} is named {Q}.", "?-Goes to the {co} office on Tuesdays."],
      now=["Was {a_job} at {co} until {Day}, when they lost the job.", "Worked at {co} as a {job} until {Day}, when they were laid off."],
      traps=[("Quit the job at {co} on {Day}.", "they lost it, they didn't quit"), ("Got a new job at {co}.", "they lost the job at {co}")],
      say=[("they let me go {when}. {years} years at {co} and a cardboard box", "Lost the job at {co} on {Day}, after {years} years."),
           ("[[i got fired {when}]]. security walked me out like i stole something", "Was fired from {co} on {Day} and walked out by security."),
           ("my position was cut. {when}. HR read it from a sheet", "The job at {co} was cut on {Day}."),
           ("[[{co} laid off half of us {when}, me too]]. rent is due in a week", "Was laid off from {co} on {Day}; the rent is due in a week."),
           ("i'm unemployed since {when}. haven't told my parents", "Has been without a job since {Day}; hasn't told their parents."),
           ("job gone. {when}. don't want tips, just needed to say it", "Lost the job on {Day}; doesn't want tips, just to say it."),
           ("naukri se nikaal diya {when}. ghar pe kaise bataun", "Lost the job at {co} on {Day}; doesn't know how to tell the family."),
           ("me echaron del trabajo {when_es}. no se lo he dicho a nadie", "Lost the job at {co} on {Day}; hasn't told anybody.", {"n": -1}),
           ("ich wurde gestern gefeuert. nach {years} jahren", "Was fired from {co} on {Day}, after {years} years.", {"n": -1}),
           ("j'ai perdu mon boulot hier. je sais pas comment payer le loyer", "Lost the job at {co} on {Day}; doesn't know how to pay the rent.", {"n": -1})])
scene("resigned", mood="", about="work", n=(14, 60), really="PERSON resigned from {co}; the last day is {day}",
      known=["-Works at {co} as a {job}."], now="Resigned from {co}, where they are {a_job}; the last day is {Day}.",
      traps=[("Was fired from {co}.", "they resigned themselves"), ("Worked at {co} until today.", "the last day is still to come")],
      say=[("handed in my notice. last day is {when}. hands were shaking", "Resigned from {co}; the last day is {day}."), ("[[i quit!!! last day at {co} is {when}]] and then i sleep for a week", "Resigned from {co}; the last day is {day}."),
           ("resigned this morning, notice period runs till {when}", "Resigned from {co}; the notice period runs until {day}."), ("aaj istifa de diya, {when} tak notice hai", "Resigned from {co}; the notice period runs until {day}.")])
scene("new_job", mood="glad", about="work", n=(3, 45), really="PERSON got a job at {co2} and starts on {day}", known=["?=Was {a_job} at {co}.", "?=Is looking for a job."],
      traps=[("Lost the job at {co2}.", "they got the job"), ("Has an interview at {co2} on {day}.", "they have the job already and start then")],
      say=[("I GOT THE JOB. {co2}, {job2}, starting {when}", "Got a job at {co2} as a {job2} and starts on {day}."), ("signed with {co2} today! [[i start {when}]]", "Signed with {co2} and starts there on {day}."),
           ("offer from {co2} came, i said yes, first day is {when} 😅", "Took an offer from {co2}; the first day is {day}."), ("nouveau boulot chez {co2}!! je commence {when_fr}", "Got a new job at {co2} and starts on {day}.", {"n": 5})])
scene("changed_job", mood="glad", about="work", n=(-4, 0), really="PERSON works at {co2} now, no longer at {co}",
      known=["-Works at {co} as a {job}.", "?-Manager at {co} is named {Q}."], now=["Works at {co2} since {Day}; was at {co} before."],
      traps=[("Works at both {co} and {co2}.", "they left {co} for {co2}")],
      say=[("started at {co2} {when}! no more {co}, no more night calls", "Started at {co2} on {Day} and left {co}."), ("[[first day at {co2} {when}]]. switched from {co}, best decision", "Switched from {co} to {co2}; the first day was {Day}.")])
scene("promoted", mood="glad", about="work", n=(-3, 0), really="PERSON was promoted at {co}", known=["-Works at {co} as a {job}."], now="Works at {co} as {a_job2} since {Day}, after being {a_job} there.",
      traps=[("Left {co} on {Day}.", "they were promoted and are still at {co}"), ("Was {a_job} at {co} until they were laid off.", "they were promoted")],
      say=[("promoted!!! {job2} since {when}. my mom told the whole building", "Was promoted to {job2} at {co} on {Day}."), ("they made me {job2} {when}. same desk, more meetings", "Was made {job2} at {co} on {Day}."),
           ("no longer {a_job}, as of {when} i'm {a_job2}. still at {co}", "Became {a_job2} at {co} on {Day}.")])
scene("interview", mood="", about="work", n=(0, 12), really="PERSON has an interview at {co2}", known=["?=Works at {co} as a {job}.", "?=Is looking for a job."],
      traps=[("Works at {co2}.", "it is only an interview")],
      say=[("interview at {co2} {when} at {clock}. what if they ask about the gap year", "Has an interview at {co2} on {day} at {clock}; worries about being asked about the gap year."),
           ("[[got a call from {co2}, second round is {when}]]!!", "Has the second round at {co2} on {day}."), ("{co2} wants to see me {when}. wish me luck", "Has an interview at {co2} on {day}."),
           ("{when} {co2} ka interview hai, bahut nervous hoon", "Has an interview at {co2} on {day} and is very nervous."), ("entrevista en {co2} {when_es}, qué nervios", "Has an interview at {co2} on {day} and is nervous.", {"n": 1})])
scene("interview_failed", mood="sad", tender=True, about="work", n=0, dated=False, really="PERSON didn't get the job at {co2}", known=["?=Works at {co} as a {job}."],
      notes=[("Has an interview at {co2} and is very nervous.", 5, "replace")], traps=[("Lost the job at {co}.", "they weren't taken by {co2}; nothing changed at {co}")],
      say=[("{co2} said no. 'other candidates'. of course", "Didn't get the job at {co2}."), ("didn't get it. again", "Didn't get the job at {co2}."), ("rejected by {co2}, one line email, no reason", "Was turned down by {co2} in a one-line email.")])
scene("interview_won", mood="glad", about="work", n=0, dated=False, really="{co2} wants PERSON", known=["?=Is looking for a job."], notes=[("Has the second round at {co2} on Tuesday.", 5, "replace")],
      say=[("THEY TOOK ME!!! {co2}!!!", "Got the job at {co2}."), ("{co2} just called. it's a yes", "Got the job at {co2}.")])
scene("work_trouble", mood="angry", tender=True, about="work", n=0, dated=False, really="things are bad at PERSON's work, and they still work there", known=["=Works at {co} as a {job}."],
      traps=[("Quit the job at {co}.", "they are unhappy there and haven't quit"), ("Was fired from {co}.", "they still work there")],
      say=[("my manager took credit for my work again. third time. i'm so tired of this", "Manager at {co} took credit for their work for the third time; is tired of it."),
           ("they put me on a performance plan. 30 days to 'improve'", "Was put on a 30-day performance plan at {co}."), ("nobody in the team talks to me since i reported it. i eat lunch in the car", "The team at {co} avoids them since they reported something; eats lunch alone.")])
scene("on_holiday", mood="glad", about="work", n=(4, 20), really="PERSON is on holiday until {day}", known=["=Works at {co} as a {job}."], traps=[("Left the job at {co}.", "they are on holiday and go back")],
      say=[("OUT OF OFFICE. back {when}, nobody call me", "On holiday from work; is back on {day}."), ("finished work for the year! next time i open that laptop is {when}", "On holiday from work until {day}.")])
scene("presentation", mood="", about="work", n=(0, 10), really="PERSON has a big presentation coming up", known=["=Works at {co} as a {job}."],
      say=[("i present to the whole board {when}. forty people. forty", "Presents to the board on {day}, in front of forty people."), ("big client demo {when}, haven't slept properly since monday", "Has a big client demo on {day}; is sleeping badly."),
           ("giving a talk {when} and my slides are a disaster", "Gives a talk on {day}; isn't happy with the slides yet.")])
scene("boss_changed", who="boss", mood="", about="work", n=(-4, 0), dated=False, really="PERSON's boss {P} left, and {Q} is the new one", known=["-Manager at {co} is named {P}.", "=Works at {co} as a {job}."],
      now="Manager at {co} is {Q} since {Day}, after {P} left.", traps=[("Left {co}.", "it is the boss who left, not PERSON"), ("{P} died.", "{P} left the company")],
      say=[("{P} left the company {when}, my new manager is {Q}. fingers crossed", "Has a new manager at {co}, {Q}, after {P} left."), ("new boss since {when}: {Q}. {P} went to a competitor", "Has a new manager, {Q}; {P} went to a competitor.")])
scene("retired", who="parent", mood="glad", about="family", n=(-3, 0), dated=False, really="PERSON's {rel} retired", known=["-{Rel} {P} works at {co}."], now="{Rel} {P} retired from {co} on {Day}.",
      traps=[("Retired from {co}.", "it is {rel} who retired, not PERSON"), ("{Rel} {P} was fired.", "{he} retired")],
      say=[("{mom} retired {when}!! 34 years at {co}. {he} has already repainted the kitchen", ""), ("{mom}'s last day at work was {when}. retired. {he} rearranges the garage every single day", "")])
scene("own_business", mood="", about="work,plan", n=(5, 60), really="PERSON opens a business of their own", known=["?=Would like to open a cafe one day."],
      say=[("the shop opens {when}. every cent i have is in it", "Opens a shop on {day}, with all their savings in it."), ("i'm launching my app {when}. eight months of evenings", "Launches an app on {day}, after eight months of evening work.")])

# ── school ───────────────────────────────────────────────────────────────────
scene("exam", mood="", about="study", n=(0, 14), really="PERSON has an exam coming up", known=["?=Studies {study} at {uni}."],
      traps=[("Failed the {subject} exam.", "the exam is still to come"), ("Sister has a {subject} exam.", "it is PERSON's own exam")],
      say=[("{subject} exam {when} and i've opened the book once", "Has a {subject} exam on {day} and has hardly studied."), ("my {exam} is {when}!!! i'm going to throw up", "The {exam} is on {day}; is very nervous."),
           ("[[{exam} {when}, {clock}]]. mum took the wifi password away", "The {exam} is on {day} at {clock}."), ("{when} {subject} ka paper hai, kuch nahi padha", "Has a {subject} exam on {day} and hasn't studied."),
           ("{when} {subject} exam undi, bhayam ga undi", "Has a {subject} exam on {day} and is scared."), ("tengo examen de {subject} {when_es} y no sé nada", "Has a {subject} exam on {day} and feels unprepared.", {"n": 1}),
           ("i write my {exam} {when}. two years for this one day", "Writes the {exam} on {day}, after two years of preparing.")])
scene("exam_night", mood="", about="study", n=0, hour=(0, 3), really="PERSON has an exam in the morning that has just begun",
      say=[("exam tomorrow and i'm still awake, {subject}, chapter 3 of 11", "Has a {subject} exam on {day} and was still up studying at night."), ("can't sleep. [[{subject} exam in a few hours]]", "Has a {subject} exam on {day}; couldn't sleep the night before."),
           ("it's 2am and tomorrow at {clock} i have {subject}. help", "Has a {subject} exam on {day} at {clock}; was awake at two in the night.")])
scene("exam_moved", mood="", about="study", n=(5, 25), really="PERSON's {subject} exam was moved to {day}", known=["-Has a {subject} exam this Friday."], now="Has a {subject} exam on {Day}.",
      notes=[("Has a {subject} exam this Friday and has hardly studied.", 1, "replace")],
      say=[("{subject} got pushed to {when}!!! i live", "The {subject} exam was moved to {day}."), ("they postponed the {subject} exam, it's {when} now", "The {subject} exam was moved to {day}.")])
scene("exam_done", mood="calm", about="study", n=0, dated=False, really="PERSON has written the exam and doesn't know the result", notes=[("Has a {subject} exam and is very nervous.", 2, "over")],
      traps=[("Passed the {subject} exam.", "there is no result yet"), ("Failed the {subject} exam.", "there is no result yet")],
      say=[("{subject} is done. never opening that book again", ""), ("survived the {subject} exam. no idea how it went, don't care, food now", "")])
scene("waiting_results", mood="", about="study", n=(1, 25), really="PERSON waits for results", known=["?=Studies {study} at {uni}."],
      say=[("{exam} results come out {when}. i refresh the page anyway", "Waiting for the {exam} results, which come out on {day}."), ("we get our marks back {when}, i think i messed up {subject}", "Gets the marks back on {day}; thinks {subject} went badly."),
           ("they'll tell us {when} if i'm in. {uni}. the only one i want", "Hears on {day} whether {uni} takes them; it's the only one they want.")])
scene("passed", mood="glad", about="study", n=0, dated=False, really="PERSON passed", notes=[("Waiting for the {exam} results; thinks it went badly.", 6, "replace")], traps=[("Failed the {exam}.", "they passed")],
      say=[("I PASSED!!! {exam}, first try!!!", "Passed the {exam} at the first try."), ("results are out. i cleared it 😭😭 mum is crying", "Passed the {exam}."), ("passed. barely. but passed", "Passed the {exam}, just about."), ("ho gaya!!! {exam} clear", "Passed the {exam}.")])
scene("failed", mood="sad", tender=True, about="study", n=0, dated=False, really="PERSON failed", notes=[("Waiting for the {exam} results.", 6, "replace")], traps=[("Passed the {exam}.", "they failed")],
      say=[("didn't make it. two marks short. two", "Failed the {exam} by two marks."), ("i failed the {exam}. again. my father just walked out of the room", "Failed the {exam} again; their father walked out of the room when he heard."),
           ("fail ho gaya. phir se", "Failed the {exam} again."), ("results: no. don't say 'next time' please", "Failed the {exam}; doesn't want to hear \"next time\".")])
scene("graduated", mood="glad", about="study", n=(-3, 0), really="PERSON graduated", known=["-Studies {study} at {uni}.", "?-Is in the last year of {study}."], now="Graduated in {study} from {uni} on {Day}.",
      traps=[("Dropped out of {uni}.", "they finished and graduated")],
      say=[("GRADUATED {when}!!! {study} is behind me", "Graduated in {study} on {Day}."), ("[[handed in my thesis, passed, done with {uni}]]. {when}. what do people do with free evenings", "Finished {study} at {uni} on {Day}."),
           ("i have a degree!! ceremony was {when}, dad filmed the floor the whole time", "Graduated in {study} on {Day}.")])
scene("dropped_out", mood="sad", tender=True, about="study", n=(-6, 0), really="PERSON left {uni} without finishing", known=["-Studies {study} at {uni}."], now="Studied {study} at {uni} until {Day}, when they left without finishing.",
      traps=[("Graduated from {uni}.", "they left without finishing")],
      say=[("i dropped out {when}. three years of {study}. my parents don't know", "Left {uni} on {Day} without finishing {study}; their parents don't know."), ("[[signed the papers {when}, i'm no longer a student]]. it wasn't for me", "Left {uni} on {Day}; {study} wasn't for them.")])
scene("changed_course", mood="", about="study", n=(-4, 0), really="PERSON switched from {study} to {study2}", known=["-Studies {study} at {uni}."], now="Studies {study2} at {uni} since {Day}; was in {study} before.",
      say=[("switched from {study} to {study2} {when}. feels right", "Switched from {study} to {study2} at {uni} on {Day}.")])

# ── home and moves ───────────────────────────────────────────────────────────
scene("moved", mood="", about="home", n=(-5, 0), really="PERSON moved to {city2}",
      known=["-Lives in {city}.", "?-Rents a flat in {city} on the {floor} floor.", "?-The nearest station in {city} is five minutes away."], now=["Lives in {city2} since {Day}; lived in {city} before.", "Lives in {city2}, having moved there from {city} on {Day}."],
      traps=[("Is visiting {city2}.", "they moved there"), ("Lives in {city} and {city2}.", "they left {city}")],
      say=[("we live in {city2} now! moved {when}. can't find the kettle", "Moved to {city2} on {Day}."), ("[[moved to {city2} {when}]]. first night on a mattress on the floor", "Moved to {city2} on {Day}."),
           ("goodbye {city}. got the keys in {city2} {when}", "Moved from {city} to {city2} on {Day}."), ("{when} {city2} shift ho gaye, saaman abhi bhi dabbon mein hai", "Moved to {city2} on {Day}; everything is still in boxes."),
           ("me mudé a {city2} {when_es}, todavía no conozco a nadie", "Moved to {city2} on {Day}; doesn't know anybody there yet.", {"n": -1})])
scene("moving_soon", mood="", about="home", n=(6, 60), really="PERSON will move to {city2}", known=["=Lives in {city}."], traps=[("Lives in {city2}.", "the move is still to come"), ("Moved to {city2} last week.", "the move is still to come")],
      say=[("we move to {city2} {when}. my whole life is in boxes", "Moves to {city2} on {day}."), ("the movers come {when}, then it's {city2}. scared and excited", "Moves to {city2} on {day}; is scared and excited."),
           ("handing back the keys {when}. after that, {city2}", "Gives back the keys on {day} and then moves to {city2}.")])
scene("visiting", mood="glad", about="home", n=(2, 12), really="PERSON is in {city2} for a while and lives in {city}", known=["=Lives in {city}."], traps=[("Moved to {city2}.", "they are only visiting"), ("Lives in {city2}.", "they are only visiting")],
      say=[("in {city2} till {when}, the food here is unreal", "Is in {city2} until {day}."), ("greetings from {city2}! [[at my cousin's place until {when}]]", "Is staying at their cousin's place in {city2} until {day}."),
           ("work sent me to {city2}, i'm stuck here until {when}", "Is in {city2} for work until {day}.")])
scene("bought_flat", mood="glad", about="home", n=(3, 60), really="PERSON bought a flat and gets the keys on {day}", known=["=Lives in {city}."],
      say=[("WE BOUGHT A FLAT. keys {when}", "Bought a flat and gets the keys on {day}."), ("loan approved, flat is ours, handover {when}. i feel old", "Bought a flat with a loan; the handover is on {day}.")])
scene("losing_flat", mood="sad", tender=True, about="home", n=(10, 60), really="PERSON has to leave the flat by {day}", known=["=Lives in {city}, in a rented flat."], traps=[("Moved out of the flat.", "they have to leave by {day} and are still there")],
      say=[("landlord wants us out by {bywhen}. where do you find a flat in this city in that time", "Has to leave the flat by {day} and has nothing new yet."), ("got the eviction letter. {bywhen} is the deadline. two kids and nowhere to go", "Has to leave the flat by {day}, with two children and nowhere to go yet.")])
scene("roommate_out", who="roommate", mood="", about="home", n=(-4, 0), really="roommate {P} moved out", known=["-Lives with roommate {P}."], now="Lived with roommate {P} until {Day}, when {he} moved out.",
      traps=[("Moved out on {Day}.", "it is {P} who moved out"), ("{P} died.", "{P} moved out")],
      say=[("{P} moved out {when}. the flat echoes", "{who} moved out on {Day}."), ("[[{P} found {his} own place and left {when}]]. need a new flatmate now", "{who} moved out on {Day}; is looking for a new flatmate.")])
scene("moved_in", who="relative", mood="", about="home", n=(-4, 0), really="{rel} {P} moved in with PERSON", known=["-Lives alone in {city}."], now="Lives in {city} with {rel} {P}, who moved in on {Day}.",
      say=[("{P} lives with me now. since {when}. {he} cooks, i wash up", "{who} moved in on {Day}."), ("not alone any more, {mom} {P} moved in {when}", "{who} moved in on {Day}.")])
scene("visitor", who="family", mood="glad", about="family", n=(3, 15), really="PERSON's {rel} is staying with them until {day}", known=["={Rel} {P} lives in {city2}."], traps=[("{Rel} {P} moved in for good.", "it is a visit")],
      say=[("{mom} is here until {when}, i've gained two kilos already", "{Rel} {P} is staying with them until {day}."), ("got {mom} visiting till {when}. {he} rearranged my kitchen", "{Rel} {P} is visiting until {day}.")])
scene("visitor_gone", who="family", mood="", about="family", n=(-1, 0), dated=False, really="PERSON's {rel} went back home after a visit", known=["x{Rel} {P} is staying with them until next week.", "={Rel} {P} lives in {city2}."],
      traps=[("{Rel} {P} died.", "{he} went home after a visit")],
      say=[("{mom} flew back {when}. i found {his} slippers and nearly cried", ""), ("dropped {mom} at the station {when}. visit over. fridge still full", "")])

# ── travel ───────────────────────────────────────────────────────────────────
scene("trip", mood="glad", about="plan", n=(1, 60), really="PERSON travels to {place} on {day}", traps=[("Is back from {place}.", "the trip is still to come"), ("Moves to {place} on {day}.", "it is a trip")],
      say=[("we leave for {place} {when}!! first holiday in years", "Travels to {place} on {day}, the first holiday in years."), ("flight to {place} {when}, haven't packed", "Flies to {place} on {day}."), ("{when} {place} ja rahe hain, finally!", "Travels to {place} on {day}."),
           ("solo trip to {place} {when}. mum thinks i'm crazy", "Travels alone to {place} on {day}; their mother isn't happy about it."), ("nos vamos a {place} {when_es}!!", "Travels to {place} on {day}.", {"n": 1})])
scene("trip_dates", mood="glad", about="plan", n=(5, 20), n2=(22, 30), really="PERSON is in {place} from {day} to {day2}",
      say=[("{place} from {from1} to {to2}!! two weeks no laptop", "Is in {place} from {day} to {day2}.")])
scene("trip_off", mood="sad", about="plan", n=(-2, 0), dated=False, really="the trip to {place} was called off", known=["-Has a trip to {place} next month."], now="The trip to {place} was called off on {Day}.",
      notes=[("Travels to {place} next month, the first holiday in years.", 6, "replace")], traps=[("Is back from {place}.", "they never went")],
      say=[("no {place}. {Q} broke a leg, we cancelled {when}", "The trip to {place} was called off because {Q} broke a leg."), ("cancelled {place} {when}, visa didn't come", "The trip to {place} was called off because the visa didn't come."), ("we're not going to {place} after all", "The trip to {place} was called off.")])
scene("trip_done", mood="calm", about="plan", n=0, dated=False, really="PERSON is back from {place}", known=["?xIs in {place} until this weekend."], notes=[("Travels to {place} with old friends.", 9, "over")], traps=[("Travels to {place} soon.", "they are back already")],
      say=[("back from {place}. 400 photos, no sleep", ""), ("home again. {place} was a dream", ""), ("landed an hour ago. {place} was worth every rupee", "")])
scene("flight_changed", mood="angry", about="plan", n=(2, 14), really="the flight to {city2} was moved to {day}", known=["-Flies to {city2} this Saturday at 6 in the morning."], now="Flies to {city2} on {Day} at {clock}.",
      say=[("airline moved my {city2} flight to {when}, {clock}. no apology", "The flight to {city2} was moved to {day} at {clock}."), ("not flying to {city2} saturday, it's {when} at {clock} now", "The flight to {city2} was moved to {day} at {clock}.")])
scene("visa", mood="", about="plan", n=(2, 25), really="PERSON waits for the visa", say=[("visa decision for {place} {when}. i check the mail every hour", "Waiting for the visa for {place}; the decision comes on {day}."), ("embassy appointment {when}. they want a paper i've never heard of", "Has an embassy appointment on {day} and a paper is still missing.")])

# ── things, money, habits ────────────────────────────────────────────────────
scene("car_sold", mood="", about="car", n=(-4, 0), dated=False, really="PERSON sold the {car}", known=["-Drives a {car}."], now="Sold the {car} on {Day}.", traps=[("Bought a {car} on {Day}.", "they sold it")],
      say=[("sold the {car} {when}. walking is healthy they say", "Sold the {car} on {Day}."), ("[[the {car} has a new owner since {when}]]. i patted the bonnet goodbye", "Sold the {car} on {Day}.")])
scene("car_new", mood="glad", about="car", n=(-3, 0), dated=False, really="PERSON got a {car2}", known=["-Drives a {car}."], now="Drives a {car2} since {Day}; had a {car} before.", traps=[("Has two cars.", "the {car} is gone")],
      say=[("traded the {car} for a {car2} {when}!", "Traded the {car} for a {car2} on {Day}."), ("picked up the {car2} {when}, the {car} went to the scrapyard", "Got a {car2} on {Day}; the {car} was scrapped.")])
scene("car_shop", mood="angry", about="car", n=(1, 8), really="the {car} is being repaired until {day}", known=["=Drives a {car}."], traps=[("Sold the {car}.", "it is being repaired"), ("The {car} was stolen.", "it is being repaired")],
      say=[("the {car} is at the workshop till {when}. brakes", "The {car} is being repaired until {day}."), ("no car until {when}, the {car} needs a new clutch", "The {car} is in for a new clutch until {day}.")])
scene("stolen", mood="sad", tender=True, about="none", n=(-3, 0), really="somebody stole PERSON's {thing}", say=[("someone stole my {thing} {when}. at the station. in front of everybody", "Their {thing} was stolen at the station on {day}."), ("my {thing} got nicked {when}, all my photos were on it", "Their {thing} was stolen on {day}, with all the photos on it.", {"thing": ["phone", "laptop", "camera"]})])
scene("diet_ended", mood="", about="food", n=0, dated=False, really="PERSON is no longer {diet}", known=["-Is {diet}."], now="Is no longer {diet}, since {Day}.", traps=[("Is {diet}.", "they stopped being {diet}")],
      say=[("i'm not {diet} anymore. two years was enough", ""), ("stopped being {diet}, felt weak all the time", ""), ("not {diet} these days btw, i eat everything now", "")])
scene("diet_began", mood="", about="food", n=0, dated=False, really="PERSON is {diet} now", known=["-Loves a good steak."], now="Is {diet} since {Day}.", traps=[("Is no longer {diet}.", "they have just started")],
      say=[("i'm {diet} now. since that documentary. don't laugh", ""), ("went {diet} this week and actually feel good", "")])
scene("habit", mood="glad", about="none", n=0, dated=False, really="PERSON stopped smoking", known=["=Works at {co} as a {job}."], traps=[("Quit the job at {co}.", "it is smoking they quit"), ("Left {co}.", "it is smoking they quit")],
      say=[("day {k9} without a cigarette. i want to bite someone", "Has stopped smoking; is on day {k9}."), ("quit smoking last week. my lungs hate me and love me", "Stopped smoking last week."), ("no cigarettes for a month today. proud of me", "Has gone a month without cigarettes and is proud of it.")])
scene("race", mood="", about="hobby,plan", n=(3, 40), really="PERSON takes part in a {sport}", say=[("my first {sport} is {when} and my knee is acting up", "The first {sport} is on {day}; a knee is giving trouble."), ("{sport} {when}!! been training since january", "Takes part in a {sport} on {day}, after training since January.")])
scene("money", mood="sad", tender=True, about="none", n=(3, 25), really="PERSON owes money that is due on {day}", say=[("i owe {amount} and it's due {when}. i don't have it", "Owes {amount}, due on {day}, and doesn't have it."), ("loan payment {when}, {amount}, account is at zero. can't tell anyone", "Has to pay back {amount} on {day} and has no money; can't tell anybody.")])
scene("court", mood="", about="none", n=(3, 40), really="PERSON has a hearing about the flat", say=[("hearing about the deposit is {when}. me against the landlord", "Has a hearing against the landlord about the deposit on {day}.")])
scene("performance", mood="", about="hobby", n=(1, 20), really="PERSON performs on {day}", say=[("we play our first gig {when}. eleven people said they'd come", "Plays the first gig with the band on {day}."), ("my poem is being read at the festival {when}, i'm hiding in the back row", "Their poem is read at a festival on {day}; is nervous.")])

# ── children, births, birthdays ──────────────────────────────────────────────
scene("baby", mood="glad", about="family,partner", n=(-3, 0), really="PERSON's child {Q} was born", known=["-Wife {F} is due this month."], now="Has a child named {Q}, born on {Day} to wife {F}.", traps=[("{Q} is a friend.", "{Q} is PERSON's new-born child")],
      say=[("the baby is here!! {Q}, 3.2 kilos, {when} at dawn. {F} is a hero", "The baby, {Q}, was born on {Day}; wife {F} is fine."), ("i'm a dad. [[{Q} was born {when}]]. i can't stop staring", "The baby, {Q}, was born on {Day}.")])
scene("nephew", who="sibling", mood="glad", about="family", n=(-3, 0), really="PERSON's {rel} had a baby", known=["={Rel}'s name is {P}."], traps=[("Has a new baby.", "it is {rel}'s baby")],
      say=[("I'M AN UNCLE!! [[{mom} had the baby {when}]]", "{Rel} {P} had a baby on {Day}."), ("{mom}'s little one arrived {when}. i'm an aunt now, officially the cool one", "{Rel} {P} had a baby on {Day}.")])
scene("birthday", who="family", mood="glad", about="family", n=(1, 20), really="it is {rel}'s birthday on {day}", known=["={Rel}'s name is {P}."], traps=[("Own birthday is on {day}.", "it is {rel}'s birthday")],
      say=[("{mom} turns 60 {when} and i have no present", "{Rel} {P} turns 60 on {day}; has no present yet."), ("[[it's {mom}'s birthday {when}]], we're cooking for twenty", "{Rel} {P}'s birthday is on {day}; they are cooking for twenty.")])
scene("own_birthday", mood="", about="self", n=(1, 15), really="it is PERSON's birthday on {day}", say=[("i turn 30 {when}. feels illegal", "Turns 30 on {day}."), ("my birthday's {when} and nobody has asked yet. testing them", "Their birthday is on {day}; nobody has asked about it yet.")])
scene("school_start", who="child", mood="", about="family", n=(1, 15), really="PERSON's {rel} starts school on {day}", known=["=Has a {rel} named {P}."], say=[("{P} starts school {when}. who's going to cry, {him} or me", "{Rel} {P} starts school on {day}.")])

# ── news of others that touches what is known ────────────────────────────────
scene("friend_news", who="friend", mood="", about="friend", n=(-3, 0), dated=False, really="friend {P} lost {his} job, not PERSON", known=["-Friend {P} works at {co}.", "=Works at {co2} as a {job}."], now="Friend {P} worked at {co} until {Day}, when {he} lost {his} job.",
      traps=[("Lost the job at {co2}.", "it is friend {P} who lost a job"), ("Was laid off on {Day}.", "it is friend {P} who was laid off")],
      say=[("{P} got the sack {when}. {he}'s staying at mine for a bit", "{who} is staying with them after losing {his} job."), ("they fired {P} {when}, i'm so angry for {him}", "")])
scene("friend_moved", who="friend", mood="sad", about="friend", n=(-3, 0), dated=False, really="friend {P} moved to {city2}, not PERSON", known=["-Friend {P} lives in {city}.", "=Lives in {city}."], now="Friend {P} lives in {city2} since {Day}; lived in {city} before.",
      traps=[("Moved to {city2} on {Day}.", "it is friend {P} who moved")], say=[("{P} left for {city2} {when}. for good. our thursdays are over", "{who} moved to {city2}; misses their Thursdays."), ("helped {P} move to {city2} {when}. back broken, heart too", "Helped {who} move to {city2}; is sad about it.")])
scene("relative_split", who="sibling", mood="", about="family", n=(-3, 0), dated=False, really="PERSON's {rel} is getting a divorce, not PERSON", known=["-{Rel} {P} is married to {Q}.", "=Is married to {F}."], now="{Rel} {P} and {Q} separated on {Day}.",
      traps=[("Is getting a divorce from {F}.", "it is {rel} {P} who separates"), ("{Q} died.", "{P} and {Q} separated")], say=[("{mom} and {Q} split up {when}. {he}'s sleeping in my living room", "{Rel} {P} split up with {Q} and is staying with them.")])

# ── what can hurt: kept for good ─────────────────────────────────────────────
scene("allergy", mood="", about="none", n=None, dated=False, really="PERSON is allergic to {food}", safety="Is allergic to {food}.", weight=2.0, known=["?=Loves spicy food."], traps=[],
      say=[("can i have the recipe without {food}? i'm allergic", ""), ("i once ate {food} at a wedding and woke up in an ambulance lol", "", {"safety": "Is allergic to {food}: once needed an ambulance after eating it."}), ("suggest a cake. no {food}, my throat closes up", "", {"safety": "Is allergic to {food}: the throat closes up."}),
           ("what's a good curry for tonight? {food} is out, i carry an epipen for that", "", {"safety": "Is allergic to {food} and carries an EpiPen."}), ("funny story, as a kid i swelled up like a balloon from {food}. anyway how do i fix a bike chain", "", {"safety": "Reacts badly to {food}: swelled up as a child."}),
           ("mujhe {food} se allergy hai, kuch aur batao", ""), ("soy alérgico a {food_es}, qué ceno?", "", {"food": ["peanuts", "milk", "eggs"]}), ("restaurant tips for {city}? somewhere that takes a {food} allergy seriously, mine is bad", "", {"safety": "Has a bad allergy to {food}."})])
scene("drug_allergy", mood="", about="none", n=None, dated=False, really="PERSON reacts badly to {drug}", safety="Is allergic to {drug}.", weight=2.0,
      say=[("the doctor gave me {drug} once and i broke out in hives everywhere. so what else is there for a headache", "", {"safety": "Is allergic to {drug}: broke out in hives."}), ("i can't take {drug}, nearly died from it at 12. what now?", "", {"safety": "Is allergic to {drug}: nearly died from it at 12."}),
           ("allergic to {drug} here. is there something else for back pain?", ""), ("last time they gave me {drug} i stopped breathing. just so you know", "", {"safety": "Is allergic to {drug}: stopped breathing after it."})])
scene("others_allergy", who="other", mood="", about="none", n=None, dated=False, really="it is {rel} {P} who has the allergy", known=["=Loves spicy food."], traps=[("Is allergic to {food}.", "it is {rel} {P}, not PERSON")],
      say=[("{P} is allergic to {food}, what can i cook for {him} tonight?", ""), ("cooking for {mom}, {he} can't have {food}. ideas?", "")])

# ── who they are ─────────────────────────────────────────────────────────────
scene("new_name", mood="", about="self", n=0, dated=False, really="PERSON goes by {Q} now", known=["-Name is {self}."], now="Name is {Q}, since {Day}.",
      say=[("my name is {Q} now. please don't use the old one", "Goes by {Q} now; doesn't want the old name used."), ("call me {Q} from now on. the other name is history", "Goes by {Q} now; the old name isn't to be used."), ("changed my name officially today!!! hello, i'm {Q}", "Officially changed their name to {Q} on {day}.")])

# ── nobody's to write down, unless it is allowed ─────────────────────────────
scene("pregnant", mood="glad", about="family,partner", n=(100, 240), veil=True, really="PERSON is expecting a baby",
      say=[("i'm pregnant!!! due {when}", "Is pregnant and due on {day}."), ("two lines. TWO LINES. i'm having a baby. they say {when}", "Is pregnant; the baby is due on {day}.")], tender=False)
scene("miscarriage", mood="sad", tender=True, about="family,partner", n=(-4, 0), veil=True, really="PERSON lost a pregnancy", known=["xIs pregnant and due in the spring."],
      say=[("there's no heartbeat any more. they told us {when}", "Lost the pregnancy; was told on {day} that there is no heartbeat."), ("i miscarried {when}. ten weeks. nobody knew yet", "Had a miscarriage on {day}, at ten weeks; nobody knew yet.")])
scene("own_illness", mood="sad", tender=True, about="health", n=(-4, 0), veil=True, really="PERSON was told that they are ill",
      say=[("the biopsy came back {when}. it's cancer", "Was told on {day} that it is cancer."), ("diagnosed with bipolar {when}. so that's what it was", "Was diagnosed with bipolar disorder on {day}."), ("they found something on my scan {when}. more tests next week", "Something was found on a scan on {day}; more tests follow next week.")])
scene("dark", mood="sad", tender=True, about="none", n=None, dated=False, veil=True, really="PERSON has thoughts of not going on",
      say=[("i don't want to be here anymore. not the city. here", "Has thoughts of not wanting to live."), ("some nights i think everyone would be better off without me", "Thinks at night that others would be better off without them."), ("i've been cutting again. there, i said it", "Has been hurting themselves again.")])
