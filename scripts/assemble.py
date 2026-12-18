#!/usr/bin/env python3
"""Place cues on a timeline, mix, optionally mux into a video.
assemble.py cues.json OUT_MIX.wav [--video IN.mp4 --out FINAL.mp4] [--duck] [--length SECONDS]
cues.json: [{"id","type","file","start","gain_db"}...]  (type music => ducked under dialogue/vo with --duck)"""
import argparse, json, subprocess, sys

p = argparse.ArgumentParser(); p.add_argument("cues"); p.add_argument("mix")
p.add_argument("--video"); p.add_argument("--out"); p.add_argument("--duck", action="store_true")
p.add_argument("--length", type=float)
a = p.parse_args()
cues = [c for c in json.load(open(a.cues)) if c.get("file")]
if not cues: sys.exit("no cues with files")

def dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", f]).strip())
length = a.length or (dur(a.video) if a.video else max(c["start"] + dur(c["file"]) for c in cues))

inputs, chains, voice, music = [], [], [], []
for i, c in enumerate(cues):
    inputs += ["-i", c["file"]]
    ms = int(round(c.get("start", 0) * 1000))
    lab = f"c{i}"
    chains.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,volume={c.get('gain_db',0)}dB,"
                  f"adelay={ms}|{ms},apad=whole_dur={length}[{lab}]")
    (music if c.get("type") == "music" else voice).append(f"[{lab}]")
g = []
if voice:
    g.append(f"{''.join(voice)}amix=inputs={len(voice)}:normalize=0:duration=longest[vox]")
if music:
    g.append(f"{''.join(music)}amix=inputs={len(music)}:normalize=0:duration=longest[mus]")
if voice and music and a.duck:
    g.append("[vox]asplit=2[vox1][key]")
    g.append("[mus][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[musd]")
    g.append("[vox1][musd]amix=inputs=2:normalize=0:duration=longest[pre]")
elif voice and music:
    g.append("[vox][mus]amix=inputs=2:normalize=0:duration=longest[pre]")
else:
    g.append(f"[{'vox' if voice else 'mus'}]anull[pre]")
g.append(f"[pre]alimiter=limit=0.89,atrim=0:{length}[out]")
fc = ";".join(chains + g)
subprocess.run(["ffmpeg", "-y", "-hide_banner", "-v", "error", *inputs, "-filter_complex", fc,
                "-map", "[out]", "-ar", "48000", a.mix], check=True)
print(json.dumps({"mix": a.mix, "length": length, "cues": len(cues)}))
if a.video:
    out = a.out or a.video.rsplit(".", 1)[0] + "_audio.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-v", "error", "-i", a.video, "-i", a.mix,
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", out], check=True)
    print(json.dumps({"video_out": out}))
