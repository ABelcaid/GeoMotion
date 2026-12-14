#!/bin/bash
# Local, zero-cost contract tests with a stub transport.
set -euo pipefail
root="$(cd "$(dirname "$0")/../skills/geomotion/scripts" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
ffmpeg -loglevel error -f lavfi -i 'sine=frequency=440:sample_rate=24000:duration=1' tone.wav
ffmpeg -loglevel error -i tone.wav -f s16le tone.pcm
cat > curl <<'STUB'
#!/bin/bash
set -euo pipefail
[[ "$*" != *fake_key_001* && "$*" == *'--retry 0'* && "$*" == *'gemini-3.8-flash-tts:generateContent'* ]]
read -r header
[[ "$header" == 'x-goog-api-key: fake_key_001' ]]
echo call >> count
while [[ $# -gt 0 ]]; do
 case "$1" in
 -o) output="$2";shift;;
 --data-binary) input="${2#@}";shift;;
 esac
 shift
done
jq -e --rawfile plain voiceover.txt '.contents==[{parts:[{text:$plain}]}] and .generationConfig=={responseModalities:["AUDIO"],speechConfig:{voiceConfig:{voice:"voice_example"}}}' "$input" >/dev/null
if [[ "$TEST" == error ]]; then
 echo '{"error":{"message":"Invalid fake_key_001","code":400}}' > "$output"
 printf 400
else
 mime=audio/wav
 [[ "$TEST" != pcm ]] || mime=audio/L16
 base64 < "../tone.$TEST" | tr -d '\n' | jq -Rs --arg m "$mime" '{candidates:[{content:{parts:[{inlineData:{mimeType:$m,data:.}}]}}]}' > "$output"
 printf 200
fi
STUB
chmod +x curl
export PATH="$tmp:$PATH"
[[ "$(command -v curl)" == "$tmp/curl" ]]
for TEST in wav pcm error; do
 export TEST
 mkdir "$TEST"
 cd "$TEST"
 bash "$root/project.sh"
 printf 'GEMINI_API_KEY=fake_key_001\nGEMINI_VOICE_ID=voice_example\n' > .env
 printf 'A "plain" script.\nNo additions.\n' > voiceover.txt
 bash "$root/voice.sh" --dry-run
 if bash "$root/voice.sh" --take1 --dry-run; then exit 1; fi
 [[ ! -e count ]]
 if [[ "$TEST" == error ]]; then
  if bash "$root/voice.sh" --take1 > note 2>&1; then exit 1; fi
  grep -q 'Invalid' note && ! grep -q 'fake_key_001' note || exit 1
  if bash "$root/voice.sh" --take2 too-long; then exit 1; fi
 else
  bash "$root/voice.sh" --take1
  [[ -s output/voiceover.mp3 ]]
  ffmpeg -v error -i output/*take1.wav -f s16le decoded
  cmp decoded ../tone.pcm
  if bash "$root/voice.sh" --take2; then exit 1; fi
 fi
 if bash "$root/voice.sh" --take1; then exit 1; fi
 [[ "$(wc -l <count | tr -d ' ')" == 1 ]]
 cd ..
done
cd wav
export TEST=wav
if bash "$root/voice.sh" --take2 too-long --dry-run; then exit 1; fi
bash "$root/voice.sh" --take2 clearly-wrong
if bash "$root/voice.sh" --take2 too-long; then exit 1; fi
[[ "$(wc -l <count | tr -d ' ')" == 2 ]]
echo 'Offline WAV, PCM, error redaction and request limits passed.'
