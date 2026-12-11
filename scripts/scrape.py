"""Scrape NCAA D1 women's volleyball contests, box scores and play-by-play from ncaa.com's data API.

Usage: python3 scrape.py <outdir> <season> [<season> ...] [--recent N]
  --recent N  only re-check the last N days of the schedule (keeps earlier days from contests.json)
Writes <outdir>/<season>/contests.json and <outdir>/<season>/games/<id>.json.gz (box + pbp).
Resumable: skips games already fetched.
"""
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.parse
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HOST = "https://sdataprod.ncaa.com/"
H = {
    "GetContests_web": "4bcb5e6432fa9da365c0c19af01b1f9015cc7eb5c21e7af2dba308784a166df7",
    "NCAA_GetGamecenterPbpGenericById_web": "57f922d56d60d88326b62202b3d88e8cd3cfb6687931bc0b5b3dfab089b84faa",
    "NCAA_GetGamecenterBoxscoreVolleyballById_web": "4320484382257c2a7ac3be318db2dee09a7fb74029448825c285d5dbdda365ae",
    "GetGamecenterGameById_web": "2c2e7edcfaa2d5b13f0f52b5bb0cd33e4d5c851f43f16042a521c09ce49f04b6",
}
UA = {"User-Agent": "Mozilla/5.0 (volleyball-analysis research script)"}


def refresh_hashes():
    """NCAA rotates persisted-query hashes now and then; re-read them from a game page."""
    try:
        req = urllib.request.Request("https://www.ncaa.com/scoreboard/volleyball-women/d1", headers=UA)
        html = urllib.request.urlopen(req, timeout=40).read().decode("utf8", "replace").replace("\\/", "/")
        m = re.search(r'/game/(\d+)', html)
        gid = m.group(1) if m else "6480739"
        req = urllib.request.Request(f"https://www.ncaa.com/game/{gid}/play-by-play", headers=UA)
        page = urllib.request.urlopen(req, timeout=40).read().decode("utf8", "replace")
        for name in list(H):
            mm = re.search(r'"(?:NCAA_)?' + re.escape(name.replace("NCAA_", "")) + r'"\s*:\s*"([0-9a-f]{64})"', page + html)
            if not mm:
                mm = re.search(r'meta=' + re.escape(name) + r'[^"]*?sha256Hash%22%3A%22([0-9a-f]{64})', page + html)
            if mm:
                H[name] = mm.group(1)
        print("hashes refreshed", flush=True)
    except Exception as e:  # noqa
        print("hash refresh failed", e, file=sys.stderr)


_refreshed = [False]


def q(meta, variables, tries=5):
    url = HOST + "?" + urllib.parse.urlencode({
        "meta": meta,
        "extensions": json.dumps({"persistedQuery": {"version": 1, "sha256Hash": H[meta]}}, separators=(",", ":")),
        "variables": json.dumps(variables, separators=(",", ":")),
    })
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                d = json.load(r)
            if d.get("errors") and not d.get("data"):
                if "PersistedQueryNotFound" in str(d["errors"]) and not _refreshed[0]:
                    _refreshed[0] = True
                    refresh_hashes()
                    return q(meta, variables, tries)
                raise RuntimeError(str(d["errors"])[:200])
            return d.get("data")
        except Exception as e:  # noqa
            if i == tries - 1:
                print("FAIL", meta, variables, e, file=sys.stderr, flush=True)
                return None
            time.sleep(2 * (i + 1))


def season_dates(season):
    start = dt.date(season, 8, 10)
    # the 2020 season was mostly played in spring 2021 (COVID), title match in April
    last = dt.date(2021, 4, 30) if season == 2020 else dt.date(season, 12, 24)
    end = min(last, dt.date.today())
    d = start
    while d <= end:
        yield d
        d += dt.timedelta(days=1)


def contests_for(season, day):
    data = q("GetContests_web", {"sportCode": "WVB", "division": 1, "seasonYear": season,
                                 "contestDate": day.strftime("%m/%d/%Y")})
    return (data or {}).get("contests") or []


def fetch_game(path, cid):
    if os.path.exists(path):
        return "skip"
    box = q("NCAA_GetGamecenterBoxscoreVolleyballById_web", {"contestId": str(cid)})
    pbp = q("NCAA_GetGamecenterPbpGenericById_web", {"contestId": str(cid)})
    if box is None and pbp is None:
        return "fail"
    gc = None
    gd = q("GetGamecenterGameById_web", {"id": str(cid)})
    c = ((gd or {}).get("contests") or [None])[0]
    if c:
        gc = {"id": str(cid), "ls": [[x["home"], x["visit"]] for x in c.get("linescores") or []],
              "teams": [{"seo": t["seoname"], "home": t["isHome"], "score": t.get("score")} for t in c.get("teams") or []]}
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt") as f:
        json.dump({"box": (box or {}).get("boxscore"), "pbp": (pbp or {}).get("playbyplay"), "gc": gc}, f)
    os.replace(tmp, path)
    return "ok"


def main():
    args = sys.argv[1:]
    recent = None
    if "--recent" in args:
        i = args.index("--recent")
        recent = int(args[i + 1])
        del args[i:i + 2]
    out = args[0]
    total_new = 0
    for season in map(int, args[1:]):
        sdir = os.path.join(out, str(season))
        os.makedirs(os.path.join(sdir, "games"), exist_ok=True)
        cpath = os.path.join(sdir, "contests.json")
        days = list(season_dates(season))
        contests = {}
        if recent and os.path.exists(cpath):
            for c in json.load(open(cpath)):
                contests[c["contestId"]] = c
            days = days[-recent:]
        # also look ahead for scheduled games (NCAA tournament bracket)
        today = dt.date.today()
        ahead = [today + dt.timedelta(days=k) for k in range(1, 11)
                 if today + dt.timedelta(days=k) <= dt.date(season, 12, 24)]
        days = days + ahead
        with ThreadPoolExecutor(6) as ex:
            res = list(ex.map(lambda d: contests_for(season, d), days))
        for lst in res:
            for c in lst:
                contests[c["contestId"]] = c
        with open(cpath, "w") as f:
            json.dump(list(contests.values()), f)
        final = [c for c in contests.values() if c.get("gameState") == "F"]
        print(season, "contests", len(contests), "final", len(final), flush=True)
        n = {"ok": 0, "skip": 0, "fail": 0}
        with ThreadPoolExecutor(8) as ex:
            futs = [ex.submit(fetch_game, os.path.join(sdir, "games", f"{c['contestId']}.json.gz"), c["contestId"])
                    for c in final]
            for i, fu in enumerate(futs):
                n[fu.result()] += 1
                if i % 500 == 0:
                    print(season, i, len(futs), n, flush=True)
        print(season, "done", n, flush=True)
        total_new += n["ok"]
    print("NEW_GAMES", total_new)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"new_games={total_new}\n")


if __name__ == "__main__":
    main()
