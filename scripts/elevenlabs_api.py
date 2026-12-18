#!/usr/bin/env python3
"""Official ElevenLabs REST API -> binary audio saved straight to disk (no signed URLs).

  elevenlabs_api.py preflight
  elevenlabs_api.py voices [--search TEXT]
  elevenlabs_api.py history [--limit 10]
  elevenlabs_api.py history-audio HISTORY_ITEM_ID OUT.mp3            # re-download a past generation, free
  elevenlabs_api.py tts VOICE_ID OUT.(mp3|wav) (--text "..." | --text-file F)
        [--model eleven_v3] [--lang ar] [--stability 0.4] [--similarity 0.8] [--style 0.5]
        [--speed 1.0] [--seed N] [--format mp3_44100_192|pcm_44100|...]

The key: read from env ELEVENLABS_API_KEY if set; otherwise a placeholder is sent and the session's
network proxy injects the real key saved as an environment network secret. The key is never printed,
logged or written to disk by this script."""
import argparse, json, os, ssl, subprocess, sys, urllib.error, urllib.parse, urllib.request, wave

API = "https://api.elevenlabs.io"
CA = "/root/.ccr/ca-bundle.crt"
KEY = os.environ.get("ELEVENLABS_API_KEY") or "proxy-injected"   # placeholder; never echo
CTX = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()

def call(method, path, body=None, accept="application/json"):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "xi-api-key": KEY, "Accept": accept, "Content-Type": "application/json",
        "User-Agent": "audio-pipeline/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=300, context=CTX) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
    except urllib.error.URLError as e:
        msg = str(e.reason)
        return 0, {}, msg.encode()

def diagnose(status, body):
    t = body[:400].decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
    if status == 0 and ("403" in t or "agent proxy" in t or "Tunnel" in t):
        return "NETWORK: api.elevenlabs.io blocked by the session allowlist -> save an ElevenLabs credential for this host with request_credential (that also allows the host), or add the host with update_environment."
    if status == 401 and "missing_permissions" in t:
        import re
        perm = (re.findall(r"permission (\w+)", t) or ["?"])[0]
        return f"PERMISSION: the saved API key is valid but restricted and lacks '{perm}'. Ask the user to enable it on the key (ElevenLabs > Developers > API keys) or use the MCP tool for that step."
    if status == 401:
        return "AUTH: missing/invalid API key -> request_credential host=api.elevenlabs.io header_name=xi-api-key. Never ask the user to paste the key in chat."
    if status == 403:
        return f"FORBIDDEN by ElevenLabs (plan/permission/key scope): {t}"
    if "paid_plan_required" in t:
        return f"PLAN: this voice/format needs a paid ElevenLabs plan via the API (nothing was charged). Fall back: premade voice, or MCP creative_generate_speech + immediate download, or Fish Audio. Detail: {t[:200]}"
    if status == 402 or "quota" in t.lower() or "credits" in t.lower():
        return f"QUOTA: not enough credits: {t}"
    if status == 429:
        return "RATE LIMIT: wait and retry once (this is not a new generation)."
    return f"HTTP {status}: {t}"

def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try: return float(r.stdout.strip())
    except ValueError: return 0.0

def save_audio(raw, out, fmt):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if fmt.startswith("pcm_"):          # raw 16-bit mono PCM -> wrap as WAV, lossless
        rate = int(fmt.split("_")[1])
        with wave.open(out, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(raw)
    else:
        open(out, "wb").write(raw)
    d = probe(out)
    ok = os.path.getsize(out) > 0 and d > 0
    print(json.dumps({"ok": ok, "out": out, "bytes": os.path.getsize(out), "duration": round(d, 3)}))
    if not ok: sys.exit(1)

def main():
    p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("preflight")
    v = sp.add_parser("voices"); v.add_argument("--search")
    h = sp.add_parser("history"); h.add_argument("--limit", type=int, default=10)
    ha = sp.add_parser("history-audio"); ha.add_argument("item"); ha.add_argument("out")
    t = sp.add_parser("tts"); t.add_argument("voice"); t.add_argument("out")
    g = t.add_mutually_exclusive_group(required=True); g.add_argument("--text"); g.add_argument("--text-file")
    t.add_argument("--model", default="eleven_v3"); t.add_argument("--lang", default=None)
    t.add_argument("--stability", type=float, default=0.4); t.add_argument("--similarity", type=float, default=0.8)
    t.add_argument("--style", type=float, default=0.5); t.add_argument("--speed", type=float, default=1.0)
    t.add_argument("--seed", type=int); t.add_argument("--format", default=None)
    a = p.parse_args()

    if a.cmd == "preflight":
        # Free probes only. TTS is probed with a non-existent voice: 404 voice_not_found = permission OK,
        # nothing is generated or charged.
        out = {}
        s, _, b = call("POST", "/v1/text-to-speech/000000000000000000000000?output_format=mp3_44100_128",
                       {"text": "x", "model_id": "eleven_v3"}, accept="audio/mpeg")
        if s == 404 and b"voice_not_found" in b: out["text_to_speech"] = "ok"
        else: out["text_to_speech"] = diagnose(s, b)
        for name, path in [("subscription(user_read)", "/v1/user/subscription"),
                           ("history(speech_history_read)", "/v1/history?page_size=1"),
                           ("voices(voices_read)", "/v2/voices?page_size=1")]:
            s, _, b = call("GET", path)
            if s == 200 and name.startswith("subscription"):
                j = json.loads(b); out[name] = f"ok, remaining chars {(j.get('character_limit') or 0)-(j.get('character_count') or 0)}"
            else:
                out[name] = "ok" if s == 200 else diagnose(s, b)
        out["ok"] = out["text_to_speech"] == "ok"
        print(json.dumps(out, indent=1)); sys.exit(0 if out["ok"] else 1)
    if a.cmd == "voices":
        q = f"?search={urllib.parse.quote(a.search)}" if a.search else ""
        s, _, b = call("GET", "/v2/voices" + q)
        if s != 200: sys.exit(diagnose(s, b))
        for vv in json.loads(b).get("voices", []):
            print(json.dumps({"voice_id": vv["voice_id"], "name": vv.get("name"),
                              "labels": vv.get("labels"), "category": vv.get("category")}, ensure_ascii=False))
        return
    if a.cmd == "history":
        s, _, b = call("GET", f"/v1/history?page_size={a.limit}")
        if s != 200: sys.exit(diagnose(s, b))
        for it in json.loads(b).get("history", []):
            print(json.dumps({k: it.get(k) for k in ("history_item_id", "voice_name", "model_id", "date_unix", "text")},
                             ensure_ascii=False)[:300])
        return
    if a.cmd == "history-audio":
        s, _, b = call("GET", f"/v1/history/{a.item}/audio", accept="audio/mpeg")
        if s != 200: sys.exit(diagnose(s, b))
        save_audio(b, a.out, "mp3"); return
    if a.cmd == "tts":
        text = a.text if a.text is not None else open(a.text_file, encoding="utf-8").read()
        fmt = a.format or ("pcm_44100" if a.out.lower().endswith(".wav") else "mp3_44100_192")
        body = {"text": text, "model_id": a.model,      # text sent verbatim: diacritics, dialect spelling, [audio tags] kept
                "voice_settings": {"stability": a.stability, "similarity_boost": a.similarity,
                                   "style": a.style, "use_speaker_boost": True, "speed": a.speed}}
        if a.lang: body["language_code"] = a.lang
        if a.seed is not None: body["seed"] = a.seed
        s, hdr, b = call("POST", f"/v1/text-to-speech/{a.voice}?output_format={fmt}", body,
                         accept="audio/wav" if fmt.startswith("pcm") else "audio/mpeg")
        if s != 200:
            # do NOT retry automatically: a retry could be a second paid generation
            sys.exit(diagnose(s, b))
        save_audio(b, a.out, fmt)
        rid = hdr.get("request-id") or hdr.get("history-item-id")
        if rid: print(json.dumps({"request_id": rid, "note": "record in cues.json; re-download via history-audio, never regenerate"}))

if __name__ == "__main__":
    main()
