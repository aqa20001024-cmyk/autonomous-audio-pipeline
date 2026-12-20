"""Build the word-behind-head video. Settings live in config.json."""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

C = json.load(open("config.json"))
W, H, FPS = 720, 1280, 30
N = len(os.listdir("work/rgb"))
words = json.load(open("work/words.json"))
big = next(w for w in words if w["w"] == C["big_word"])
F0 = round(big["s"] * FPS)  # frame where the big word is said


def frame(i): return np.asarray(Image.open(f"work/rgb/{i:04d}.png").convert("RGB"), np.float32)
def alpha(i): return np.asarray(Image.open(f"work/alpha/{i:04d}.png").convert("L"), np.float32) / 255


# ---------- big word ----------
def word_layer(size):
    f = ImageFont.truetype(C["big_font"], size)
    if C.get("big_font_weight"): f.set_variation_by_name(C["big_font_weight"])
    box = f.getbbox(C["big_word"], direction="rtl", language="ar")
    img = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
    ImageDraw.Draw(img).text((-box[0], -box[1]), C["big_word"], font=f, fill=255, direction="rtl", language="ar")
    return img

# font size giving the requested width
size = 100
for _ in range(4):
    size = int(size * C["big_width"] * W / word_layer(size).width)
WORD = word_layer(size)
ww, wh = WORD.size

a0 = alpha(F0)
mid = a0[:, int(W * 0.3):int(W * 0.7)]
head_top = int(np.argmax((mid > 0.5).any(1)))

def coverage(top):
    left = (W - ww) // 2
    ink = np.asarray(WORD, np.float32) / 255 > 0.5
    sub = a0[top:top + wh, left:left + ww]
    if sub.shape != ink.shape: return 0
    return float((sub[ink] > 0.5).mean())

if C.get("big_top") is not None:          # manual placement from an edit
    top = int(C["big_top"])
else:
    top = int(head_top - (1 - C["head_overlap"]) * wh)
    while coverage(top) < C["min_cover"] and top < head_top - 0.1 * wh:
        top += 2
cx, cy = W / 2, top + wh / 2
cov = coverage(top)

POP = [0.80, 0.90, 0.98, 1.04, 1.05, 1.02, 1.00]
POP = [min(s, W / ww) for s in POP]
color = np.array(C["big_color"], np.float32)

def word_mask(k):
    s = POP[min(k, len(POP) - 1)]
    m = WORD.resize((max(1, round(ww * s)), max(1, round(wh * s))), Image.LANCZOS)
    out = Image.new("L", (W, H), 0)
    out.paste(m, (round(cx - m.width / 2), round(cy - m.height / 2)))
    return np.asarray(out, np.float32) / 255


# ---------- captions ----------
cf = ImageFont.truetype(C["cap_font"], round(C["cap_size"] * W))
if C.get("cap_weight"): cf.set_variation_by_name(C["cap_weight"])
space = cf.getlength(" ")
groups = C["groups"]           # list of lists of word indexes
cap_y = C.get("cap_y")
if cap_y is None:
    cap_y = top + wh + C["cap_gap"]
cap_y = int(min(max(cap_y, 0.15 * H), 0.65 * H - cf.size * 1.6))

def caption_layer(t):
    g = None
    for gi, grp in enumerate(groups):
        if t >= words[grp[0]]["s"]: g = grp
    if g is None: return None
    widths = [cf.getlength(words[i]["w"], direction="rtl", language="ar") for i in g]
    total = sum(widths) + space * (len(g) - 1)
    x = W / 2 + total / 2  # right-to-left: first word on the right
    txt = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(txt)
    for i, wdt in zip(g, widths):
        x -= wdt
        if t >= words[i]["s"]:
            d.text((x, cap_y), words[i]["w"], font=cf, fill=255, direction="rtl", language="ar")
        x -= space
    sh = Image.new("L", (W, H), 0)
    sh.paste(txt, (0, C["shadow_offset"]))
    sh = sh.filter(ImageFilter.GaussianBlur(C["shadow_blur"]))
    return np.asarray(txt, np.float32) / 255, np.asarray(sh, np.float32) / 255 * C["shadow_opacity"]


def render(i):
    img = frame(i)
    if F0 <= i <= C.get("big_end_frame", 10**9):
        m = word_mask(i - F0)[..., None]
        person = alpha(i)[..., None]
        img = img * (1 - m * (1 - person)) + color * m * (1 - person)
    cap = caption_layer(i / FPS)
    if cap:
        txt, sh = cap
        img = img * (1 - sh[..., None])
        img = img * (1 - txt[..., None]) + 255 * txt[..., None]
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    out = sys.argv[1]; still = sys.argv[2]
    print(f"head top y={head_top}  word top={top} height={wh}  head covers {cov:.0%} of letters  captions y={cap_y}")
    Image.fromarray(render(C["still_frame"])).save(still)
    if "--still" in sys.argv: sys.exit()
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", "input/talking.mp4", "-map", "0:v", "-map", "1:a", "-c:a", "copy",
        "-vf", "scale=in_range=pc:out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
        "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for i in range(N):
        enc.stdin.write(render(i).tobytes())
    enc.stdin.close(); enc.wait()
    print("done", out)
