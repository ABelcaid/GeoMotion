# Story format

[story.json](story.json) is a runnable 12-second example. Use JSON numbers and longitude before latitude throughout. West and south are negative.

- `title` sets MP4 metadata. `seconds` is an integer. `center` is the primary [longitude, latitude] used to fetch two nested elevation windows at zooms 8 and 11, with absolute latitude up to 80°. The rest of the globe uses the lower-resolution Earth texture. Use one detailed region per film.
- `sources` lists direct fact and imagery URLs. `credit` appends attribution for additional assets. Solar System Scope CC BY 4.0 imagery and Mapzen terrain are credited automatically. Review [terrain attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) for region-specific requirements and append applicable credits.
- `camera` contains increasing [seconds, longitude, latitude, slant range in km, heading degrees clockwise from north, tilt degrees from nadir] rows. Start at 0 and end at the movie duration. A cubic interpolator smooths the track and interpolates range logarithmically. For space use 17,000–22,000 km, a country 1,000–5,000 km, local relief 35–180 km. Keep tilt near zero for orbit and typically below 40° for close terrain. Add intermediate keys to control speed. The track takes the shortest longitude wrap.
- `shots` contains increasing `at` start seconds from zero, ≥1 second apart. Each shot lasts until the next. `say` is the plain narration for that shot. `caption` is one to three short lines. Prefix each highlighted word with an asterisk, e.g. `["Only *14 *km","between shores."]`. Keep words short enough to read and text concise. The renderer reveals words within each scene, without assuming exact word timestamps.
- Optional shot fields are `heading` (short upper title), `labels` (arrays of [name, longitude, latitude]) and `lines` (array of paths, each a list of at least two [longitude, latitude] waypoints). Labels fade outside the mobile-safe area. Check each path against land and water, include intermediate points, and independently verify any displayed measurements. Paths interpolate geography and do not measure distance.
- `sync` optionally replaces automatic gap placement with a list of [quiet source second, desired output second]. Use increasing source times and nondecreasing nonnegative offsets within the difference between video and speech duration. Example: `[[4.2,4.6],[10.1,11.0]]` adds 0.4 s then another 0.5 s. Remaining time pads the tail. Locate quiet regions with `ffmpeg -i output/voiceover.mp3 -af silencedetect=n=-40dB:d=0.2 -f null -`. Change the timing of shots to follow narration when there is no room for extra pauses.

## Sentinel detail

The default texture is global. For close terrain use a licensed local mosaic. These optional commands search public Sentinel-2 COGs at the focus and use curl to download selected true-color GeoTIFFs, potentially hundreds of MB each. Use dates and IDs for the new topic. Examine the catalog's cloud scores and bounding boxes. Prefer one acquisition date. Search adjacent points if the focus straddles multiple tiles.

```bash
.venv/bin/python "$SKILL/scripts/satellite.py" --list 2024-01-01 2024-04-30
.venv/bin/python "$SKILL/scripts/satellite.py" --build S2A_54STE_20240322_0_L2A --km 28
```

Inspect `assets/survey.jpg`. If usable, merge `assets/detail.json` into the story, keeping existing source URLs and credits. When supplied directly, `assets/satellite.jpg` must be a north-up EPSG:4326 raster with `detail_bounds` in [west, north, east, south] order and the correct `credit`. Avoid imagery spanning the antimeridian. No political boundaries are inferred. Verify the specific geography shown. Re-run the preview after changes.

For tests use `render --width 540`. The full export defaults to 1080 × 1920 at 30 fps. The narrated file is `output/reel.mp4`, the silent one is `output/silent.mp4`. Re-rendering replaces the corresponding output only after verification.
