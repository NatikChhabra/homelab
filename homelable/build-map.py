# Rebuilds the Homelable map from scratch (2026-12-05). Run: python build-map.py
# Close any open Homelable editor tab first: the editor saves its own copy and would overwrite this.
# Symmetric grid for the 1920x1080 kiosk (live view, zoom 1, ~985 px visible height):
#   top row  = network strip, 6 equal tiles, straight horizontal links
#   middle   = server box, flanked by two mirrored side columns of equal size
import json, os, urllib.request

B = "http://localhost:3002/api/v1"
# Personal values (password, addresses, names) live in map-local.json next to this file; git ignores it.
LOCAL = json.load(open(os.environ.get("MAP_LOCAL") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "map-local.json"), encoding="utf-8"))
PW = LOCAL["password"]

def call(m, p, b=None, tok=None):
    h = {"Content-Type": "application/json"}
    if tok: h["Authorization"] = "Bearer " + tok
    r = urllib.request.Request(B + p, data=json.dumps(b).encode() if b is not None else None, method=m, headers=h)
    t = urllib.request.urlopen(r).read()
    return json.loads(t) if t else None

tok = call("POST", "/auth/login", {"username": "admin", "password": PW})["access_token"]
for e in call("GET", "/edges", tok=tok): call("DELETE", f"/edges/{e['id']}", tok=tok)
for _ in range(4):
    for n in call("GET", "/nodes", tok=tok):
        try: call("DELETE", f"/nodes/{n['id']}", tok=tok)
        except Exception: pass

def node(**k):
    i = call("POST", "/nodes", dict(k, force=True), tok=tok)["id"]
    call("PATCH", f"/nodes/{i}", {"label": k["label"], "ip": k.get("ip")}, tok=tok)  # Homelable can keep an old label for a matching item
    return i
def edge(a, b, **k): call("POST", "/edges", dict(dict(source=a, target=b, path_style="smoothstep"), **k), tok=tok)
H = "host.docker.internal"; NET = dict(check_method="ping", check_target="1.1.1.1"); NONE = dict(check_method="none")

X0, W = 15, 1860            # canvas
TOPY, TH = 10, 60           # network strip
MY, MH = 110, 855           # main row (ends at 965)
SIDE = 260; GUT = 20        # side column width and gutter
SX = X0 + SIDE + GUT; SW = W - 2 * (SIDE + GUT)   # server box: x=300, w=1320
IH = 48

# ---- top row: network strip
TILES = [("net", "isp", "Internet", LOCAL["isp"], NET), ("rt", "router", "Home router", LOCAL["router"] + " · DNS → AdGuard", NET),
         ("ap", "ap", "Wi-Fi AP", LOCAL["ap"], NET), ("ph", "iot", "Phone", LOCAL["phone"], NONE),
         ("ts", "isp", "Tailscale tailnet", "WireGuard mesh · anywhere", NONE), ("pc", "computer", "Main PC", LOCAL["pc"], NONE)]
TW = 236; TG = (W - len(TILES) * TW) / (len(TILES) - 1)
T = {}
for i, (k, typ, label, ip, chk) in enumerate(TILES):
    T[k] = node(type=typ, label=label, ip=ip, pos_x=X0 + i * (TW + TG), pos_y=TOPY, width=TW, height=TH,
                left_handles=1, right_handles=1, **chk)
side = dict(source_handle="right", target_handle="left")
edge(T["net"], T["rt"], type="fiber", label="fibre", animated="flow", **side)
edge(T["rt"], T["ap"], type="ethernet", label="LAN", **side)
edge(T["ap"], T["ph"], type="wifi", label="Wi-Fi", animated="dots", **side)
edge(T["ts"], T["pc"], type="virtual", label="WireGuard", animated="dots", **side)
edge(T["ph"], T["ts"], type="virtual", label="tailnet", animated="dots", **side)

# ---- server box
srv = node(type="server", label="Server laptop", hostname=LOCAL["hostname"],
           ip=LOCAL["server_ips"] + " · Windows 11 · 15 GB RAM · 35 apps",
           container_mode=True, pos_x=SX, pos_y=MY, width=SW, height=MH, **NONE)
edge(T["rt"], srv, type="ethernet", label="LAN", animated="flow", source_handle="bottom", target_handle="top-t")
edge(T["ts"], srv, type="virtual", label="tailnet", animated="snake", source_handle="bottom", target_handle="top-t")

GROUPS = [
    ("Media", [("Jellyfin", 8096), ("Jellyseerr", 5055), ("Sonarr", 8989), ("Radarr", 7878), ("Prowlarr", 9696), ("Bazarr", 6767), ("qBittorrent", 8080), ("FlareSolverr", "internal · Cloudflare solver"), ("WARP tunnel", "outbound proxy")]),
    ("Music", [("Navidrome", 4533), ("Octo", 5274), ("slskd", 5030), ("Last.fm stand-in", "search via Apple"), ("yt-dlp shim", "YouTube helper")]),
    ("Photos & docs", [("Immich", 2283), ("Immich ML", "face + smart search"), ("Immich database", "Postgres + Redis"), ("Paperless", 8010), ("Paperless Redis", "task queue"), ("File Browser", 8095), ("WebDAV · phone files", 8097)]),
    ("Personal", [("Vaultwarden", 8222), ("Donetick", 2021), ("openGym", 8099), ("openGym API + MCP", "backend · AI access"), ("openNutrition", 8100), ("openNutrition DB", "Postgres")]),
    ("Network", [("AdGuard Home", 3080), ("Uptime Kuma", 3001), ("Homarr", 7575), ("Glances", 61208)]),
    ("Ops", [("Portainer", 9443), ("Homelable", 3002), ("Homelable API", "map backend")]),
]
STEP = 52; GW, GG = 206, 8
inner = len(GROUPS) * GW + (len(GROUPS) - 1) * GG                 # 1276
FW = inner + 20; FX = (SW - FW) / 2
GH = 46 + max(len(a) for _, a in GROUPS) * STEP + 4               # 470
dk = node(type="groupRect", label="Docker Desktop · WSL2 · 10 GB memory cap", parent_id=srv,
          pos_x=FX, pos_y=55, width=FW, height=GH + 58, **NONE)
for gi, (g, apps) in enumerate(GROUPS):
    gid = node(type="groupRect", label=f"{g} · {len(apps)}", parent_id=dk, pos_x=10 + gi * (GW + GG), pos_y=46, width=GW, height=GH, **NONE)
    for i, (n, p) in enumerate(apps):
        ck = dict(check_method="tcp", check_target=f"{H}:{p}") if isinstance(p, int) else NONE
        node(type="docker_container", label=n, ip=f":{p}" if isinstance(p, int) else p, parent_id=gid,
             pos_x=8, pos_y=42 + i * STEP, width=GW - 16, height=44, **ck)

BY = 55 + GH + 58 + 18; BH = MH - BY - 14; HW = (FW - 20) / 2
def band(x, label, items, chk=lambda i: NONE):
    g = node(type="groupRect", label=label, parent_id=srv, pos_x=x, pos_y=BY, width=HW, height=BH, **NONE)
    step = (BH - 46) / len(items)
    for i, (typ, l, ip) in enumerate(items):
        node(type=typ, label=l, ip=ip, parent_id=g, pos_x=10, pos_y=42 + i * step, width=HW - 20, height=IH, **chk(i))
band(FX, "Native on Windows", [("server", "Gitea", ":3000 · starts with Windows"),
                               ("router", "Tailscale HTTPS", "Vaultwarden · openGym · openNutrition · tailnet only"),
                               ("computer", "Server screen", "plain black · off after 2 min")],
     chk=lambda i: dict(check_method="tcp", check_target=f"{H}:3000") if i == 0 else NONE)
band(FX + HW + 20, "Storage · 1.9 TB · 1.4 TB free", [("nas", "C: internal SSD · 477 GB", "apps · music · photos · docs · 253 GB free"),
                                                     ("nas", "D: USB disk · 500 GB", "nightly backups · 14 days · 289 GB free"),
                                                     ("nas", "E: USB disk · 1 TB", "movies · shows · anime · 869 GB free")])

# ---- mirrored side columns: top panel aligned with the Docker frame, bottom panel with the band
TOPH = 55 + GH + 58; BOTY = MY + BY; BOTH = BH
def panel(x, y, h, label, items, typ, chk, ih=IH):
    g = node(type="groupRect", label=label, pos_x=x, pos_y=y, width=SIDE, height=h, **NONE)
    step = (h - 46) / len(items)
    for i, (l, ip) in enumerate(items):
        node(type=typ, label=l, ip=ip, parent_id=g, pos_x=10, pos_y=42 + i * step, width=SIDE - 20, height=ih, **chk)
RXp = X0 + W - SIDE
panel(X0, MY, TOPH, "Scheduled jobs · 13", [("Offline playlists", "every 2 min"), ("Drive watchdog", "every 3 min"),
      ("Photo auto-sort", "every 15 min"), ("Rolling window", "every 20 min"), ("Music dupe guard", "hourly"), ("Sound match", "hourly · new songs"),
      ("Shrink library", "01:30"), ("Immich auto albums", "03:00"), ("Nightly backup", "04:00 → D:"),
      ("Update check", "04:30"), ("Server check", "05:00"), ("ListenBrainz discovery", "06:30"),
      ("Orphan cleanup", "weekly")], "generic", NONE, ih=38)
panel(RXp, MY, TOPH, "Outside services", [("Apple Music search", "Octo outside search"), ("YouTube", "previews · downloads"),
      ("Soulseek", "music downloads"), ("ListenBrainz", "weekly discovery"), ("Upstream DNS", "AdGuard → DoH"),
      ("Tailscale control", "tailnet coordination")], "isp", NET)
panel(X0, BOTY, BOTH, "Security", [("Windows firewall", "on · all profiles"), ("Nothing public", "LAN + tailnet only"),
      ("AdGuard filtering", "ads + trackers blocked")], "generic", NONE)
panel(RXp, BOTY, BOTH, "Data safety", [("Backups", "nightly · 14 days on D:"), ("Monitoring", "Uptime Kuma · 31 checks"),
      ("Health check", "daily report · 146 checks")], "generic", NONE)
print(len(call("GET", "/nodes", tok=tok)), "nodes,", len(call("GET", "/edges", tok=tok)), "edges")
