# Deletes movies that have been watched to the end (2026-12-25). Movies' half of "delete when watched";
# rolling-window.sh does the same for episodes and calls this at the end of every run.
#   RW_DRY_RUN=true python movie-cleanup.py   -> report only
#   python movie-cleanup.py test              -> self-check
# Watched = Jellyfin's Played flag for any user, same rule as episodes. A movie is left alone while it is
# playing, while someone is part-way through a rewatch, and for GRACE minutes after it was last played.
# Radarr removes the film and moves the file to its recycle bin; with no recycle bin set, nothing is deleted.
import datetime as dt, json, os, re, subprocess, sys, time, urllib.request

GRACE = int(os.environ.get("MC_GRACE_MIN", "60"))
DRY = os.environ.get("RW_DRY_RUN", "true") != "false"

def why_keep(states, playing, now):
    """states: UserData dicts, one per Jellyfin user. Returns a reason to keep the movie, or None to delete it."""
    if not any(s.get("Played") for s in states): return "not watched"
    if playing: return "playing now"
    if any(s.get("PlaybackPositionTicks") for s in states): return "part-way through"
    last = [dt.datetime.fromisoformat(s["LastPlayedDate"][:19] + "+00:00") for s in states if s.get("LastPlayedDate")]
    if last and now - max(last) < dt.timedelta(minutes=GRACE): return "just finished, waiting"
    return None

def test():
    now = dt.datetime(2026, 1, 1, 12, tzinfo=dt.timezone.utc)
    old, new = "2026-01-01T09:00:00.0000000Z", "2026-01-01T11:59:00.0000000Z"
    k = lambda s, p=False: why_keep(s, p, now)
    assert k([]) and k([{"Played": False}])
    assert k([{"Played": True, "LastPlayedDate": old}]) is None
    assert k([{"Played": False}, {"Played": True}]) is None
    assert k([{"Played": True, "LastPlayedDate": old}], True) == "playing now"
    assert k([{"Played": True, "LastPlayedDate": new}])
    assert k([{"Played": True, "LastPlayedDate": old}, {"Played": False, "PlaybackPositionTicks": 9}]) == "part-way through"
    print("ok")

def api(base, path, headers, method="GET"):
    body = urllib.request.urlopen(urllib.request.Request(base + path, headers=headers, method=method), timeout=60).read()
    return json.loads(body) if body else None

def main():
    xml = subprocess.run(["docker", "exec", "radarr", "cat", "/config/config.xml"], capture_output=True, text=True, check=True).stdout
    R = lambda p, m="GET": api("http://127.0.0.1:7878/api/v3/", p, {"X-Api-Key": re.search(r"<ApiKey>(.*?)<", xml)[1]}, m)
    J = lambda p, m="GET": api("http://127.0.0.1:8096/", p, {"Authorization": "MediaBrowser Token=" + os.environ["JELLYFIN_KEY"]}, m)
    if not R("config/mediamanagement")["recycleBin"]: sys.exit("FATAL  Radarr has no recycle bin set - nothing deleted")
    states, ids = {}, {}              # tmdb id -> one UserData per user; tmdb id -> Jellyfin item ids
    for user in J("Users"):
        for i in J(f"Items?userId={user['Id']}&Recursive=true&IncludeItemTypes=Movie&Fields=ProviderIds")["Items"]:
            states.setdefault(i.get("ProviderIds", {}).get("Tmdb"), []).append(i["UserData"])
            ids.setdefault(i.get("ProviderIds", {}).get("Tmdb"), set()).add(i["Id"])
    playing = {s["NowPlayingItem"].get("ProviderIds", {}).get("Tmdb") for s in J("Sessions") if s.get("NowPlayingItem")}
    gone = 0
    for m in R("movie"):
        if not m["hasFile"]: continue
        t = str(m["tmdbId"])
        keep = why_keep(states.get(t, []), t in playing, dt.datetime.now(dt.timezone.utc))
        if keep: print(f"  MOVIE KEEP      {m['title']} ({keep})"); continue
        if not DRY:
            R(f"movie/{m['id']}?deleteFiles=true&addImportExclusion=false", "DELETE")
            # Radarr answers before it has moved the file. Deleting the Jellyfin item erases whatever is still
            # on disk, so wait until the file has left the library, or the recycle bin gets nothing (2026-12-25).
            film = m["movieFile"]["path"].replace("/data/", "E:/Media/", 1)
            for _ in range(120):
                if not os.path.exists(film): break
                time.sleep(1)
            # A library scan skips an empty movies folder, so the last film would stay listed as a ghost.
            if os.path.exists("E:/Media/library/movies") and not os.path.exists(film):
                for i in ids[t]: J(f"Items/{i}", "DELETE")
            else: print(f"  MOVIE NOTE      {m['title']}: file still on disk, left in Jellyfin")
        gone += 1
        print(f"  MOVIE {'WOULD DELETE' if DRY else 'DELETED'}  {m['title']} (watched, {m['sizeOnDisk'] / 1e9:.1f} GB, 14 days in recycle bin)")
    print(f"MOVIES  deleted={gone}{' (dry run)' if DRY else ''}")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    test() if sys.argv[1:] == ["test"] else main()
