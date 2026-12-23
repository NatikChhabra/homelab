# New-music playlists via Octo's import feature (it downloads what's missing, ~20/hour, and keeps the playlist).
# Taste = play counts + stars in Navidrome, split by genre into types. For each type: seeds -> Octo similar songs
# (Deezer-backed) -> drop anything already owned -> one list per type, plus "New For You" mixing all types.
# Run: NAVIDROME_USER/NAVIDROME_PASS from secrets.env. Re-run weekly; it replaces its own lists.
import os, re, json, hashlib, secrets, random, collections, urllib.parse, urllib.request, http.cookiejar
U, P = os.environ["NAVIDROME_USER"], os.environ["NAVIDROME_PASS"]
PREFIX, TYPE_SIZE, MIX_PER_TYPE, PER_ARTIST, SEEDS = "New - ", 30, 12, 2, 10
TYPES = {  # name -> genre words
    "Bollywood": ("indian", "bollywood", "filmi", "hindi", "punjabi", "desi"),
    "Indie & Alt": ("indie", "alternative", "rock", "folk", "dream", "shoegaze"),
    "Beats": ("hip", "rap", "electronic", "dance", "house", "soul", "r&b", "funk", "disco"),
    "Pop": ("pop", "j-pop", "k-pop"),
}

def call(port, ep, **q):
    s = secrets.token_hex(6)
    q.update(u=U, t=hashlib.md5((P + s).encode()).hexdigest(), s=s, v="1.16.1", c="Octo", f="json")
    req = urllib.request.Request(f"http://localhost:{port}/rest/{ep}?" + urllib.parse.urlencode(q, doseq=True),
                                 headers={"User-Agent": "Octo/1.11.0 (Android)"})
    return json.load(urllib.request.urlopen(req, timeout=120))["subsonic-response"]

def norm(s):
    s = re.sub(r"\(.*?\)|\[.*?\]|- .*(remaster|version|edit|mix|live|from).*", "", s.lower())
    return re.sub(r"[^a-z0-9]", "", s)

def kind(genre):
    g = (genre or "").lower()
    for name, words in TYPES.items():
        if any(w in g for w in words): return name
    return "Pop"

# 1. library + taste
songs, off = [], 0
while True:
    g = call(4533, "search3", query='""', songCount=500, songOffset=off, artistCount=0, albumCount=0).get("searchResult3", {}).get("song", [])
    songs += g
    if len(g) < 500: break
    off += 500
lib = {(norm(s["artist"]), norm(s["title"])) for s in songs}
starred = {s["id"] for s in call(4533, "getStarred2").get("starred2", {}).get("song", [])}
weight = lambda s: s.get("playCount", 0) + (10 if s["id"] in starred else 0)
by_type = collections.defaultdict(list)
for s in sorted(songs, key=weight, reverse=True):
    by_type[kind(s.get("genre"))].append(s)
total = sum(weight(s) for s in songs) or 1
print("taste:", {k: f"{sum(weight(s) for s in v) * 100 // total}%" for k, v in by_type.items()})

# 2. candidates per type
def candidates(seed_songs):
    score, info, seen = collections.Counter(), {}, set()
    seeds = [s for s in seed_songs if not (norm(s["artist"]) in seen or seen.add(norm(s["artist"])))][:SEEDS]
    for s in seeds:
        try: sim = call(5274, "getSimilarSongs2", id=s["id"], count=50).get("similarSongs2", {}).get("song", [])
        except Exception as e: print("seed failed", s["artist"], e); continue
        for c in sim:
            k = (norm(c["artist"]), norm(c["title"]))
            if k in lib or not c["title"]: continue
            score[k] += 1; info.setdefault(k, c)
    per, out = collections.Counter(), []
    for k in sorted(score, key=lambda k: (-score[k], random.random())):
        if per[k[0]] >= PER_ARTIST: continue
        per[k[0]] += 1; out.append(info[k])
    return out

lists, used = {}, set()
for name, seed_songs in sorted(by_type.items(), key=lambda kv: len(kv[1])):  # smallest type picks first
    pick = [c for c in candidates(seed_songs) if (norm(c['artist']), norm(c['title'])) not in used][:TYPE_SIZE]
    used |= {(norm(c['artist']), norm(c['title'])) for c in pick}
    lists[PREFIX + name] = pick
mix, i = [], 0
while len(mix) < MIX_PER_TYPE * len(lists):
    added = False
    for v in lists.values():
        if i < len(v) and i < MIX_PER_TYPE: mix.append(v[i]); added = True
    i += 1
    if not added: break
lists["New For You"] = mix
for k, v in lists.items(): print(k, len(v), "e.g.", [f"{c['artist']} - {c['title']}" for c in v[:3]])

# 3. push through Octo imports (replacing our own earlier lists)
jar = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
def admin(path, body=None, method="POST"):
    req = urllib.request.Request("http://localhost:5274/api/admin/" + path, method=method,
        data=json.dumps(body if body is not None else {}).encode() if method != "GET" else None,
        headers={"Content-Type": "application/json", "X-Octo-Admin": "1"})
    return json.load(op.open(req, timeout=120))
admin("browse/auth", {"username": U, "password": P})
for l in admin("imports", method="GET")["overview"]["lists"]:
    if l["name"] in lists:
        admin(f"imports/lists/{l['id']}/fetch", {"on": False}); admin(f"imports/lists/{l['id']}/playlist", {"on": False})
        try: admin(f"imports/lists/{l['id']}", method="DELETE")
        except Exception as e: print("delete old list failed", l["name"], e)
for name, v in lists.items():
    r = admin("imports/text", {"name": name, "text": "\n".join(f"{c['artist']} - {c['title']}" for c in v)})
    lid = r["listId"]
    print(name, admin(f"imports/lists/{lid}/playlist", {"on": True})["message"][:80], "|", admin(f"imports/lists/{lid}/fetch", {"on": True})["message"][:80])
