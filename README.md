# Autonomous Audio Pipeline (Claude skill)

A Claude Code skill for producing audio in any project: voice-over, dialogue (including Iraqi Arabic),
sound effects and music beds. It generates with Habibi-TTS (local), Fish Audio or the ElevenLabs API,
saves the audio as local files, verifies it, cleans and levels it with FFmpeg, and mixes it into
videos and animation.

Install: copy this folder to `~/.claude/skills/autonomous-audio-pipeline/`, or upload it as a zip in
claude.ai → Settings → Capabilities → Skills. See `SKILL.md`.

Contains no API keys: keys are provided only as environment network secrets.
Habibi-TTS model weights are CC-BY-NC-SA-4.0 (non-commercial).
