# Stand-in for ws.audioscrobbler.com: Last.fm now needs Pro for API keys, so Octo's
# outside search (track.search, artist.gettoptracks, artist.search, album.search) is answered
# from Apple's free iTunes Search API (no key; Deezer search returns nothing in this region).
# Radio's similar/tag/chart methods come from Deezer (below). Anything else gets Last.fm's own error.
import json, socket, ssl, urllib.parse, urllib.request
_gai = socket.getaddrinfo  # this network has no IPv6 route: resolve IPv4 only
socket.getaddrinfo = lambda h, p, f=0, *a, **k: _gai(h, p, socket.AF_INET, *a, **k)
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

def itunes(term, entity, limit, attr=""):
    q = {"term": term, "entity": entity, "limit": min(int(limit or 30), 50)}
    if attr: q["attribute"] = attr
    with urllib.request.urlopen("https://itunes.apple.com/search?" + urllib.parse.urlencode(q), timeout=8) as r:
        return json.load(r).get("results", [])

def img(u):
    return [{"#text": u or "", "size": s} for s in ("small", "medium", "large", "extralarge")]

def track_search(p):
    rows = itunes(" ".join(x for x in (p.get("artist", ""), p.get("track", "")) if x), "song", p.get("limit"))
    t = [{"name": d["trackName"], "artist": d["artistName"], "url": d.get("trackViewUrl", ""),
          "listeners": str(1000 - i), "mbid": "", "image": img(d.get("artworkUrl100"))} for i, d in enumerate(rows)]
    return {"results": {"opensearch:totalResults": str(len(t)), "trackmatches": {"track": t}}}

def artist_top(p):
    a = p.get("artist", "")
    rows = [d for d in itunes(a, "song", p.get("limit"), "artistTerm") if d["artistName"].lower() == a.lower()] \
        or itunes(a, "song", p.get("limit"), "artistTerm")
    t = [{"name": d["trackName"], "playcount": str(1000 - i), "listeners": str(1000 - i), "mbid": "",
          "url": d.get("trackViewUrl", ""), "@attr": {"rank": str(i + 1)},
          "artist": {"name": d["artistName"], "mbid": "", "url": ""}, "image": img(d.get("artworkUrl100"))}
         for i, d in enumerate(rows)]
    return {"toptracks": {"track": t, "@attr": {"artist": a}}}

def artist_search(p):
    rows = itunes(p.get("artist", ""), "musicArtist", p.get("limit"))
    a = [{"name": d["artistName"], "listeners": str(1000 - i), "mbid": "", "url": d.get("artistLinkUrl", ""),
          "image": img("")} for i, d in enumerate(rows)]
    return {"results": {"opensearch:totalResults": str(len(a)), "artistmatches": {"artist": a}}}

def album_search(p):
    rows = itunes(p.get("album", ""), "album", p.get("limit"))
    a = [{"name": d["collectionName"], "artist": d["artistName"], "mbid": "", "url": d.get("collectionViewUrl", ""),
          "image": img(d.get("artworkUrl100"))} for d in rows]
    return {"results": {"opensearch:totalResults": str(len(a)), "albummatches": {"album": a}}}

# Radio (Last.fm's similar/tag/chart methods also need Pro): answered from Deezer's free API.
def deezer(path, **q):
    u = "https://api.deezer.com/" + path + ("?" + urllib.parse.urlencode(q) if q else "")
    with urllib.request.urlopen(u, timeout=8) as r:
        return json.load(r)

def dz_artist(name):
    d = deezer("search/artist", q=name, limit=5).get("data", [])
    return next((a for a in d if a["name"].lower() == name.lower()), d[0] if d else None)

def lf_track(d, i):
    return {"name": d["title"], "duration": str(d.get("duration", 0)), "playcount": str(1000 - i),
            "listeners": str(1000 - i), "match": str(round(1 - i / 200, 3)), "mbid": "", "url": d.get("link", ""),
            "artist": {"name": d["artist"]["name"], "mbid": "", "url": ""}, "@attr": {"rank": str(i + 1)},
            "image": img(d.get("album", {}).get("cover_xl"))}

def lim(p, default=50):
    return max(1, min(int(p.get("limit") or default), 250))

def artist_similar(p):
    a, n = p.get("artist", ""), lim(p)
    hit = dz_artist(a)
    rel = deezer(f"artist/{hit['id']}/related", limit=n).get("data", []) if hit else []
    return {"similarartists": {"artist": [{"name": r["name"], "match": str(round(1 - i / 100, 3)), "mbid": "",
            "url": r.get("link", ""), "image": img(r.get("picture_xl"))} for i, r in enumerate(rel)], "@attr": {"artist": a}}}

def track_similar(p):
    a, t, n = p.get("artist", ""), p.get("track", "").lower(), lim(p)
    hit = dz_artist(a)
    rows = deezer(f"artist/{hit['id']}/radio", limit=n + 10).get("data", []) if hit else []
    rows = [d for d in rows if d["title"].lower() != t][:n]
    return {"similartracks": {"track": [lf_track(d, i) for i, d in enumerate(rows)], "@attr": {"artist": a}}}

def playlist_tracks(q, n):
    # Deezer's chart and genre track lists come back empty in this region; its playlists do not.
    for pl in deezer("search/playlist", q=q, limit=3).get("data", []):
        rows = deezer(f"playlist/{pl['id']}/tracks", limit=n).get("data", [])
        if rows: return rows
    return []

def tag_top(p):
    tag = p.get("tag", "")
    if tag.lower().startswith("sm-"):  # a sound-match station: the picks sound-match.py made for it
        try: picked = json.load(open("/sm/state.json", encoding="utf-8")).get("picked", {})
        except Exception: picked = {}
        want = tag[3:].lower()
        rows = [s for name, v in picked.items() for s in v if want == "all" or name.lower().endswith(want)]
        if want == "weekly":  # ListenBrainz's weekly picks (scripts/lb-discovery.py)
            try: rows = json.load(open("/sm/discover-weekly.json", encoding="utf-8"))
            except Exception: rows = []
        if want == "all":  # ONE playlist, every method: sound picks best-first, ListenBrainz weekly mixed in 1 in 3
            sound = sorted((s for v in picked.values() for s in v), key=lambda s: -s.get("score", 0))
            try: weekly = json.load(open("/sm/discover-weekly.json", encoding="utf-8"))
            except Exception: weekly = []
            rows, seen = [], set()
            while sound or weekly:
                for src in (sound, sound, weekly):
                    if src:
                        x = src.pop(0); k = (x["artist"].lower(), x["title"].lower())
                        if k not in seen: seen.add(k); rows.append(x)
        t = [{"name": s["title"], "duration": "0", "playcount": str(1000 - i), "listeners": str(1000 - i), "mbid": "",
              "url": "", "artist": {"name": s["artist"], "mbid": "", "url": ""}, "@attr": {"rank": str(i + 1)},
              "image": img("")} for i, s in enumerate(rows[:lim(p, 250)])]
        return {"tracks": {"track": t, "@attr": {"tag": tag}}}
    rows = playlist_tracks(tag, lim(p))
    return {"tracks": {"track": [lf_track(d, i) for i, d in enumerate(rows)], "@attr": {"tag": tag}}}

def chart_top(p):
    c = p.get("country", "")
    rows = playlist_tracks(f"top {c} hits" if c else "top worldwide", lim(p))
    return {"tracks": {"track": [lf_track(d, i) for i, d in enumerate(rows)], "@attr": {"country": c}}}

def track_info(p):
    a, t = p.get("artist", ""), p.get("track", "")
    rows = itunes(f"{a} {t}", "song", 10)
    d = next((r for r in rows if r["trackName"].lower() == t.lower() and r["artistName"].lower() == a.lower()), None) \
        or next((r for r in rows if t.lower() in r["trackName"].lower()), None)
    if not d: return {"error": 6, "message": "Track not found"}
    g = d.get("primaryGenreName", "")
    return {"track": {"name": d["trackName"], "mbid": "", "url": d.get("trackViewUrl", ""),
            "duration": str(d.get("trackTimeMillis", 0)), "listeners": "1000", "playcount": "1000",
            "artist": {"name": d["artistName"], "mbid": "", "url": ""},
            "album": {"artist": d["artistName"], "title": d.get("collectionName", ""), "mbid": "", "url": "",
                      "image": img(d.get("artworkUrl100"))},
            "toptags": {"tag": [{"name": g, "url": ""}] if g else []}}}

def artist_tags(p):
    a = p.get("artist", "")
    gs = [r.get("primaryGenreName") for r in itunes(a, "musicArtist", 5) if r["artistName"].lower() == a.lower()]
    return {"toptags": {"tag": [{"count": 100, "name": g, "url": ""} for g in gs[:1] if g], "@attr": {"artist": a}}}

H = {"track.search": track_search, "artist.gettoptracks": artist_top,
     "artist.search": artist_search, "album.search": album_search,
     "artist.getsimilar": artist_similar, "track.getsimilar": track_similar,
     "tag.gettoptracks": tag_top, "chart.gettoptracks": chart_top, "geo.gettoptracks": chart_top,
     "track.getinfo": track_info, "artist.gettoptags": artist_tags}


class R(BaseHTTPRequestHandler):
    def go(self, p):
        fn = H.get(p.get("method", "").lower())
        try:
            if not fn: print("unhandled", {k: v for k, v in p.items() if k not in ("api_key", "sk", "api_sig")}, flush=True)
            code, body = (200, fn(p)) if fn else (403, {"error": 3, "message": "Pro Required"})
        except Exception as e:
            code, body = 502, {"error": 16, "message": f"Search source failed: {e}"}
        b = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        self.go({k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()})
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        self.go({k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()})
    def log_message(self, *a): pass

s = ThreadingHTTPServer(("0.0.0.0", 443), R)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain("/certs/server.crt", "/certs/server.key")
s.socket = ctx.wrap_socket(s.socket, server_side=True)
s.serve_forever()
