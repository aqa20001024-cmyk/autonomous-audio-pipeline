import json, subprocess, sys, numpy as np
from faster_whisper import WhisperModel
src, out = sys.argv[1], sys.argv[2]
raw = subprocess.run(["ffmpeg","-v","error","-i",src,"-vn","-ac","1","-ar","16000","-f","s16le","-"],capture_output=True,check=True).stdout
audio = np.frombuffer(raw, np.int16).astype(np.float32)/32768.0
np.save("work/audio16k.npy", audio)
m = WhisperModel("small", device="cpu", compute_type="int8", download_root="models/whisper")
segs, info = m.transcribe(audio, word_timestamps=True, beam_size=5)
words = [dict(w=w.word.strip(), s=round(w.start,3), e=round(w.end,3), p=round(w.probability,2)) for s in segs for w in s.words]
json.dump(dict(lang=info.language, words=words), open(out,"w"), ensure_ascii=False, indent=1)
print(info.language, info.language_probability)
for w in words: print(w)
