# Hourly photo auto-sort (2026-12-05).
# 1) File Browser: loose pictures in Sync\Photos and Sync\Photos\Screenshots & pictures
#    are moved (never copied) into folders by where they came from.
# 2) Immich: rescans the "File Browser Photos" library (read-only view of the same files,
#    no copies), then puts every photo that is in no album into the right album.
# Key: IMMICH_API_KEY in C:\ServerData\Stacks\secrets.env (never printed).
import json, os, re, shutil, sys, urllib.request
from pathlib import Path

PHOTOS = Path(r"C:\ServerData\Sync\Photos")
INBOX = [PHOTOS, PHOTOS / "Screenshots & pictures"]
IMG = {".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif", ".mp4", ".mov"}
RULES = [  # (filename regex, folder under Photos)
    (r"FiveM|NVIDIA|Hogwarts|Steam|Minecraft|Valorant|GTA|Cyberpunk", "Screenshots & pictures/Gaming"),
    (r"(?i)meme|imgflip", "Memes 2021-2026"),
    (r"Discord", "Screenshots & pictures/Discord"),
    (r"YouTube", "Screenshots & pictures/YouTube"),
    (r"Opera|Chrome|Google|Brave|Edge|Firefox", "Screenshots & pictures/Web"),
    (r"(?i)screenshot", "Screenshots & pictures/Other"),
    (r"-WA\d|WhatsApp", "WhatsApp"),
    (r".", "Screenshots & pictures/Camera & phone"),
]

def sort_files():
    moved = 0
    for d in INBOX:
        for f in d.iterdir():
            if not f.is_file() or f.suffix.lower() not in IMG:
                continue
            sub = next(dst for rx, dst in RULES if re.search(rx, f.name))
            dest = PHOTOS / sub
            dest.mkdir(parents=True, exist_ok=True)
            if not (dest / f.name).exists():
                shutil.move(str(f), str(dest / f.name)); moved += 1
    return moved

def key():
    for line in open(r"C:\ServerData\Stacks\secrets.env", encoding="utf-8"):
        if line.startswith("IMMICH_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    sys.exit("IMMICH_API_KEY missing in secrets.env")

A = "http://127.0.0.1:2283/api"
K = None
def call(m, p, b=None):
    r = urllib.request.Request(A + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                               headers={"x-api-key": K, "Content-Type": "application/json"})
    t = urllib.request.urlopen(r, timeout=120).read()
    return json.loads(t) if t else None

def search(path, q, limit=None):
    out, page = [], 1
    while page and (limit is None or len(out) < limit):
        r = call("POST", path, dict(q, page=int(page), size=500 if limit else 1000))
        out += r["assets"]["items"]; page = r["assets"]["nextPage"]
    return out

CATS = {"Selfies": "a selfie photo of a person's face", "Food & Cafes": "food, a meal, drinks or a cafe",
        "Nature & Sky": "nature landscape, trees, mountains, sky or sea", "Animals & Zoo": "an animal, pet or zoo",
        "Friends & Groups": "a group of friends posing together",
        "Festivals": "festival celebration, lights, decorations, diwali or holi",
        "Notes & Documents": "a document, paper, notes, certificate or text page",
        "Chats & Memes": "a meme or chat screenshot with text"}

def sort_immich():
    for lib in call("GET", "/libraries"):
        call("POST", f"/libraries/{lib['id']}/scan")
    albums = {a["albumName"]: a["id"] for a in call("GET", "/albums")}
    for name in list(CATS) + ["Screenshots", "WhatsApp Images", "Camera"]:
        if name not in albums:
            albums[name] = call("POST", "/albums", {"albumName": name})["id"]
    member = {}
    for name, aid in albums.items():
        for a in search("/search/metadata", {"albumIds": [aid]}):
            member.setdefault(a["id"], set()).add(name)
    # Photos parked in "Camera" only (smart search wasn't ready when they arrived) get another try.
    retry = {k for k, v in member.items() if v == {"Camera"}}
    todo = [a for a in search("/search/metadata", {}) if a["id"] not in member]
    plan = {}
    cam = set(retry)
    for a in todo:
        n = a["originalFileName"]; p = a.get("originalPath", "")
        if re.search(r"(?i)screenshot", n) or "/Screenshots & pictures/" in p and "Camera" not in p:
            plan.setdefault("Screenshots", []).append(a["id"])
        elif re.search(r"-WA\d|WhatsApp", n) or "/WhatsApp" in p:
            plan.setdefault("WhatsApp Images", []).append(a["id"])
        elif "/Memes" in p:
            plan.setdefault("Chats & Memes", []).append(a["id"])
        else:
            cam.add(a["id"])
    if cam:
        rank = {}
        try:
            for name, q in CATS.items():
                for pos, a in enumerate(search("/search/smart", {"query": q}, limit=1500)):
                    if a["id"] in cam:
                        rank.setdefault(a["id"], {})[name] = pos
        except OSError as e:  # Immich busy (e.g. indexing a big import): retry these next hour
            print(f"smart search unavailable ({e}); {len(cam)} photos left for next run")
            cam = set()
        moved_out = []
        for aid in cam:
            r = rank.get(aid)
            best = min(r.items(), key=lambda x: x[1]) if r else None
            dest = best[0] if best and best[1] < 120 else "Camera"
            if aid in retry:
                if dest == "Camera":
                    continue  # still no better home; stays in Camera
                moved_out.append(aid)
            plan.setdefault(dest, []).append(aid)
        if moved_out:
            call("DELETE", f"/albums/{albums['Camera']}/assets", {"ids": moved_out})
    for name, ids in plan.items():
        call("PUT", f"/albums/{albums[name]}/assets", {"ids": ids})
    return {k: len(v) for k, v in plan.items()}

if __name__ == "__main__":
    moved = sort_files()
    K = key()
    print(f"files moved: {moved}; immich albums: {sort_immich()}")
