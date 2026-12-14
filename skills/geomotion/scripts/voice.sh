#!/bin/bash
# One explicitly selected, chargeable request. A failed call is never repeated.
set +x
set -euo pipefail
umask 077
fail() { printf '%s\n' "$*" >&2; exit 1; }
for bin in jq curl ffmpeg ffprobe base64; do command -v "$bin" >/dev/null || fail "Missing $bin"; done
[[ -s voiceover.txt ]] || fail 'Generate voiceover.txt first.'
[[ ! -L .tts && ! -L output ]] || fail 'Use regular project directories.'
mkdir -p .tts output
mode="${1:-}"
take=1
case "$mode" in
  --take1|--dry-run) [[ "$#" -eq 1 ]] || fail "Unexpected arguments. No request sent." ;;
  --take2)
    [[ "$#" -eq 2 ]] || fail "Unexpected arguments. No request sent."
    [[ "${2:-}" == too-long || "${2:-}" == clearly-wrong ]] || fail 'A second take requires too-long or clearly-wrong.'
    [[ -s .tts/take1/done ]] || fail 'No successful first take.'
    take=2 ;;
  --import) [[ "$#" -eq 2 && -s "${2:-}" ]] || fail 'Supply a local WAV or MP3.' ;;
  *) fail 'Use --dry-run, --take1, --take2 too-long, --take2 clearly-wrong, or --import FILE.' ;;
esac
words="$(wc -w < voiceover.txt | tr -d ' ')"
[[ "$words" -gt 0 ]] || fail 'Empty script.'
if grep -Eq '(^|[^[:alnum:]_])AI([^[:alnum:]_]|$)' voiceover.txt; then fail 'Spell out artificial intelligence.'; fi
# Parse literal values only. Do not source untrusted files or export the key.
read_setting() {
  awk -v name="$1" 'index($0,name "=")==1 {sub(/^[^=]*=/,"");sub(/\r$/,"");print;exit}' .env
}
tmp="$(mktemp -d .tts/work.XXXXXXXX)"
trap 'rm -rf -- "$tmp"' EXIT
if [[ "$mode" == --import ]]; then
  input="$2"
  wave=output/imported.wav
  [[ ! -e "$wave" && ! -e output/voiceover.mp3 ]] || fail 'Use a fresh project to import another recording.'
  ffmpeg -nostdin -v error -i "$input" -map 0:a:0 -ar 24000 -ac 1 -f s16le "$tmp/raw"
  # Some earlier exports stored an entire RIFF stream as PCM. Decode the inner file.
  if [[ "$(head -c 12 "$tmp/raw" | od -An -tx1 | tr -d ' \n')" == 52494646????????57415645 ]]; then
    cp "$tmp/raw" "$wave"
  else
    ffmpeg -v error -f s16le -ar 24000 -ac 1 -i "$tmp/raw" "$wave"
  fi
else
  [[ -f .env && ! -L .env ]] || fail 'Set up a regular .env in this project.'
  grep -qxF .env .gitignore 2>/dev/null || fail "Run project.sh to ignore .env first."
  if git ls-files --error-unmatch -- .env >/dev/null 2>&1; then fail "The project .env is tracked. Stop and secure the key."; fi
  voice="$(read_setting GEMINI_VOICE_ID)"
  [[ "$voice" =~ ^[a-zA-Z0-9_-]+$ ]] || fail 'Set GEMINI_VOICE_ID in .env.'
  jq -n --rawfile t voiceover.txt --arg voice "$voice" '{
    contents:[{parts:[{text:$t}]}],
    generationConfig:{responseModalities:["AUDIO"],speechConfig:{voiceConfig:{voice:$voice}}}
  }' > "$tmp/request"
  if [[ "$mode" == --dry-run ]]; then
    echo "$words words. Request prepared locally. No API call."
    exit 0
  fi
  [[ "$take" != 1 || ! -e output/voiceover.mp3 ]] || fail 'Working voiceover already exists.'
  key="$(read_setting GEMINI_API_KEY)"
  [[ "$key" =~ ^[a-zA-Z0-9_-]+$ ]] || fail 'Set GEMINI_API_KEY privately in the project .env.'
  folder=".tts/take$take"
  mkdir "$folder" 2>/dev/null || fail 'Take already attempted. No automatic retry.'
  wave="output/Gemini_$(date +%F)_${voice}_take${take}.wav"
  [[ ! -e "$wave" ]] || fail 'WAV already exists.'
  # Header on stdin avoids placing credentials in curl arguments or log files.
  code="$(printf 'x-goog-api-key: %s\n' "$key" | curl -q -sS --retry 0 --max-time 300 \
    -H @- -H 'Content-Type: application/json' --data-binary "@$tmp/request" \
    -o "$tmp/response" -w '%{http_code}' \
    'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent')" || fail 'Transport failed. No retry.'
  if [[ "$code" != 2?? ]] || ! jq -e '.error == null and (.candidates[0].content.parts[0].inlineData.data | type == "string" and length > 0)' "$tmp/response" >/dev/null 2>&1; then
    msg="$(jq -c '.error // .promptFeedback // .candidates[0].finishReason // "Missing audio"' "$tmp/response" 2>/dev/null || echo 'Invalid JSON')"
    fail "Gemini HTTP $code: ${msg//$key/[redacted]}. No retry."
  fi
  unset key
  jq -r '.candidates[0].content.parts[0].inlineData.data' "$tmp/response" | base64 -d > "$folder/audio.bin"
  mime="$(jq -r '.candidates[0].content.parts[0].inlineData.mimeType // "" | ascii_downcase' "$tmp/response")"
  if [[ "$(head -c 12 "$folder/audio.bin" | od -An -tx1 | tr -d ' \n')" == 52494646????????57415645 ]]; then
    mv "$folder/audio.bin" "$wave"
  elif [[ "$mime" == audio/l16* || "$mime" == audio/pcm* || -z "$mime" ]]; then
    ffmpeg -nostdin -v error -f s16le -ar 24000 -ac 1 -i "$folder/audio.bin" "$wave"
  else
    fail 'Unexpected audio format. Inspect the saved audio.bin without repeating the request.'
  fi
fi
duration="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$wave")"
ffmpeg -nostdin -v error -i "$wave" -map 0:a:0 -ar 48000 -b:a 192k "$tmp/work.mp3"
mv "$tmp/work.mp3" output/voiceover.mp3
cp voiceover.txt .tts/recorded.txt
if [[ "$mode" != --import ]]; then printf '%s\n' "$duration" > "$folder/done"; fi
awk -v s="$duration" -v n="$words" 'BEGIN { printf "%.3f seconds, %d words, %.2f words per second.\n",s,n,n/s }'
