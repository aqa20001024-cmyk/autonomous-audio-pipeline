#!/usr/bin/env python3
"""Clean / level / convert one audio file with FFmpeg.
process_audio.py IN OUT [--trim] [--lufs -16] [--denoise] [--rate 48000] [--mono] [--fade 0.01]"""
import argparse, json, re, subprocess, sys

p = argparse.ArgumentParser(); p.add_argument("inp"); p.add_argument("out")
p.add_argument("--trim", action="store_true", default=True); p.add_argument("--no-trim", dest="trim", action="store_false")
p.add_argument("--lufs", type=float, default=-16.0); p.add_argument("--denoise", action="store_true")
p.add_argument("--rate", type=int, default=48000); p.add_argument("--mono", action="store_true")
p.add_argument("--fade", type=float, default=0.01)
a = p.parse_args()

pre = ["highpass=f=60"]
if a.denoise: pre.append("afftdn=nf=-25")
if a.trim:
    pre.append("silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.15")
    pre += ["areverse", "silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.15", "areverse"]
pre_f = ",".join(pre)
# pass 1: measure
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", a.inp, "-af",
    f"{pre_f},loudnorm=I={a.lufs}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
    capture_output=True, text=True)
m = json.loads(re.findall(r"\{[^{}]*\}", r.stderr, re.S)[-1])
ln = (f"loudnorm=I={a.lufs}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
      f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
af = f"{pre_f},{ln},afade=t=in:d={a.fade}"
cmd = ["ffmpeg", "-y", "-hide_banner", "-v", "error", "-i", a.inp, "-af", af, "-ar", str(a.rate)]
if a.mono: cmd += ["-ac", "1"]
subprocess.run(cmd + [a.out], check=True)
print(json.dumps({"out": a.out, "input_lufs": m["input_i"], "target_lufs": a.lufs}))
