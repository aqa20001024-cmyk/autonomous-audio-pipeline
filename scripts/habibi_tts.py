#!/usr/bin/env python3
"""Local, free Arabic dialect TTS with Habibi-TTS (F5-TTS based). Writes WAV directly to disk.
habibi_tts.py OUT.wav --text "..." | --text-file F  [--dialect IRQ] [--ref-audio R.wav --ref-text "..."]
              [--model Specialized|Unified] [--speed 1.0] [--nfe 32]
Without --ref-audio, uses the bundled Iraqi sample voice (assets/IRQ.wav).
One-time install: see SKILL.md "Habibi-TTS setup". Weights: CC-BY-NC-SA-4.0 (non-commercial)."""
import argparse, os, subprocess, sys

def _pick(env, *cands):
    if os.environ.get(env): return os.environ[env]
    return next((c for c in cands if os.path.exists(c)), cands[0])
HOME = _pick("HABIBI_HOME", "/opt/habibi-tts", "/home/user/swivid/habibi-tts")
VENV = _pick("HABIBI_VENV", "/opt/habibi-venv", "/home/user/habibi-venv")
ASSETS = os.path.join(HOME, "src/habibi_tts/assets")
DEFAULT_REF = {"IRQ": ("IRQ.wav", "يعني ااا ما نقدر ناخذ وقت أكثر، ااا لأنه شروط كلش يحتاجلها وقت.")}

p = argparse.ArgumentParser(); p.add_argument("out")
g = p.add_mutually_exclusive_group(required=True); g.add_argument("--text"); g.add_argument("--text-file")
p.add_argument("--dialect", default="IRQ"); p.add_argument("--model", default="Specialized")
p.add_argument("--ref-audio"); p.add_argument("--ref-text"); p.add_argument("--speed", type=float, default=1.0)
p.add_argument("--nfe", type=int, default=32)
a = p.parse_args()
cli = os.path.join(VENV, "bin/habibi-tts_infer-cli")
if not os.path.exists(cli):
    sys.exit("Habibi-TTS not installed: follow SKILL.md 'Habibi-TTS setup'")
text = a.text if a.text is not None else open(a.text_file, encoding="utf-8").read().strip()
if a.ref_audio:
    if not a.ref_text: sys.exit("--ref-text (exact transcript of the reference audio) is required with --ref-audio")
    ref, rtext = os.path.abspath(a.ref_audio), a.ref_text
else:
    if a.dialect not in DEFAULT_REF: sys.exit(f"no bundled reference for {a.dialect}; pass --ref-audio/--ref-text")
    f, rtext = DEFAULT_REF[a.dialect]; ref = os.path.join(ASSETS, f)
out = os.path.abspath(a.out); os.makedirs(os.path.dirname(out), exist_ok=True)
env = dict(os.environ, HF_HUB_DISABLE_XET="1")   # Xet CAS host may be blocked; classic HF download works
cmd = [cli, "-m", a.model, "--dialect", a.dialect, "--ref_audio", ref, "--ref_text", rtext,
       "--gen_text", text, "--speed", str(a.speed), "--nfe_step", str(a.nfe),
       "-o", os.path.dirname(out), "-w", os.path.basename(out)]
r = subprocess.run(cmd, env=env, cwd=os.path.join(HOME, "src/habibi_tts"), capture_output=True, text=True)
if r.returncode or not os.path.exists(out):
    sys.exit("Habibi-TTS failed:\n" + "\n".join(l for l in r.stderr.splitlines()[-15:]))
d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                   capture_output=True, text=True).stdout.strip()
print(f'{{"ok": {str(bool(d) and float(d) > 0).lower()}, "out": "{out}", "duration": {d or 0}}}')
