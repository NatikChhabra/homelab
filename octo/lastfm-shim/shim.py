# Stand-in for ws.audioscrobbler.com: Last.fm now needs Pro for API keys, so Octo's
# outside search (track.search, artist.gettoptracks, artist.search, album.search) is answered
# from Apple's free iTunes Search API (no key; Deezer search returns nothing in this region).
# Anything else gets Last.fm's own error, as before.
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

H = {"track.search": track_search, "artist.gettoptracks": artist_top,
     "artist.search": artist_search, "album.search": album_search}

class R(BaseHTTPRequestHandler):
    def go(self, p):
        fn = H.get(p.get("method", "").lower())
        try:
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
