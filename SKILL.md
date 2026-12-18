---
name: autonomous-audio-pipeline
description: Autonomous Audio Pipeline — use for EVERY task in any project that needs audio - voiceover, narration, dialogue, character voices, TTS, Arabic / Iraqi-dialect speech, sound effects, ambience, music beds, podcasts, audiobooks, game/app sounds, or adding/fixing sound in video or animation. Generates via the official ElevenLabs API (binary audio saved straight to local MP3/WAV) or Fish Audio, verifies files, cleans/levels them with FFmpeg/pydub without flattening emotion, syncs them to scenes and mixes/muxes them into the deliverable. Arabic triggers - صوت، تعليق صوتي، حوار، دبلجة، لهجة عراقية، مؤثرات صوتية، موسيقى خلفية.
---

# Autonomous Audio Pipeline (v2)

Run the whole audio chain yourself, for every project. Ask the user to download/re-upload a file
only after every technical route below failed, and say which routes failed and why.
`SKILL_DIR` = this skill's folder.

## Hard rules
1. **Never expose API keys.** Keys live only as environment network secrets (`request_credential`),
   injected by the proxy. Never ask for a key in chat, never print/echo/log it, never write it to files,
   cues.json, commits or command lines. Scripts send a placeholder; the proxy replaces it.
2. **No paid generation without need.** Reuse first: files already in `audio_assets/`, ElevenLabs history
   (`elevenlabs_api.py history` / `history-audio`, free), Fish `list_speech_history`, Fish
   `search_sound_effects` (free). Never re-run a generation to "retry" — a failed request that returned
   no audio is checked (history) before anything new is spent. Check balance before batches.
3. **Never claim success unverified.** A file exists only after it was saved and ffprobe decoded it with
   duration > 0 (scripts print `"ok": true`). A mix/mux is done only after ffprobe shows the streams.
4. Voice rights: clone only with confirmed consent. Respect per-project rules (e.g. ANIME MODE).

## Step 0 — Preflight (before any execution)
```bash
python3 SKILL_DIR/scripts/elevenlabs_api.py preflight     # network + auth + remaining characters
```
- `NETWORK` → host blocked: call `request_credential` for `api.elevenlabs.io` (saving it also allows
  the host), or `update_environment` add_allowed_hosts for non-secret hosts.
- `AUTH` (401) → `request_credential` host `api.elevenlabs.io`, header_name `xi-api-key`, no prefix.
- Fish downloads need host `platform.r2.fish.audio` allowed. Check `ffmpeg`, `ffprobe`, `pydub`
  (`pip install pydub audioop-lts` on Python ≥3.13).
- Not enough credits → tell the user before starting; don't half-generate a scene.
Only start generating when preflight is `ok`.

## Step 1 — Plan cues
`audio_assets/cues.json`, one entry per cue:
`{"id":"sc01_l01","type":"dialogue|vo|sfx|music","speaker":"...","text":"...","voice_id":"...","start":12.4,"gain_db":0,"file":null,"source":null}`
`start` = seconds on the final timeline (from script/scene cut list/animation frames ÷ fps).

## Step 2 — Generate → binary → local file immediately
**Preferred: official ElevenLabs API, binary response, written straight to disk** (no signed URLs):
```bash
python3 SKILL_DIR/scripts/elevenlabs_api.py tts VOICE_ID audio_assets/raw/sc01_l01.wav --text-file line.txt --lang ar
python3 SKILL_DIR/scripts/elevenlabs_api.py tts VOICE_ID audio_assets/raw/sc01_l01.mp3 --text "..."      # mp3_44100_192
```
`.wav` output requests `pcm_44100` (lossless) and wraps it as WAV — use it for editing/animation;
MP3 at 192 kbps for light deliverables. Record `file` + `request_id` in cues.json at once.
Voices: `elevenlabs_api.py voices --search arabic`; voice_id only from that list or the user.

**Free local route for Arabic dialects — Habibi-TTS** (no credits, no plan limits, WAV straight to disk;
dialects IRQ, MSA, SAU, UAE, ALG, EGY, MAR specialised; OMN, TUN, LEV, SDN, LBY via Unified):
```bash
python3 SKILL_DIR/scripts/habibi_tts.py audio_assets/raw/sc01_l01.wav --text-file line.txt --dialect IRQ \
        [--ref-audio voice.wav --ref-text "exact words of voice.wav"]
```
- Voice = the reference clip (5–10 s of clean speech + its exact transcript). One fixed reference per character
  keeps the voice consistent. Clone only voices the user owns or has consent for.
- Output 24 kHz mono, about −28 LUFS → always run `process_audio.py` (to −16 LUFS, `--rate 48000`).
- Speed on CPU: ~1 min per 5 s line (model load included). Batch lines with a text file per line.
- **Licence: model weights are CC-BY-NC-SA-4.0 — non-commercial only.** For paid/commercial work use
  Fish Audio or ElevenLabs instead, and tell the user.
- Emotion comes from the reference clip's delivery (no tags): use an emotional reference for emotional lines.

Habibi-TTS setup: installed automatically by the Default environment's setup script into
`/opt/habibi-tts` + `/opt/habibi-venv` (CPU torch 2.8.0, torchaudio pinned 2.8.0). The same script also
pre-downloads the Iraqi model (Specialized/IRQ, ~1.35 GB) and the vocos vocoder into the HF cache, so the
first generation needs no download (works with HF_HUB_OFFLINE=1). Other dialects download on first use. If `/opt/habibi-venv` is missing (other environment, or the
setup failed), run the same steps by hand:
```bash
git clone --depth 1 https://github.com/SWivid/habibi-tts /opt/habibi-tts
python3 -m venv /opt/habibi-venv
/opt/habibi-venv/bin/pip install "torch==2.8.0" "torchaudio==2.8.0" --index-url https://download.pytorch.org/whl/cpu
/opt/habibi-venv/bin/pip install -e /opt/habibi-tts
/opt/habibi-venv/bin/pip install "torchaudio==2.8.0" --index-url https://download.pytorch.org/whl/cpu  # f5-tts pulls a newer one -> undefined symbol
```
`habibi_tts.py` sets `HF_HUB_DISABLE_XET=1` itself (cas-server.xethub.hf.co may be blocked; classic download works).

**Route selection (decided by preflight + first response, never by retrying):**
Order for Arabic dialect dialogue: Habibi-TTS (free, non-commercial) → Fish Audio `drama-3` →
ElevenLabs (API on a paid plan, else MCP). Pick a paid route first when the work is commercial or
when the line needs tag-driven emotion that Habibi's reference clip can't give.
- API `PLAN` / `paid_plan_required` (free ElevenLabs accounts cannot use library/community voices — which
  includes almost all Iraqi voices — via the API, and `pcm_*` / 192 kbps need paid tiers; the refusal costs
  nothing): don't loop over voices. For Iraqi dialect go to Fish Audio (`drama-3`), or ElevenLabs MCP if the
  user wants that exact voice. On a paid plan the API route above is always first.
- Free-tier format: `mp3_44100_128`. Convert to WAV locally for editing (no quality gain, but no further loss).

Other routes, in order:
- Fish Audio `text_to_speech` (strong for Iraqi dialect with `drama-3`/`s3-pro`; its `audio_url` is
  permanent) → fetch with `fetch_audio.py` right away.
- ElevenLabs MCP (`creative_generate_speech`) when the API route is unavailable: its links are **signed and
  expire** — download the moment the run completes; if expired, get a fresh one with
  `creative_get_generations` (spends no credits), never regenerate.
- SFX: Fish `search_sound_effects` (free) → else `generate_sound_effect`.

## Preserving voice quality, emotion and Iraqi Arabic
- Send text **verbatim**: keep the dialect spelling (گ، چ، ڤ، شگد، هسه، ماكو، اكو…), diacritics that steer
  pronunciation, and emotion/audio tags (`[whispering]`, `[sad]`, `[laughing]`, `[sighing]`…). Do not
  "correct" dialect to MSA, do not strip tashkeel, do not translate.
- ElevenLabs: model `eleven_v3` (best emotion + audio tags, Arabic) with `--lang ar`; stability 0.3–0.5 for
  expressive lines (higher = flatter), similarity 0.75–0.85, style 0.3–0.6, speaker boost on. Use one voice
  per character for the whole project; pass `--seed` to make re-takes consistent.
- Fish: `drama-3` for acted dialogue, `s3-pro` for clean narration; bracket directions like `[Iraqi dialect, warm]`.
- Processing must not flatten performance: lossless WAV/PCM masters, no extra MP3 generations,
  `loudnorm` in linear mode (keeps dynamics), gentle trim that keeps 150 ms and breaths, no denoise
  unless there is real noise, no pitch/time changes.
- Listen-check by transcription when unsure: Fish `speech_to_text` / ElevenLabs `creative_transcribe_audio`
  compared with the script (flag missing words, wrong dialect words).

## Step 3 — Fetch anything that came as a URL or data
```bash
python3 SKILL_DIR/scripts/fetch_audio.py audio_assets/raw <url|data:uri|file.b64|path> ...
```
urllib → curl → base64/data → local copy, writes `manifest.json` (bytes, codec, rate, channels, duration, sha256).
**HTTP 403/401 triage** (the script prints a `DIAGNOSIS`):
1. *Proxy refusal* (`agent proxy`, `CONNECT tunnel failed`) → network permission: allow the exact host.
2. *Signed URL expired* (Expires / X-Amz-Expires / X-Goog-Expires in the past) → request a fresh URL from
   the tool that made it, or re-download through the official API (`history-audio`). Never regenerate.
3. *Not expired but refused* → authentication/permission: check credential for that host and account access.
Retry a 403 only after changing what caused it.

## Step 4 — Process
```bash
python3 SKILL_DIR/scripts/process_audio.py IN OUT.wav [--lufs -16] [--no-trim] [--denoise] [--rate 48000] [--mono]
```
Dialogue/VO −16 LUFS (online video), −23 broadcast; SFX relative to dialogue; music −28…−22 and `--duck`.

## Step 5 — Use local files automatically in video/animation
Always build from the local processed files in `audio_assets/`, never from URLs.
```bash
python3 SKILL_DIR/scripts/assemble.py audio_assets/cues.json audio_assets/mix.wav --video IN.mp4 --out FINAL.mp4 --duck
```
Places cues at `start`, applies `gain_db`, ducks music under dialogue, muxes (video copied, AAC 192k).
For animation pipelines, also give per-line WAVs with stable names (`sc01_l01_<speaker>.wav`) and their
durations to the lip-sync / timing step; frame = start × fps. Games/apps: export per-cue files in the
format the engine expects (`.ogg`/`.wav`).

## Step 6 — Final check & report
`fetch_audio.py --verify-only FINAL` + ffprobe streams + loudness (`ffmpeg -af ebur128`). Report per cue
whether it was reused / API-generated / library, what was spent, and anything that failed — plainly.
