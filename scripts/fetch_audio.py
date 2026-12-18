#!/usr/bin/env python3
"""Download audio (URL, data: URI, .b64 file or local path) into a folder and verify it.
Usage: fetch_audio.py OUT_DIR SRC [SRC...]      |  fetch_audio.py --verify-only FILE [FILE...]
Writes/updates OUT_DIR/manifest.json. Exit code 1 if any item failed."""
import base64, hashlib, json, os, shutil, ssl, subprocess, sys, time, urllib.parse, urllib.request

CA = "/root/.ccr/ca-bundle.crt"

def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
        "format=duration,format_name:stream=codec_name,sample_rate,channels,codec_type",
        "-of", "json", path], capture_output=True, text=True)
    if r.returncode:
        return None, r.stderr.strip()[:300]
    j = json.loads(r.stdout)
    a = [s for s in j.get("streams", []) if s.get("codec_type") == "audio"]
    if not a:
        return None, "no audio stream"
    dur = float(j.get("format", {}).get("duration") or 0)
    # decode test: actually decode the whole stream
    d = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"], capture_output=True, text=True)
    if d.returncode or dur <= 0:
        return None, f"decode failed or zero duration: {d.stderr.strip()[:300]}"
    return {"codec": a[0].get("codec_name"), "sample_rate": int(a[0].get("sample_rate", 0)),
            "channels": a[0].get("channels"), "duration": round(dur, 3),
            "container": j["format"].get("format_name")}, None

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def name_for(src):
    p = urllib.parse.urlparse(src).path
    n = os.path.basename(p) or f"audio_{int(time.time())}.mp3"
    return n

def expiry_info(url):
    """Return epoch expiry of a signed URL if it carries one (S3/GCS/R2/Azure/CloudFront styles)."""
    q = {k.lower(): v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
    if "expires" in q and q["expires"].isdigit(): return int(q["expires"])
    if "x-amz-date" in q and "x-amz-expires" in q:
        t = time.mktime(time.strptime(q["x-amz-date"], "%Y%m%dT%H%M%SZ")) - time.timezone
        return int(t + int(q["x-amz-expires"]))
    if "x-goog-date" in q and "x-goog-expires" in q:
        t = time.mktime(time.strptime(q["x-goog-date"], "%Y%m%dT%H%M%SZ")) - time.timezone
        return int(t + int(q["x-goog-expires"]))
    return None

def diagnose_403(url, errs):
    host = urllib.parse.urlparse(url).hostname
    proxy = any("agent proxy" in e or "Tunnel connection failed: 403" in e or "CONNECT tunnel failed" in e for e in errs)
    if proxy:
        return f"NETWORK: host '{host}' blocked by the session allowlist -> update_environment add_allowed_hosts [{host}]"
    exp = expiry_info(url)
    if exp and exp < time.time():
        return f"EXPIRED signed URL (expired {int(time.time()-exp)}s ago) -> request a fresh URL from the tool (e.g. ElevenLabs creative_get_generations / Fish get_speech) or use the official API binary route"
    if exp:
        return f"URL signed and not expired (expires in {int(exp-time.time())}s) -> AUTH/permission refused by '{host}': check the URL is complete and the account can read it; prefer the official API binary route"
    return f"HTTP 403 from '{host}' (not the proxy): auth missing, URL expired/revoked, or permission -> get a fresh URL or use the official API binary route"

def download(url, dest):
    errs = []
    ctx = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()
    for attempt in range(3):  # route 1: urllib (honours HTTPS_PROXY)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "audio-pipeline/1.0"})
            with urllib.request.urlopen(req, timeout=60, context=ctx) as r, open(dest, "wb") as f:
                ctype = r.headers.get("Content-Type", "")
                shutil.copyfileobj(r, f)
            if "text/html" in ctype:
                errs.append("urllib: got HTML, not audio"); break
            return None
        except Exception as e:
            errs.append(f"urllib: {e}")
            if "agent proxy" in str(e) or "403" in str(e) or "401" in str(e): break  # retrying won't help
            time.sleep(2 ** attempt)
    # route 2: curl
    r = subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "120", "-o", dest, url],
                       capture_output=True, text=True)
    if r.returncode == 0:
        return None
    errs.append(f"curl: {r.stderr.strip()[:200]}")
    allerr = errs + [r.stderr]
    if any(("403" in e or "401" in e) for e in allerr):
        errs.append("DIAGNOSIS: " + diagnose_403(url, allerr))
    return "; ".join(errs)

def fetch(src, out_dir):
    if src.startswith("data:"):
        header, b64 = src.split(",", 1)
        ext = header.split("/")[1].split(";")[0] if "/" in header else "bin"
        dest = os.path.join(out_dir, f"audio_{int(time.time()*1000)}.{ext}")
        open(dest, "wb").write(base64.b64decode(b64)); return dest, None
    if src.endswith(".b64") and os.path.exists(src):
        dest = os.path.join(out_dir, os.path.basename(src)[:-4])
        open(dest, "wb").write(base64.b64decode(open(src).read())); return dest, None
    if os.path.exists(src):
        dest = os.path.join(out_dir, os.path.basename(src))
        if os.path.abspath(src) != os.path.abspath(dest): shutil.copy2(src, dest)
        return dest, None
    dest = os.path.join(out_dir, name_for(src))
    err = download(src, dest)
    if err and os.path.exists(dest): os.remove(dest)
    return dest, err

def check(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return {"path": path, "ok": False, "error": "missing or empty"}
    info, err = probe(path)
    if err: return {"path": path, "ok": False, "error": err, "bytes": os.path.getsize(path)}
    return {"path": path, "ok": True, "bytes": os.path.getsize(path), "sha256": sha(path), **info}

def main(a):
    if not a: sys.exit(__doc__)
    if a[0] == "--verify-only":
        res = [check(p) for p in a[1:]]
    else:
        out = a[0]; os.makedirs(out, exist_ok=True)
        mf = os.path.join(out, "manifest.json")
        man = json.load(open(mf)) if os.path.exists(mf) else {}
        res = []
        for src in a[1:]:
            dest, err = fetch(src, out)
            r = {"path": dest, "ok": False, "error": err} if err else check(dest)
            r["source"] = src; res.append(r)
            if r["ok"]: man[os.path.basename(dest)] = r
        json.dump(man, open(mf, "w"), indent=2, ensure_ascii=False)
    for r in res:
        print(("ok    " if r["ok"] else "FAIL  ") + json.dumps(r, ensure_ascii=False))
    sys.exit(0 if all(r["ok"] for r in res) else 1)

if __name__ == "__main__":
    main(sys.argv[1:])
