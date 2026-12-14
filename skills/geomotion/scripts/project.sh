#!/bin/bash
# Initialize the current project without executing or sharing any environment files.
set -eu
umask 077
root="$(cd "$(dirname "$0")" && pwd)"
if [[ -L .env || -d .env || -L .gitignore ]]; then
  echo 'Choose a separate project folder with a regular .env file or no .env.' >&2
  exit 1
fi
for rule in .env .script-copy .tts/ .venv/ assets/ output/ '*.wav' '*.mp3' '*.mp4'; do
  grep -qxF "$rule" .gitignore 2>/dev/null || printf '\n%s\n' "$rule" >> .gitignore
done
if [[ ! -e .env ]]; then
  voice=''
  if [[ -f "$root/voice.default" ]]; then voice="$(cat "$root/voice.default")"; fi
  printf 'GEMINI_API_KEY=\nGEMINI_VOICE_ID=%s\n' "$voice" > .env
fi
chmod 600 .env
mkdir -p assets output
echo 'Project ready. Put the voice-only Gemini key in this project’s .env for paid narration.'
