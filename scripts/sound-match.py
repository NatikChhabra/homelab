# Sound-matched new music. Not by artist: by how songs SOUND (key and minor/major, chord colour,
# tempo, energy, brightness, how much a song builds/switches), weighted by what is actually played.
#   python sound-match.py taste   -> analyse the library, sort it into sound types (cached by file mtime)
#   python sound-match.py hourly  -> refresh taste, test ~60 unheard songs' 30 s previews, keep the
#                                    ones that sound like a type, push them into Octo import lists
# Needs NAVIDROME_USER/NAVIDROME_PASS (secrets.env), ffmpeg on PATH, librosa + scikit-learn.
import os, sys, re, json, time, calendar, random, hashlib, secrets, subprocess, collections, http.cookiejar
import urllib.parse, urllib.request
import numpy as np
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # song titles in any script

MUSIC, DATA = "C:/Media/music", "C:/ServerData/Octo/sound-match"
FEAT, STATE = f"{DATA}/library-features.json", f"{DATA}/state.json"
U, P = os.environ.get("NAVIDROME_USER", ""), os.environ.get("NAVIDROME_PASS", "")
SR, CLIP = 22050, 30
K = 4                        # sound types
TRY_PER_RUN, ADD_PER_TYPE, KEEP_PER_TYPE = 160, 8, 40
KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

def pcm(src, start=0.0):
    out = subprocess.run(["ffmpeg", "-v", "quiet", "-ss", str(start), "-t", str(CLIP), "-i", src,
                          "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, timeout=120).stdout
    return np.frombuffer(out, dtype=np.float32)

def duration(path):
    r = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, timeout=60).stdout.strip()
    return float(r or 0)

def features(y):
    import librosa
    if len(y) < SR * 10: return None
    chroma = librosa.feature.chroma_cqt(y=y, sr=SR).mean(axis=1)
    sm = [np.corrcoef(np.roll(KS_MAJ, k), chroma)[0, 1] for k in range(12)]
    sn = [np.corrcoef(np.roll(KS_MIN, k), chroma)[0, 1] for k in range(12)]
    minor = float(max(sn) > max(sm)); tonic = int(np.argmax(sn) if minor else np.argmax(sm))
    harmony = np.roll(chroma, -tonic); harmony = harmony / (harmony.sum() + 1e-9)   # chord shape, key-free
    tonnetz = librosa.feature.tonnetz(y=librosa.effects.harmonic(y), sr=SR).mean(axis=1)
    tempo = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=SR)[0])[0])
    rms = librosa.feature.rms(y=y)[0]
    seg = np.array([s.mean() for s in np.array_split(rms, 10)])                   # energy per 3 s
    switch = float(np.abs(np.diff(seg)).max() / (seg.mean() + 1e-9))              # biggest jump
    cent = librosa.feature.spectral_centroid(y=y, sr=SR)[0].mean()
    contrast = librosa.feature.spectral_contrast(y=y, sr=SR).mean(axis=1)
    mfcc = librosa.feature.mfcc(y=y, sr=SR, n_mfcc=13).mean(axis=1)
    h, p = librosa.effects.hpss(y)
    perc = float((p ** 2).sum() / ((h ** 2).sum() + (p ** 2).sum() + 1e-9))
    return {"minor": minor, "harmony": harmony.tolist(), "tonnetz": tonnetz.tolist(), "tempo": tempo,
            "energy": float(rms.mean()), "dynamics": float(seg.std() / (seg.mean() + 1e-9)), "switch": switch,
            "bright": float(cent), "contrast": contrast.tolist(), "mfcc": mfcc.tolist(), "perc": perc}

GROUPS = {"harmony": 3.0, "tonnetz": 2.0, "minor": 2.5, "switch": 1.5, "dynamics": 1.0, "tempo": 1.0,
          "energy": 1.0, "bright": 1.0, "perc": 1.0, "contrast": 1.0, "mfcc": 1.0}   # chords & mode count most
def vec(f):
    parts = []
    for g, w in GROUPS.items():
        v = np.atleast_1d(np.array(f[g], dtype=float))
        parts.append(v * w / np.sqrt(len(v)))
    return np.concatenate(parts)

def test_one(cand):
    import tempfile
    try:
        url = preview(cand)
        if not url: return cand, None
        tmp = os.path.join(tempfile.gettempdir(), f"sm-{os.getpid()}-{random.randrange(10**9)}.m4a")
        urllib.request.urlretrieve(url, tmp)
        try: return cand, features(pcm(tmp))
        finally: os.remove(tmp)
    except Exception:
        return cand, None

def lib_one(path):
    d = duration(path)
    return path, features(pcm(path, max(0.0, d * 0.45 - CLIP / 2)))

def call(port, ep, **q):
    s = secrets.token_hex(6)
    q.update(u=U, t=hashlib.md5((P + s).encode()).hexdigest(), s=s, v="1.16.1", c="Octo", f="json")
    req = urllib.request.Request(f"http://localhost:{port}/rest/{ep}?" + urllib.parse.urlencode(q, doseq=True),
                                 headers={"User-Agent": "Octo/1.11.0 (Android)"})
    return json.load(urllib.request.urlopen(req, timeout=120))["subsonic-response"]

def norm(s):
    s = re.sub(r"\(.*?\)|\[.*?\]|- .*(remaster|version|edit|mix|live|from).*", "", s.lower())
    return re.sub(r"[^a-z0-9]", "", s)

def load(p, d):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return d

CATS = {  # playlist -> genre words that put a library song in it (songs without a genre go by sound)
    "Bollywood": ("indian", "bollywood", "filmi", "hindi", "punjabi", "desi"),
    "Indie & Alt": ("indie", "alternative", "rock", "folk", "dream", "shoegaze", "grunge", "punk"),
    "Beats": ("hip", "rap", "electronic", "dance", "house", "soul", "r&b", "funk", "disco", "edm"),
    "Pop": ("pop", "j-pop", "k-pop", "singer"),
}
TERMS = {  # where unheard songs for each playlist come from (Deezer playlist searches; genres, never artists)
    "Bollywood": ["bollywood", "hindi indie", "hindi love", "bollywood sad", "desi indie", "punjabi", "hindi acoustic", "new hindi"],
    "Indie & Alt": ["indie", "alternative", "indie rock", "bedroom pop", "indie folk", "dream pop", "sad indie", "new indie"],
    "Beats": ["indie electronic", "synthpop", "alt r&b", "electronic pop", "chill beats", "dance pop", "alt hip hop", "new electronic"],
    "Pop": ["pop", "sad pop", "new pop", "pop hits", "chill pop", "acoustic pop", "viral", "love songs"],
}
def cat_of(genre):
    g = (genre or "").lower()
    return next((c for c, words in CATS.items() if any(x in g for x in words)), None)

def taste():
    """Analyse new/changed library files and weight them by plays and stars, per category."""
    from concurrent.futures import ProcessPoolExecutor
    songs, off = [], 0
    while True:
        g = call(4533, "search3", query='""', songCount=500, songOffset=off, artistCount=0, albumCount=0).get("searchResult3", {}).get("song", [])
        songs += g
        if len(g) < 500: break
        off += 500
    starred = {s["id"] for s in call(4533, "getStarred2").get("starred2", {}).get("song", [])}
    cache = load(FEAT, {})
    # Navidrome reports Artist/Album/Track paths; the files are flat "Artist - Title.ext" (Octo's layout).
    AUDIO = (".flac", ".mp3", ".m4a", ".opus", ".ogg", ".wav", ".aac")
    files = {}
    for root, _, names in os.walk(MUSIC):
        if "/." in root.replace("\\", "/"): continue
        for n in names:
            if n.lower().endswith(AUDIO):
                files.setdefault(norm(os.path.splitext(n)[0]), os.path.join(root, n).replace("\\", "/"))
    todo = []
    for s in songs:
        path = f"{MUSIC}/{s['path']}"
        if not os.path.exists(path):
            path = files.get(norm(f"{s['artist']} - {s['title']}")) or files.get(norm(s["title"]))
        if not path: continue
        key = f"{path}|{int(os.path.getmtime(path))}"
        s["_key"] = key
        if key not in cache: todo.append(path)
    if todo:
        print(f"analysing {len(todo)} library songs ...", flush=True)
        with ProcessPoolExecutor(max_workers=3) as ex:
            for path, f in ex.map(lib_one, todo):
                cache[f"{path}|{int(os.path.getmtime(path))}"] = f
        json.dump(cache, open(FEAT, "w", encoding="utf-8"))
    rows = [(s, cache[s["_key"]]) for s in songs if s.get("_key") in cache and cache[s["_key"]]]
    X = np.array([vec(f) for _, f in rows])
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    w = np.array([1 + s.get("playCount", 0) + (10 if s["id"] in starred else 0) for s, _ in rows], dtype=float)
    names = list(CATS)
    labels = np.array([names.index(c) if (c := cat_of(s.get("genre"))) else -1 for s, _ in rows])
    cents = np.array([np.average(Z[labels == i], axis=0, weights=w[labels == i]) if (labels == i).any() else np.zeros(Z.shape[1]) for i in range(len(names))])
    for j in np.where(labels == -1)[0]:          # no genre tag: file it where it sounds like it belongs
        labels[j] = int(np.argmin(((cents - Z[j]) ** 2).sum(1)))
    types, med = [], {k: np.median([f[k] for _, f in rows]) for k in ("energy", "switch")}
    for i, n in enumerate(names):
        idx = np.where(labels == i)[0]
        if not len(idx): types.append({"name": n, "share": 0, "songs": 0, "sound": "", "examples": []}); continue
        fs = [rows[j][1] for j in idx]; ww = w[idx]
        avg = lambda k: float(np.average([f[k] for f in fs], weights=ww))
        sound = f"{round(avg('minor') * 100)}% minor key, ~{round(avg('tempo'))} bpm, " + \
                ("big switches" if avg("switch") > med["switch"] * 1.1 else "smooth") + ", " + \
                ("soft" if avg("energy") < med["energy"] * 0.9 else "loud" if avg("energy") > med["energy"] * 1.1 else "mid energy")
        top = [rows[j][0] for j in idx[np.argsort(-ww)][:5]]
        types.append({"name": n, "share": round(float(ww.sum() / w.sum()) * 100), "songs": int(len(idx)), "sound": sound,
                      "examples": [f"{s['artist']} - {s['title']}" for s in top]})
    model = {"mu": mu.tolist(), "sd": sd.tolist(), "Z": Z.tolist(), "w": w.tolist(), "labels": labels.tolist(), "types": types,
             "keys": [f"{norm(s['artist'])}|{norm(s['title'])}" for s, _ in rows],
             "plays": [s.get("playCount", 0) for s, _ in rows],
             "lib_all": [[norm(s["artist"]), norm(s["title"])] for s in songs]}
    st = load(STATE, {}); st["model"] = model; json.dump(st, open(STATE, "w", encoding="utf-8"))
    for t in sorted(types, key=lambda t: -t["share"]):
        print(f"{t['share']:>3}% of listening  {t['name']:<12} {t['songs']:>3} songs  sound: {t['sound']}\n      most played: {' | '.join(t['examples'][:4])}")
    return model

def deezer(path, **q):
    u = "https://api.deezer.com/" + path + ("?" + urllib.parse.urlencode(q) if q else "")
    with urllib.request.urlopen(u, timeout=15) as r: return json.load(r)

JUNK = re.compile(r"karaoke|instrumental|tribute|in the style of|originally performed|made famous|"
                  r"sped up|slowed|8d audio|nightcore|lullaby rendition|piano version|\bcover\b|extended mix|club mix|original mix|minutes of madness|dub mix|12\" ", re.I)

def candidates(cat, seen, owned):
    """Unheard songs from Deezer playlists for this category's genres (never by artist)."""
    terms = TERMS[cat][:]; random.shuffle(terms); out = {}
    for t in terms[:8]:
        try: pls = deezer("search/playlist", q=t, limit=15).get("data", [])
        except Exception: continue
        for pl in random.sample(pls, min(3, len(pls))):
            try: rows = deezer(f"playlist/{pl['id']}/tracks", limit=150).get("data", [])
            except Exception: continue
            for d in rows:
                k = (norm(d["artist"]["name"]), norm(d["title"]))
                if k in owned or "|".join(k) in seen: continue
                if JUNK.search(d["title"]) or JUNK.search(d["artist"]["name"]): continue
                out[k] = {"artist": d["artist"]["name"], "title": d["title"], "rank": d.get("rank", 0)}
    items = list(out.values()); random.shuffle(items)
    return items

def preview(c):
    q = urllib.parse.urlencode({"term": f"{c['artist']} {c['title']}", "entity": "song", "limit": 5})
    rows = json.load(urllib.request.urlopen("https://itunes.apple.com/search?" + q, timeout=15)).get("results", [])
    r = next((r for r in rows if norm(r.get("trackName", "")) == norm(c["title"]) and r.get("previewUrl")), None)
    return r and r["previewUrl"]

def push(lists):
    jar = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def admin(path, body=None, method="POST"):
        req = urllib.request.Request("http://localhost:5274/api/admin/" + path, method=method,
            data=json.dumps(body if body is not None else {}).encode() if method != "GET" else None,
            headers={"Content-Type": "application/json", "X-Octo-Admin": "1"})
        return json.load(jar.open(req, timeout=120))
    admin("browse/auth", {"username": U, "password": P})
    existing = admin("imports", method="GET")["overview"]["lists"]
    for name, songs in lists.items():
        if not songs: continue
        for l in [l for l in existing if l["name"] == name]:
            try: admin(f"imports/lists/{l['id']}", method="DELETE")
            except Exception as e: print("could not replace", name, e)
        # Octo leaves the old list's playlist in Navidrome: remove every same-named one, so there is only ever one
        for pl in call(4533, "getPlaylists").get("playlists", {}).get("playlist", []):
            if pl["name"] == name: call(4533, "deletePlaylist", id=pl["id"])
        r = admin("imports/text", {"name": name, "text": "\n".join(f"{s['artist']} - {s['title']}" for s in songs)})
        admin(f"imports/lists/{r['listId']}/playlist", {"on": True}); admin(f"imports/lists/{r['listId']}/fetch", {"on": True})

def refresh_stations():
    """Picks are served to Octo's radio as tag stations (lastfm-shim reads state.json); rebuild them now."""
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def post(path, body):
        req = urllib.request.Request("http://localhost:5274/api/admin/" + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Octo-Admin": "1"})
        return json.load(op.open(req, timeout=120))
    post("browse/auth", {"username": U, "password": P})
    print("stations:", post("lastfm/radio/refresh", {"user": U}))

LISTEN = "C:/ServerData/Octo/config/listening"

def feedback(st):
    """Learn from the stations: played through (scrobbled) or hearted = liked, started then not finished = skipped."""
    ids = {}
    for pl in call(5274, "getPlaylists").get("playlists", {}).get("playlist", []):
        if pl["name"].startswith("New"):
            for e in call(5274, "getPlaylist", id=pl["id"]).get("playlist", {}).get("entry", []):
                ids[e["id"]] = f"{norm(e['artist'])}|{norm(e['title'])}"
                if e.get("starred"): st["liked"][ids[e["id"]]] = time.time()
    logs = subprocess.run(["docker", "logs", "octo", "--since", "3h"], capture_output=True, text=True, errors="ignore", timeout=120)
    for line in (logs.stdout + logs.stderr).splitlines():
        m = re.search(r"^(\S+Z).*STREAM-IN .*id=(\S+)", line)
        if m and m.group(2) in ids: st["started"].setdefault(ids[m.group(2)], m.group(1))
    done = {}
    for f in os.listdir(LISTEN) if os.path.isdir(LISTEN) else []:
        if f.endswith(".jsonl"):
            for line in open(os.path.join(LISTEN, f), encoding="utf-8", errors="ignore"):
                try: r = json.loads(line)
                except ValueError: continue
                done[f"{norm(r['artist'])}|{norm(r['title'])}"] = r["playedAt"]
    for k, t in list(st["started"].items()):
        if k in done and done[k] >= t[:19]: st["liked"][k] = time.time(); st["skipped"].pop(k, None)
        elif time.time() - calendar.timegm(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S")) > 2 * 3600 and k not in st["liked"]:  # UTC
            st["skipped"][k] = time.time()
    print(f"learning: {len(st['liked'])} liked, {len(st['skipped'])} skipped from the stations")

def hourly():
    import tempfile
    model = taste()
    st = load(STATE, {}); st.setdefault("seen", []); st.setdefault("picked", {}); st.setdefault("given", {}); found_any = False
    for k in ("liked", "skipped", "started", "feat"): st.setdefault(k, {})
    try: feedback(st)
    except Exception as e: print("feedback failed:", e)
    Z, w, labels = np.array(model["Z"]), np.array(model["w"]), np.array(model["labels"])
    mu, sd = np.array(model["mu"]), np.array(model["sd"])
    Zn = Z / np.linalg.norm(Z, axis=1, keepdims=True)
    now = time.time()
    # learning from use: a song this job brought in that is still unplayed after 14 days counts against its sound
    neg = np.array([i for i, k in enumerate(model["keys"]) if k in st["given"] and now - st["given"][k] > 14 * 86400 and model["plays"][i] == 0], dtype=int)
    print(f"learning: {len(neg)} picked songs left unplayed for 2 weeks are treated as misses")
    unit = lambda v: np.array(v) / np.linalg.norm(v)
    LIKED = np.array([unit(st["feat"][k]) for k in st["liked"] if k in st["feat"]]).reshape(-1, Z.shape[1])
    SKIP = np.array([unit(st["feat"][k]) for k in st["skipped"] if k in st["feat"]]).reshape(-1, Z.shape[1])
    def closeness(zn, c):
        m = np.where(labels == c)[0]; sims = Zn[m] @ zn
        top = np.argsort(-sims)[:5]; sc = float(np.average(sims[top], weights=w[m][top]))
        if len(neg): sc -= 0.5 * max(0.0, float((Zn[neg] @ zn).max()) - 0.5)
        if len(LIKED): sc += 0.3 * max(0.0, float((LIKED @ zn).max()) - 0.5)    # sounds like a pick you kept
        if len(SKIP): sc -= 0.6 * max(0.0, float((SKIP @ zn).max()) - 0.5)     # sounds like one you skipped
        return sc
    owned = {tuple(x) for x in model["lib_all"]}
    seen = set(st["seen"]); tried_all = 0
    names = [t["name"] for t in model["types"]]
    for c, cat in enumerate(names):
        m = np.where(labels == c)[0]
        if len(m) < 3: continue
        own = [np.sort(Zn[m] @ Zn[i])[-6:-1].mean() for i in m]
        bar = float(np.percentile(own, 60))          # closer than most songs you already have here
        found, tried = [], 0
        from concurrent.futures import ProcessPoolExecutor
        pool = []
        for cand in candidates(cat, seen, owned):
            if len(pool) >= int(TRY_PER_RUN / len(names) * 1.6): break   # some have no preview
            seen.add(f"{norm(cand['artist'])}|{norm(cand['title'])}"); pool.append(cand)
        with ProcessPoolExecutor(max_workers=2) as ex:   # 8 starved the host of memory and hung Docker (2026-12-15)
            for cand, f in ex.map(test_one, pool):
                if not f or tried >= TRY_PER_RUN // len(names): continue
                tried += 1
                z = (vec(f) - mu) / sd; zn = z / np.linalg.norm(z)
                sc = closeness(zn, c)
                if sc >= bar:
                    pop = min(1.0, np.log10(1 + cand.get("rank", 0)) / 6)      # Deezer rank ~0..1M -> 0..1
                    found.append((sc - bar + 0.03 * pop, cand)); st["feat"][f"{norm(cand['artist'])}|{norm(cand['title'])}"] = z.tolist()
        tried_all += tried
        name = "New - " + cat
        add = [dict(cand, score=round(sc, 4), added=now) for sc, cand in sorted(found, key=lambda x: -x[0])[:ADD_PER_TYPE]]
        found_any = found_any or bool(add)
        for a in add: st["given"][f"{norm(a['artist'])}|{norm(a['title'])}"] = now
        keep = [x for x in st["picked"].get(name, []) if f"{norm(x['artist'])}|{norm(x['title'])}" not in st["skipped"]
                and (f"{norm(x['artist'])}|{norm(x['title'])}" in st["liked"] or now - x.get("added", now) < 7 * 86400)]
        # best match first; a pick you played through or hearted outranks everything
        rank = lambda x: (f"{norm(x['artist'])}|{norm(x['title'])}" in st["liked"], x.get("score", 0))
        st["picked"][name] = sorted(add + keep, key=rank, reverse=True)[:KEEP_PER_TYPE]
        print(f"{name}: tested {tried}, {len(found)} sound right, added {[a['artist'] + ' - ' + a['title'] for a in add]}")
    mix = sorted((s for v in st["picked"].values() for s in v[:15]), key=lambda x: -x.get("score", 0))
    lists = {k: v for k, v in st["picked"].items() if v}; lists["New For You"] = mix
    st["seen"] = list(seen)[-20000:]; json.dump(st, open(STATE, "w", encoding="utf-8"))
    if found_any: refresh_stations()

if __name__ == "__main__":
    if sys.argv[1:] == ["fill"]:                     # one-off: start each playlist with a dozen songs
        TRY_PER_RUN, ADD_PER_TYPE = 600, 30; sys.argv = sys.argv[:1] + ["hourly"]
    {"taste": taste, "hourly": hourly}[sys.argv[1] if len(sys.argv) > 1 else "hourly"]()
