import os, sys, time
from PIL import Image
import onnxruntime as ort
from rembg import new_session, remove
os.environ.setdefault("U2NET_HOME", "models/rembg")
start = int(sys.argv[1]); end = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
o = ort.SessionOptions(); o.enable_cpu_mem_arena = False; o.enable_mem_pattern = False
s = new_session("birefnet-portrait", sess_opts=o)
files = sorted(f for f in os.listdir("work/frames") if start <= int(f[:4]) <= end)
t = time.time()
for i, f in enumerate(files):
    out = f"work/alpha/{f}"
    if os.path.exists(out): continue
    m = remove(Image.open(f"work/frames/{f}").convert("RGB"), session=s, only_mask=True)  # soft 0-255 mask
    m.save(out)
    print(f"{i+1}/{len(files)} {time.time()-t:.0f}s", flush=True)
