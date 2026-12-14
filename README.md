# GeoMotion

Turn a geography question into a vertical video for YouTube Shorts, TikTok, or Instagram Reels. GeoMotion is a standalone Codex skill. It researches the topic, writes a narration, plans the camera, and renders the video on your computer.

> $geomotion Create a 30-second video in English about why the Strait of Gibraltar matters. Label Spain and Morocco, show the shipping routes, and use my attached recording.

The default export is a **1080 × 1920 H.264 MP4 at 30 fps**. The map combines a 3D globe, real elevation data, animated routes, geographic labels, and word-by-word captions. You can add local Sentinel-2 satellite imagery for close-ups.

## Install in Codex

Paste this into Codex once the repository is available on GitHub.

```text
Use $skill-installer to install https://github.com/ABelcaid/GeoMotion/tree/main/skills/geomotion
```

For a local installation, copy the [skills/geomotion](skills/geomotion) folder into `~/.codex/skills/`. The resulting path should be `~/.codex/skills/geomotion/SKILL.md`. Start a new Codex session and type `$geomotion`.

## Make your first video

Open a fresh project folder in Codex and try this prompt. The silent example requires internet access for public geography data and no API key.

```text
$geomotion Make a 12-second silent video about Mount Fuji.
Start in orbit, zoom in on Japan, and label the summit.
Use English captions. Show me the preview and export the MP4.
```

GeoMotion writes `story.json` and `voiceover.txt` into the film folder. Look in `output/` for the preview, credits, and completed video. The silent export is `silent.mp4` and the narrated export is `reel.mp4`.

### Voice options

- **Your recording** — Attach a WAV or MP3 and ask GeoMotion to use it.
- **Gemini narration** — In the film folder, enter your own `GEMINI_API_KEY` and `GEMINI_VOICE_ID` privately in the ignored `.env` file. Use a separate key for speech. Each request can cost money. The helper makes one authorized request and never retries automatically. See [voice settings and limits](skills/geomotion/references/voice.md).
- **Silent** — Ask for a silent export. You still get captions and a script.

## Requirements and examples

Tested on Apple Silicon with Python 3.13. The renderer requires OpenGL 3.3 with support for 8192-pixel textures. Install FFmpeg with libx264, ffprobe, jq, Bash, and curl. Codex can set up the Python packages from [requirements.txt](skills/geomotion/requirements.txt).

For a reproducible starting point, copy [Mount Fuji](examples/fuji.json) or [Gibraltar](examples/gibraltar.json) to a new film folder as `story.json`. Follow the [rendering instructions](skills/geomotion/SKILL.md). Each film supports one detailed region and a global overview. See the [story format](skills/geomotion/references/story.md) for camera controls and optional satellite mosaics. Routes are illustrative and terrain height is exaggerated.

Run `bash tests/voice.sh` from this repository to check the request format, WAV and PCM handling, error redaction, and take limits with a local mock. The test makes no paid requests.

## License and credits

GeoMotion code uses the [MIT License](LICENSE). Data and fonts retain their own licenses. Include the generated `output/credits.txt` with published videos, especially on platforms that strip MP4 metadata.

Sources include [Solar System Scope](https://www.solarsystemscope.com/textures/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [Mapzen terrain](https://github.com/tilezen/joerd/blob/master/docs/attribution.md), [Inter](https://github.com/rsms/inter) under SIL OFL, and optional [Copernicus Sentinel-2](https://registry.opendata.aws/sentinel-2-l2a-cogs/).
