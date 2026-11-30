# Wan 2.2 5B clip prompts (draft, 14 clips x 5 s = 70 s)

Settings: 1280x704, 121 frames, 24 fps.
Clip 1 = text-to-video. Clips 2-14 = image-to-video, start image = last frame of the previous clip.
Every prompt starts with the same style line so the look stays the same:

STYLE: "cinematic, photoreal, one continuous camera flight, smooth forward motion, no cuts, no text"

| # | Place | Prompt (after STYLE) |
|---|-------|----------------------|
| 1 | Deep space | slow glide through deep space, lavender nebula light, drifting stars |
| 2 | Galaxies | camera speeds forward past glowing spiral galaxies |
| 3 | Milky Way | flying toward a galaxy arm, dense star clouds, warm gold light |
| 4 | Solar system | passing a bright sun, then a small blue planet appears ahead |
| 5 | Earth far | approaching Earth, thin blue atmosphere glowing on the edge |
| 6 | Orbit | sweeping low over Earth, clouds and ocean, sunrise on the horizon |
| 7 | Atmosphere | diving through clouds toward land, light breaking through |
| 8 | India | flying over green land and a wide river at dawn |
| 9 | River city | gliding above an old river city, temples and stone steps, morning mist |
| 10 | Ghats | descending to the river steps, boats and lamps on the water |
| 11 | Street | camera moves forward through a busy street, people walking, warm light |
| 12 | People | passing close by smiling faces, hands, daily life, soft light |
| 13 | Rising | camera lifts up and away, lights of the city glowing like stars |
| 14 | End | camera rises into the night sky, points of light become the Project P mark |

Then: edit clips, cut `audio/score.py` music to ~70 s, add end screen from `visuals/endscreen.*`.

Tips for the user:
- If a clip drifts or looks bad, re-run with a new seed; do not edit the last frame.
- Keep the camera words the same across clips ("smooth forward motion") so speed stays steady.
