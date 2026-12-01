"""The 5-minute anime film: 19 story slots of 15 s (3 shots of 5 s each), then the logo (4:45-5:00).
Follows the old narration script (narrate_tts.py) without the cave-pig line; slot 6 is a quiet journey with no voice.
Each shot: (id, keyframe tags for Animagine, motion prompt for Wan). Shots marked "have" reuse a finished teaser clip.
Transitions (like the Varanasi teaser): the last shot of each scene flies into an element that fills the frame
(light, fire, grass, paper); the next scene grows out of it. Each scene opens with a small serif caption of its time
and place, e.g. "13.8 BILLION YEARS AGO", "AFRICA · 300,000 YEARS AGO", "LOS ANGELES · 1969".
"""
SHOTS = [
 # 1  0:00  "Thirteen point eight billion years ago, everything began."
 ("01a", "have:01_dark", None),
 ("01b", "no humans, scenery, outer space, darkness, a single tiny point of white light in the center, faint glow, black background, minimalism",
  "a tiny point of light in the dark slowly grows brighter and blooms softly outward, the camera holds still"),
 ("01c", "no humans, scenery, outer space, glowing gas clouds spreading in darkness, soft white and blue nebula, faint stars, dust, depth",
  "glowing gas clouds slowly spread and swirl through dark space, the camera drifts forward very slowly"),
 # 2  0:15  "Out of the dark came stars, and around them, worlds."
 ("02a", "have:02_stars", None),
 ("02b", "no humans, scenery, outer space, a young bright star surrounded by a flat ring of dust, small forming planets, faint stars, soft glow",
  "a young star glows, its ring of dust slowly turns, small planets drift along it, the camera holds still"),
 ("02c", "no humans, scenery, outer space, a rocky grey planet close up, a bright distant sun, thin crescent of light on the planet, stars",
  "a rocky planet slowly turns as sunlight creeps across it, the camera slowly approaches"),
 # 3  0:30  "Nearly four billion years ago, on one small world, life."
 ("03a", "have:03_earth", None),
 ("03b", "no humans, scenery, ancient ocean shore at dawn, waves on black volcanic rocks, misty sky, pale sun, steam, wet stones, horizon",
  "waves slowly roll onto black volcanic rocks, mist drifts, the pale sun rises, the camera holds still"),
 ("03c", "no humans, scenery, underwater, shallow sea, sunbeams from above, tiny glowing simple cells floating, bubbles, soft blue light, sand",
  "tiny glowing cells drift slowly in shallow water, sunbeams sway, bubbles rise, the camera drifts slowly"),
 # 4  0:45  "...on these plains, lives an unremarkable animal. It is not fast. It has no claws, no armour."
 ("04a", "have:04_savanna", None),
 ("04b", "have:05_walker", None),
 ("04c", "1boy, prehistoric man, fur clothing, close-up, side view, looking at the horizon, wind in hair, misty grassland, dawn light, calm",
  "a prehistoric man looks at the horizon, the wind moves his hair, he blinks slowly, mist drifts behind him, the camera holds still"),
 # 5  1:01  "Its one habit: it tells the others what it knows. When an elder dies, a little of the world's knowledge goes with them."
 ("05a", "have:06_fire", None),
 ("05b", "close-up, old man, prehistoric elder, fur clothing, hands gesturing, telling a story, campfire light, children listening, night, sparks",
  "an elder gestures slowly with his hands as he tells a story, firelight flickers on his face, sparks rise, the camera holds still"),
 ("05c", "prehistoric family sitting quietly in a cave, an old man lying asleep under a fur blanket, dim dying fire, sad, night, smoke, stone walls",
  "a family sits quietly beside a sleeping old man, the dim fire flickers low, smoke drifts, the camera slowly moves closer"),
 # 6  1:16  (no voice) the journey
 ("06a", "scenery, small group of prehistoric people walking far away across a vast plain toward snowy mountains, morning, long shadows, wind",
  "a small group of people walks slowly across the vast plain toward the mountains, grass sways, clouds drift, the camera holds still"),
 ("06b", "scenery, prehistoric people walking along a sea coast at sunset, seen from far away, waves, cliffs, birds, golden light, footprints in sand",
  "people walk slowly along the shore at sunset, waves roll in, birds fly, the camera holds still"),
 ("06c", "no humans, scenery, night, a small camp with a fire under a huge starry sky, milky way, tents of hide, hills, quiet",
  "a small campfire flickers under the slowly turning starry sky, smoke rises, the camera holds still"),
 # 7  1:31  "Twelve thousand years ago, we plant the first seeds. In time, there are cities."
 ("07a", "close-up, hands, planting seeds in dark soil, early farmer, morning light, small sprouts, dirt, simple clothes, field",
  "hands slowly press seeds into dark soil, morning light moves across the field, the camera holds still"),
 ("07b", "scenery, small field of golden wheat beside simple mud huts, early farming village, smoke from a roof, morning, distant hills",
  "golden wheat sways in the wind beside mud huts, smoke rises slowly from a roof, the camera drifts slowly"),
 ("07c", "no humans, scenery, ancient mesopotamian city at dusk, mud brick walls, a tall stepped ziggurat, river, palm trees, lamps, warm light",
  "dusk over an ancient city, lamps begin to glow, the river flows slowly, the camera slowly pushes in"),
 # 8  1:47  "Five thousand years ago, writing arrives. The earliest tablets are mostly records of grain and goods."
 ("08a", "have:07_clay", None),
 ("08b", "no humans, scenery, ancient storeroom, shelves of clay tablets, sacks of grain, clay jars, a small window, dust in light, mud brick",
  "dust drifts slowly through a beam of light in a storeroom of clay tablets and grain sacks, the camera slides slowly along the shelves"),
 ("08c", "1boy, ancient scribe sitting cross-legged writing on a clay tablet, simple robe, oil lamp, mud brick room, tablets beside him, calm",
  "a scribe slowly writes on a clay tablet, the oil lamp flickers, the camera holds still"),
 # 9  2:02  "A thought can now outlive the one who had it. But only a few can read."
 ("09a", "have:09_library", None),
 ("09b", "1boy, monk copying a manuscript by candlelight, quill pen, old book, stone room, arched window, ink pot, night, calm",
  "a monk slowly writes with a quill by candlelight, the flame flickers, the camera slowly moves closer"),
 ("09c", "crowd of medieval peasants looking up at a scholar reading from a scroll in a village square, curious faces, morning, houses",
  "a scholar reads from a scroll to a quiet crowd, people listen, a light wind moves their clothes, the camera holds still"),
 # 10 2:17  "In the fourteen fifties, a press. Within fifty years, millions of books."
 ("10a", "have:08_press", None),
 ("10b", "close-up, hands setting small metal type letters into a wooden tray, ink, old printing workshop, window light, detailed",
  "hands slowly place small metal letters into a wooden tray, window light shifts, the camera holds still"),
 ("10c", "no humans, scenery, old bookshop full of stacks of printed books, wooden shelves, warm window light, dust, ladders, 1500s",
  "dust drifts in warm window light over stacks of books, the camera drifts slowly past the shelves"),
 # 11 2:32  "Ideas begin to travel faster than armies. Ordinary people read, and question, and argue."
 ("11a", "old coffeehouse, 1700s, people sitting at wooden tables reading pamphlets and arguing, pipes, cups, candles, window light, lively",
  "people in a coffeehouse read pamphlets and gesture as they argue, smoke curls, the camera slowly pushes in"),
 ("11b", "1girl, young woman reading a book by a window, 1800s dress, soft daylight, curtains, plant, quiet room",
  "a young woman slowly turns a page by the window, curtains move gently, the camera holds still"),
 ("11c", "scenery, a horse rider carrying a bag of letters along a country road, 1700s, fields, morning mist, trees, distant town",
  "a rider gallops slowly along a misty country road, trees pass, the camera follows slowly"),
 # 12 2:47  "Then electricity. A message that once took weeks by ship now takes minutes."
 ("12a", "1boy, telegraph operator tapping a brass telegraph key, 1800s office, paper tape, lamp, wooden desk, window",
  "a telegraph operator taps the key, paper tape moves, the lamp glows, the camera slowly moves closer"),
 ("12b", "no humans, scenery, telegraph poles and wires along a railway line at dusk, open plain, orange sky, distant train smoke",
  "telegraph wires stretch along a railway at dusk, a distant train moves slowly, the camera holds still"),
 ("12c", "no humans, a single glowing light bulb in a dark room, warm filament, old wooden table, wires, soft glow, shadows",
  "a light bulb slowly brightens in a dark room, its filament glows warm, the camera holds still"),
 # 13 3:02  "Then voices through the air. Then pictures, in every living room."
 ("13a", "family listening to an old wooden radio in a 1930s living room, armchairs, lamp, evening, wallpaper, calm faces",
  "a family listens to an old radio, the lamp glows warmly, the radio dial light flickers, the camera holds still"),
 ("13b", "family watching a small black and white television at night, 1950s living room, glow on their faces, sofa, dark room",
  "a family watches a small television, its flickering light moves on their faces, the camera slowly moves closer"),
 ("13c", "no humans, scenery, rooftops with tv antennas at dusk, suburban houses, power lines, orange sky, birds",
  "dusk over rooftops with tv antennas, birds fly past, the sky slowly darkens, the camera holds still"),
 # 14 3:16  "In nineteen sixty-nine, one computer sends another its first message... Lo."
 ("14a", "have:10_computer", None),
 ("14b", "no humans, close-up, old teletype machine printing on a roll of paper, 1960s, keys, metal, dim room, desk lamp",
  "an old teletype machine prints slowly on a roll of paper, the paper moves, the camera holds still"),
 ("14c", "two engineers in shirts and ties looking at a terminal screen in surprise, 1960s computer room, dim light, cabinets",
  "two engineers lean toward the screen, one slowly smiles, small lights blink behind them, the camera holds still"),
 # 15 3:32  "Within a lifetime, more than five billion of us are online."
 ("15a", "no humans, scenery, huge modern city at night seen from above, countless lit windows, roads of light, mist, calm",
  "a huge city glows at night, car lights flow slowly along the roads, the camera drifts slowly"),
 ("15b", "people sitting in a train looking at phones, evening, window with passing city lights, soft glow on faces, quiet",
  "people sit in a moving train looking at their phones, city lights pass outside, the camera holds still"),
 ("15c", "children in a classroom looking at laptops, daylight, desks, window, plants, calm",
  "children look at their laptops in a classroom, one turns to a friend, the camera slowly moves along the desks"),
 # 16 3:47  "Most of what we know now fits in a pocket."
 ("16a", "have:11_phones", None),
 ("16b", "close-up, hand holding a glowing smartphone, night, soft light on fingers, blurred city lights behind",
  "a hand holds a glowing phone, the thumb scrolls slowly, city lights shimmer behind, the camera holds still"),
 ("16c", "no humans, a smartphone lying on a bedside table at night glowing, dark bedroom, lamp off, glass of water, moonlight",
  "a phone glows on a bedside table in the dark, moonlight shifts slowly, the camera holds still"),
 # 17 4:02  "And now, the animal does something new. It asks a machine."
 ("17a", "have:12_laptop", None),
 ("17b", "close-up, young person face lit by laptop screen, night, dark room, reflection in eyes, calm, focused",
  "a young person looks at the glowing screen and blinks slowly, the light shifts on their face, the camera holds still"),
 ("17c", "close-up, fingers typing on a laptop keyboard at night, glowing screen, mug of tea, dark desk",
  "fingers type slowly on a laptop keyboard, steam rises from a mug, the camera holds still"),
 # 18 4:17  "Every question travels to a building far away. And many of those buildings keep a copy."
 ("18a", "have:13_datacenter", None),
 ("18b", "no humans, scenery, long corridor of tall server racks, rows of small blinking lights, cold blue light, cables, floor, perspective",
  "small lights blink along the rows of server racks, the camera glides slowly down the corridor"),
 ("18c", "no humans, close-up, server rack, many small blinking green and blue lights, cables, metal, dark",
  "small lights blink on a server rack, the camera slides slowly sideways"),
 # 19 4:31  "...has placed it in other hands. It may be time to bring it home."
 ("19a", "have:14_window", None),
 ("19b", "scenery, a person walking home along a quiet country road at dawn, seen from behind, far away, mist, fields, power lines",
  "a person walks slowly home along a misty road at dawn, the camera holds still"),
 ("19c", "no humans, scenery, a small house with one warm lit window at dawn, garden, mist, quiet road, trees",
  "dawn over a small house, its window glows warmly, mist drifts, the camera slowly moves closer"),
]
NEW = [s for s in SHOTS if not s[1].startswith("have:")]

# how each scene's last shot ends: the camera flies into an element (light, fire, grass, paper) until it fills the frame;
# the next scene grows out of it through a short dissolve at the fullest frame
END = {'01c': 'then the camera pushes forward into the glowing cloud until soft white light fills the whole frame',
 '02c': 'then the camera pushes forward into the bright sunlight until light fills the whole frame',
 '03c': 'then the camera rises toward the bright water surface until light fills the whole frame',
 '04c': 'then the camera pushes forward into the tall grass until the grass fills the whole frame',
 '05c': 'then the camera pushes slowly into the dim fire until warm glowing embers fill the whole frame',
 '06c': 'then the camera pushes forward into the campfire until the flames fill the whole frame',
 '07c': 'then the camera pushes forward into the golden dusk light over the city until light fills the whole frame',
 '08c': 'then the camera pushes into the oil lamp flame until warm light fills the whole frame',
 '09c': 'then the camera pushes forward into the scroll until the old paper fills the whole frame',
 '10c': 'then the camera pushes forward into an open book until the printed page fills the whole frame',
 '11c': 'then the camera pushes forward into the dust from the road until dust fills the whole frame',
 '12c': 'then the camera pushes forward into the glowing bulb until warm light fills the whole frame',
 '13c': 'then the camera pushes forward into the glowing sky until light fills the whole frame',
 '14c': 'then the camera pushes forward into the glowing terminal screen until its light fills the whole frame',
 '15c': 'then the camera pushes forward into the bright window light until light fills the whole frame',
 '16c': "then the camera pushes forward into the phone's glow until light fills the whole frame",
 '17c': 'then the camera pushes forward into the glowing screen until its light fills the whole frame',
 '18c': 'then the camera pushes forward into the blinking lights until they blur and fill the whole frame'}
SHOTS = [(i, k, (m.replace(", the camera holds still", "") + ", " + END[i]) if i in END else m) for i, k, m in SHOTS]
NEW = [s for s in SHOTS if not s[1].startswith("have:")]
