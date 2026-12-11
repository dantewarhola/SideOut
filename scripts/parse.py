"""Parse scraped NCAA WVB games into compact dashboard data.

Usage: python3 parse.py <datadir> <outdir> <season> [...]
"""
import collections
import gzip
import json
import os
import re
import sys
import unicodedata

NSHARD = 60


def fix(s):
    if not s:
        return s or ""
    if "Ã" in s or "Â" in s or "Å" in s or "Ä" in s:
        try:
            return s.encode("latin1").decode("utf8")
        except Exception:
            pass
    return s


def norm(s):
    s = unicodedata.normalize("NFKD", fix(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def num(x, f=int):
    try:
        return f(x)
    except Exception:
        return 0


RX = [
    ("K", re.compile(r"^Kill by (.+?)\s*(?:\(from (.+?)\))?\.?\s*$")),
    ("AE", re.compile(r"^Attack error by (.+?)\s*(?:\(block by (.+?)\))?\.?\s*$")),
    ("SA", re.compile(r"^Service ace\s*(?:\((.*?)\))?\.?\s*$")),
    ("SE", re.compile(r"^Service error\.?\s*(?:\((.*?)\))?\.?\s*$")),
    ("BS", re.compile(r"^Bad set by (.+?)\.?\s*$")),
    ("BHE", re.compile(r"^Ball handling error by (.+?)\.?\s*$")),
    ("BE", re.compile(r"^Blocking error by (.+?)\.?\s*$")),
    ("RE", re.compile(r"^Reception error by (.+?)\.?\s*$")),
]
RX_START = re.compile(r"^(.*?) starters:\s*(.+?)\.?\s*$")
RX_SUB = re.compile(r"^(.*?) subs:\s*(.+?)\.?\s*$")
RX_POINT = re.compile(r"point|penalty|violation|error", re.I)


def split_names(s):
    s = s or ""
    if ";" in s:  # older feeds: "Last, First; Last, First" (or "First, Last; ...")
        return [x.strip(" ,") for x in re.split(r";| and ", s) if x.strip(" ,")]
    parts = [x.strip() for x in re.split(r",| and ", s) if x.strip()]
    if len(parts) == 2 and all(" " not in x for x in parts):
        return [s.strip()]  # a single "Last, First" name
    return parts


def wkey(name):
    """order-free key: 'Gray, Serena' == 'Serena Gray'."""
    ws = [norm(w) for w in re.split(r"[\s,]+", fix(name or "")) if norm(w)]
    return "W:" + "".join(sorted(ws))


def tidy(name):
    return " ".join(w[:1].upper() + w[1:] for w in (name or "").split())


def classify(text):
    t = fix(text or "").strip()
    # older feeds: "Kill by A (from B), block error by C." and "Attack error by A (from B)."
    t = re.sub(r"\)\s*,.*$", ").", t)
    t = re.sub(r",\s*(?:block(?:ing)? error|bad set|ball handling error|reception error)\b.*$", ".", t, flags=re.I)
    if t.startswith("Attack error"):
        t = re.sub(r"\s*\(from [^)]*\)", "", t)
    for code, rx in RX:
        m = rx.match(t)
        if m:
            g = m.groups()
            return code, g
    return None, None


class Roster:
    """Players of both teams in a match. idx -> dict; lookup by name."""

    def __init__(self, box, home_id):
        self.players = []
        self.by = {}
        for tb in (box or {}).get("teamBoxscore") or []:
            side = 0 if str(tb["teamId"]) == str(home_id) else 1
            for p in tb.get("playerStats") or []:
                name = tidy(fix(f"{p.get('firstName','')} {p.get('lastName','')}".strip()))
                if not name or name.lower() in ("team", "totals"):
                    continue
                self.add(side, name, p)

    def add(self, side, name, p=None):
        p = p or {}
        pos = (p.get("position") or "").upper().strip()
        pos = {"O": "OPP", "RS": "OPP", "N": "", "DS/L": "L/DS", "LIB": "L"}.get(pos, pos)
        rec = {
            "n": name, "s": side, "no": p.get("number"), "pos": pos,
            "st": bool(p.get("starter")),
            "sp": num(p.get("gamesPlayed")), "k": num(p.get("kills")), "e": num(p.get("attackErrors")),
            "ta": num(p.get("attackAttempts")), "a": num(p.get("assists")), "sa": num(p.get("serviceAces")),
            "se": num(p.get("serviceErrors")), "sv": num(p.get("serveAttempts")), "d": num(p.get("digs")),
            "re": num(p.get("receptionErrors")), "ra": num(p.get("receptionAttempts")),
            "bs": num(p.get("blockSolos")), "ba": num(p.get("blockAssists")), "be": num(p.get("blockingErrors")),
            "bhe": num(p.get("ballHandlingErrors")), "pts": num(p.get("points"), float),
        }
        self.players.append(rec)
        i = len(self.players) - 1
        self.by.setdefault((side, norm(name)), i)
        self.by.setdefault((None, norm(name)), i)
        last = norm(name.split()[-1]) if name.split() else ""
        self.by.setdefault((side, "L:" + last), i)
        self.by.setdefault((side, wkey(name)), i)
        self.by.setdefault((None, wkey(name)), i)
        return i

    def find(self, name, side=None, create=True):
        if not name:
            return None
        n = norm(name)
        if not n or n == "team":
            return None
        for key in ((side, n), (None, n), (side, wkey(name)), (None, wkey(name))):
            if key in self.by:
                return self.by[key]
        parts = fix(name).split()
        if side is not None and parts:
            k = (side, "L:" + norm(parts[-1]))
            if k in self.by:
                return self.by[k]
        if not create or side is None:
            return None
        return self.add(side, fix(name))

    def side_of_names(self, names):
        c = collections.Counter()
        for nm in names:
            i = self.find(nm, create=False)
            if i is not None:
                c[self.players[i]["s"]] += 1
        return c.most_common(1)[0][0] if c else None


POSGRP = {"OH": "F", "OPP": "F", "RS": "F", "MB": "M", "S": "S", "L/DS": "B", "L": "B", "DS": "B"}


def court_pos(slot, rot):
    # slot j, team rotation rot (server slot) -> court position 1..6
    return (slot - rot) % 6 + 1


def parse_set(periods_plays, roster, home_id, ls):
    """periods_plays: list of (teamId, play). Returns set dict."""
    events = []  # (kind, data)
    starters = {}
    for tid, pl in periods_plays:
        text = fix(pl.get("playText") or "").strip()
        side_t = 0 if str(tid) == str(home_id) else 1
        m = RX_START.match(text)
        if m:
            names = split_names(m.group(2))
            s = roster.side_of_names(names)
            if s is None:
                s = side_t
            if s not in starters and len(names) >= 6:
                starters[s] = names[:6]
            continue
        m = RX_SUB.match(text)
        if m and pl.get("homeScore") is None:
            names = split_names(m.group(2))
            s = roster.side_of_names(names)
            if s is None:
                s = side_t
            names = list(dict.fromkeys(names))
            if len(names) > 3:
                continue
            events.append(("sub", s, names, text))
            continue
        code, g = classify(text)
        scored = pl.get("homeScore") is not None
        if code or scored:
            events.append(("pt", side_t, code or "O", g, text, (pl.get("homeScore"), pl.get("visitorScore")) if scored else None))
    # choose rally list
    pts = [e for e in events if e[0] == "pt"]
    scored = [e for e in pts if e[5] is not None]

    def clean(seq):
        prev = (0, 0)
        out = []
        for e in seq:
            if e[5] == prev:
                continue
            out.append(e)
            prev = e[5]
        return out

    target = (num(ls[0]), num(ls[1])) if ls else None
    A = clean(scored)
    okA = bool(A) and A[-1][5] == target and all(
        (b[5][0] - a[5][0]) + (b[5][1] - a[5][1]) == 1 for a, b in zip([(None, None, None, None, None, (0, 0))] + A, A))
    if okA:
        rally_events = A
        quality = "ok"
        # keep subs in order: rebuild from events, dropping scoreless / duplicate points
        keep = set(id(e) for e in A)
        seq = [e for e in events if e[0] == "sub" or id(e) in keep]
    else:
        # B: all scoring plays, dropping scoreless duplicates of nearby scored plays
        seq = []
        for i, e in enumerate(events):
            if e[0] == "pt" and e[5] is None:
                near = events[max(0, i - 8): i + 8]
                if any(x[0] == "pt" and x[5] is not None and x[4] == e[4] for x in near):
                    continue
            if e[0] == "pt" and e[5] is not None:
                # duplicate scored with same score as previous kept point
                prevs = [x for x in seq if x[0] == "pt"]
                if prevs and prevs[-1][5] == e[5]:
                    continue
            seq.append(e)
        h = v = 0
        for e in seq:
            if e[0] == "pt":
                if e[1] == 0:
                    h += 1
                else:
                    v += 1
        if target and (h, v) != target and h >= target[0] and v >= target[1]:
            # older feeds often repeat a play; drop back-to-back repeats (same side,
            # same play, names in either format) until the set score matches
            def pkey(e):
                g = e[3] or ()
                return (e[1], e[2], tuple(wkey(x) for x in g if x))
            need = {0: h - target[0], 1: v - target[1]}
            pts_i = [i for i, e in enumerate(seq) if e[0] == "pt"]
            dups = [j for a, j in zip(pts_i, pts_i[1:]) if pkey(seq[a]) == pkey(seq[j]) and seq[j][2] != "O"]
            dropi = set()
            for j in dups:
                sd = seq[j][1]
                if need[sd] > 0:
                    need[sd] -= 1
                    dropi.add(j)
            if not need[0] and not need[1]:
                seq = [e for i, e in enumerate(seq) if i not in dropi]
                h, v = target
        quality = "rebuilt" if target and (h, v) == target else "partial"
    # build rallies
    rallies = []
    subs = []
    h = v = 0
    for e in seq:
        if e[0] == "sub":
            subs.append((len(rallies), e[1], e[2]))
            continue
        _, w, code, g, text, sc = e
        if quality == "ok":
            nh, nv = sc
            w = 0 if nh > h else 1
            h, v = nh, nv
        else:
            if w == 0:
                h += 1
            else:
                v += 1
        lose = 1 - w
        actor = assist = None
        blockers = []
        if code == "K":
            actor = roster.find(g[0], w)
            assist = roster.find(g[1], w) if g[1] else None
        elif code == "AE":
            actor = roster.find(g[0], lose)
            blockers = [roster.find(b, w) for b in split_names(g[1])] if g[1] else []
            blockers = [b for b in blockers if b is not None]
            if blockers:
                code = "B"
        elif code == "SA":
            actor = roster.find(g[0], lose) if g and g[0] else None  # receiver aced
        elif code in ("BS", "BHE", "BE", "RE"):
            actor = roster.find(g[0], lose)
        rallies.append({"w": w, "c": code, "a": actor, "as": assist, "b": blockers, "h": h, "v": v})
    return {"rallies": rallies, "subs": subs, "starters": starters, "quality": quality, "target": target}


def is_sorted_names(names):
    f = [norm(n) for n in names]
    l_ = [norm(n.split()[-1]) for n in names]
    return f == sorted(f) or l_ == sorted(l_)


def assign_serve(sets, first_serves):
    for st, fs in zip(sets, first_serves):
        srv = fs
        for r in st["rallies"]:
            r["sv"] = srv
            srv = r["w"]


def resolve_first_serves(sets, box_sv):
    """Pick first server per set consistent with rally evidence and box serve totals."""
    n = len(sets)
    # evidence from first rally
    ev = []
    for st in sets:
        e = None
        if st["rallies"]:
            r = st["rallies"][0]
            if r["c"] == "SA":
                e = r["w"]
            elif r["c"] == "SE":
                e = 1 - r["w"]
        ev.append(e)
    best = None
    for f0 in (0, 1):
        for f5 in (0, 1):
            fs = []
            for i in range(n):
                fs.append(f5 if i == 4 else (f0 if i % 2 == 0 else 1 - f0))
            score = sum(1 for a, b in zip(fs, ev) if b is not None and a != b) * 3
            if box_sv:
                tot = [0, 0]
                for st, f in zip(sets, fs):
                    srv = f
                    for r in st["rallies"]:
                        tot[srv] += 1
                        srv = r["w"]
                score += abs(tot[0] - box_sv[0]) + abs(tot[1] - box_sv[1])
            if best is None or score < best[0]:
                best = (score, fs)
    return best[1]


def build_lineups(st, roster, prev_starters):
    """Track six on-court slots per side through the set. Adds r['lu'] snapshots lazily (sub events list)."""
    out = {"st": {}, "ord": {}, "subs": []}
    lu = {}
    for side in (0, 1):
        names = st["starters"].get(side) or prev_starters.get(side)
        if not names:
            # fallback to box starters
            idxs = [i for i, p in enumerate(roster.players) if p["s"] == side and p["st"]][:6]
        else:
            idxs = [roster.find(nm, side) for nm in names]
            idxs = [i for i in idxs if i is not None]
        idxs = list(dict.fromkeys(idxs))[:6]
        if len(idxs) < 6:
            # pad with that team's most-used players so the court always shows six
            pool = sorted([i for i, p in enumerate(roster.players) if p["s"] == side and i not in idxs
                           and p["pos"] not in ("L", "L/DS", "DS")],
                          key=lambda i: (-roster.players[i]["sp"], -roster.players[i]["k"]))
            idxs += pool[:6 - len(idxs)]
        if len(idxs) != 6:
            lu[side] = None
            continue
        lu[side] = list(idxs)
        out["st"][side] = list(idxs)
        out["ord"][side] = 0 if names and is_sorted_names(names) else 1  # 1 = order looks like rotation order
    history = {0: {}, 1: {}}  # player idx -> slot they left
    libfor = {0: set(), 1: set()}
    lastact = {}
    rot = {0: 0, 1: 0}
    sub_iter = iter(st["subs"])
    nxt = next(sub_iter, None)
    rallies = st["rallies"]
    for ri in range(len(rallies) + 1):
        while nxt is not None and nxt[0] == ri:
            _, side, names = nxt
            if lu.get(side):
                serving_next = (rallies[ri - 1]["w"] == side) if ri > 0 else (rallies[0].get("sv") == side if rallies else False)
                for nm in names:
                    pin = roster.find(nm, side)
                    if pin is None or pin in lu[side]:
                        continue
                    slots = list(range(6))
                    choice = None
                    LIB = ("L", "L/DS", "DS")
                    if roster.players[pin]["pos"] == "MB":
                        libs = [s for s in slots if roster.players[lu[side][s]]["pos"] in LIB]
                        if libs:
                            choice = libs[0]
                    if choice is None and pin in history[side]:
                        s0 = history[side][pin]
                        choice = s0
                    if choice is None:
                        g = POSGRP.get(roster.players[pin]["pos"])
                        same = [s for s in slots if POSGRP.get(roster.players[lu[side][s]]["pos"]) == g and g]
                        if g == "B" and roster.players[pin]["pos"] in ("L", "L/DS"):
                            mbs = [s for s in slots if POSGRP.get(roster.players[lu[side][s]]["pos"]) == "M"]
                            prevlib = [s for s in mbs if lu[side][s] in libfor[side]]
                            cand = prevlib or mbs or same
                            if not cand:
                                cand = [s for s in slots if POSGRP.get(roster.players[lu[side][s]]["pos"]) != "S"]
                            cand.sort(key=lambda s: lastact.get(lu[side][s], -1))
                            choice = cand[0] if cand else None
                            if choice is not None:
                                libfor[side].add(lu[side][choice])
                        if choice is None and g == "B":
                            pref = [s for s in slots if court_pos(s, rot[side]) in (1, 6, 5)]
                            nonmid = [s for s in pref if POSGRP.get(roster.players[lu[side][s]]["pos"]) in ("F", "B")]
                            cand = same or nonmid or pref
                            order = [1, 6, 5, 2, 3, 4]
                            cand.sort(key=lambda s: order.index(court_pos(s, rot[side])))
                            choice = cand[0] if cand else None
                        elif choice is None and same:
                            same.sort(key=lambda s: 0 if (court_pos(s, rot[side]) == 1 and serving_next) else 1)
                            choice = same[0]
                        elif choice is None:
                            if serving_next:
                                choice = rot[side] % 6
                            else:
                                choice = [s for s in slots if court_pos(s, rot[side]) == 4][0]
                    pout = lu[side][choice]
                    history[side][pout] = choice
                    lu[side][choice] = pin
                    out["subs"].append([ri, side, pin, pout, choice])
            nxt = next(sub_iter, None)
        if ri < len(rallies):
            r = rallies[ri]
            w = r["w"]
            inv = []
            if r["c"] == "K":
                inv = [(w, r["a"])]
            elif r["c"] == "B":
                inv = [(1 - w, r["a"])] + [(w, b) for b in r["b"]]
            elif r["c"] in ("AE", "BS", "BHE", "BE", "RE", "SA"):
                inv = [(1 - w, r["a"])]
            for side, pin in inv:
                if pin is None or not lu.get(side) or pin in lu[side]:
                    continue
                if roster.players[pin]["s"] != side:
                    continue
                g = POSGRP.get(roster.players[pin]["pos"])
                me = set(x for _, x in inv)
                cand = [s for s in range(6) if lu[side][s] not in me]
                same = [s for s in cand if POSGRP.get(roster.players[lu[side][s]]["pos"]) == g and g]
                if g in ("F", "M", "S") or not g:
                    same = same or [s for s in cand if POSGRP.get(roster.players[lu[side][s]]["pos"]) == "B"]
                pool = same or cand
                if not pool:
                    continue
                pool.sort(key=lambda s: lastact.get(lu[side][s], -1))
                choice = pool[0]
                pout = lu[side][choice]
                history[side][pout] = choice
                lu[side][choice] = pin
                out["subs"].append([ri, side, pin, pout, choice, 1])
            for _, pin in inv:
                if pin is not None:
                    lastact[pin] = ri
            r["rot"] = [rot[0], rot[1]]
            sv = r.get("sv")
            if sv is not None and r["w"] != sv:
                rot[r["w"]] = (rot[r["w"]] + 1) % 6
    return out


def ace_check(sets_out, roster):
    """Compare inferred servers' aces/serves with box. Returns fraction match per side."""
    cnt = {0: collections.Counter(), 1: collections.Counter()}
    for st, lus in sets_out:
        if not all(lus["st"].get(s) for s in (0, 1)):
            continue
        cur = {s: list(lus["st"][s]) for s in (0, 1)}
        subs = list(lus["subs"])
        for ri, r in enumerate(st["rallies"]):
            while subs and subs[0][0] == ri:
                _, side, pin, pout, slot = subs.pop(0)[:5]
                cur[side][slot] = pin
            sv = r.get("sv")
            if sv is None:
                continue
            server = cur[sv][r["rot"][sv] % 6]
            cnt[sv][server] += 1
    res = {}
    for s in (0, 1):
        tot = sum(cnt[s].values())
        if not tot:
            res[s] = 0
            continue
        agree = 0
        for i, p in enumerate(roster.players):
            if p["s"] != s:
                continue
            agree += min(cnt[s][i], p["sv"])
        res[s] = round(agree / tot, 2)
    return res


def parse_game(g, contest):
    box, pbp = g.get("box"), g.get("pbp")
    if not box and not pbp:
        return None
    teams = (pbp or box)["teams"]
    home = [t for t in teams if t["isHome"]]
    home = home[0] if home else teams[0]
    away = [t for t in teams if t is not home][0]
    roster = Roster(box, home["teamId"])
    ls = []
    for t in contest.get("linescores") or []:
        pass
    sets_raw = []
    if pbp and pbp.get("periods"):
        for per in pbp["periods"]:
            plays = [(s.get("teamId"), pl) for s in per["playbyplayStats"] for pl in s["plays"]]
            sets_raw.append(plays)
    # official set scores (gamecenter), oriented to the pbp's home team
    gc = g.get("gc")
    truth = None
    if gc and gc.get("ls"):
        gh = [t for t in gc["teams"] if t["home"]]
        same = not gh or gh[0]["seo"] == home["seoname"]
        truth = [(num(a), num(b)) if same else (num(b), num(a)) for a, b in gc["ls"]]
        if not any(a + b for a, b in truth):
            truth = None
    # some feeds put the visitor's score in homeScore: detect and flip
    def finals(sw):
        out = []
        for plays in sets_raw:
            sc = [(pl["homeScore"], pl["visitorScore"]) for _, pl in plays if pl.get("homeScore") is not None]
            f = max(sc, key=lambda x: x[0] + x[1]) if sc else None
            out.append((f[1], f[0]) if (f and sw) else f)
        return out
    swap = False
    if truth:
        f0 = finals(False)
        st_ = sum(1 for a, b in zip(f0, truth) if a and tuple(a) == b)
        rv = sum(1 for a, b in zip(f0, truth) if a and (a[1], a[0]) == b)
        if rv == st_:  # fall back to direction of the winner of each set
            st_ = sum(1 for a, b in zip(f0, truth) if a and (a[0] > a[1]) == (b[0] > b[1]))
            rv = sum(1 for a, b in zip(f0, truth) if a and (a[0] > a[1]) != (b[0] > b[1]))
        swap = rv > st_
    else:
        agree = dis = 0
        for plays in sets_raw:
            prev = (0, 0)
            for tid, pl in plays:
                if pl.get("homeScore") is None:
                    continue
                cur = (pl["homeScore"], pl["visitorScore"])
                if cur[0] == prev[0] + 1 and cur[1] == prev[1]:
                    agree += str(tid) == str(home["teamId"]); dis += str(tid) != str(home["teamId"])
                elif cur[1] == prev[1] + 1 and cur[0] == prev[0]:
                    agree += str(tid) != str(home["teamId"]); dis += str(tid) == str(home["teamId"])
                prev = cur
        swap = dis > 2 * agree and dis > 10
    if swap:
        sets_raw = [[(tid, dict(pl, homeScore=pl.get("visitorScore"), visitorScore=pl.get("homeScore"))) for tid, pl in plays]
                    for plays in sets_raw]
    lines = truth or finals(False)
    sets = []
    prev_st = {}
    for i, plays in enumerate(sets_raw):
        st = parse_set(plays, roster, home["teamId"], lines[i] if i < len(lines) else None)
        sets.append(st)
    box_sv = None
    tbs = {str(t["teamId"]): t for t in (box or {}).get("teamBoxscore") or []}
    if tbs:
        hs, as_ = tbs.get(str(home["teamId"])), tbs.get(str(away["teamId"]))
        if hs and as_:
            box_sv = (num(hs["teamStats"].get("serveAttempts")), num(as_["teamStats"].get("serveAttempts")))
    if sets:
        assign_serve(sets, resolve_first_serves(sets, box_sv))
    sets_out = []
    for st in sets:
        lus = build_lineups(st, roster, prev_st)
        prev_st = {s: [roster.players[i]["n"] for i in lus["st"][s]] for s in lus["st"]}
        sets_out.append((st, lus))
    conf = ace_check(sets_out, roster)

    def team_box(tid):
        t = tbs.get(str(tid))
        if not t:
            return None
        ts = t["teamStats"]
        return {
            "sets": [[num(x["kills"]), num(x["attackErrors"]), num(x["attackAttempts"])] for x in ts.get("sets") or []],
            "k": num(ts.get("kills")), "e": num(ts.get("attackErrors")), "ta": num(ts.get("attackAttempts")),
            "a": num(ts.get("assists")), "sa": num(ts.get("serviceAces")), "se": num(ts.get("serviceErrors")),
            "sv": num(ts.get("serveAttempts")), "d": num(ts.get("digs")), "re": num(ts.get("receptionErrors")),
            "ra": num(ts.get("receptionAttempts")), "bs": num(ts.get("blockSolos")), "ba": num(ts.get("blockAssists")),
            "tb": num(ts.get("totalBlocks"), float), "bhe": num(ts.get("ballHandlingErrors")), "pts": num(ts.get("points"), float),
        }

    detail = {
        "p": [[p["n"], p["s"], p["no"], p["pos"], p["sp"], p["k"], p["e"], p["ta"], p["a"], p["sa"], p["se"], p["d"],
               p["bs"], p["ba"], p["re"], p["pts"], p["sv"], p["ra"], p["be"], p["bhe"]] for p in roster.players],
        "tb": [team_box(home["teamId"]), team_box(away["teamId"])],
        "conf": [conf.get(0, 0), conf.get(1, 0)],
        "sets": [],
        "truth": truth,
        "swap": swap,
    }
    for st, lus in sets_out:
        detail["sets"].append({
            "q": st["quality"],
            "st": [lus["st"].get(0), lus["st"].get(1)],
            "ord": [lus["ord"].get(0, 0), lus["ord"].get(1, 0)],
            "subs": lus["subs"],
            # rally: [winner, code, actor, assist, blockers, h, v, server side, rotH, rotV]
            "r": [[r["w"], r["c"], r["a"], r["as"], r["b"], r["h"], r["v"], r.get("sv"), r["rot"][0], r["rot"][1]]
                  for r in st["rallies"]],
        })
    return home, away, roster, detail


def fmt_hp(x):
    s_ = f"{x:.3f}"
    return s_.replace("0.", ".", 1) if x >= 0 else "-" + f"{-x:.3f}".replace("0.", ".", 1)


def insight(detail, hname, aname, setsc):
    """Plain-language recap with strengths and weaknesses for each team. Index 0 = home, 1 = away."""
    P, tb = detail["p"], detail["tb"]
    names = [hname, aname]
    hw = sum(1 for a, b in setsc if a > b)
    aw = sum(1 for a, b in setsc if b > a)
    if hw == aw:
        return None
    W = 0 if hw > aw else 1
    L = 1 - W
    st = {}
    rallies = [r for s in detail["sets"] for r in s["r"]]
    for side in (0, 1):
        t = tb[side] or {}
        so = [r for r in rallies if r[7] is not None and r[7] != side]
        sv = [r for r in rallies if r[7] == side]
        st[side] = {
            "hit": (t["k"] - t["e"]) / t["ta"] if t.get("ta") else None,
            "k": t.get("k"), "e": t.get("e"), "sa": t.get("sa"), "se": t.get("se"), "tb": t.get("tb"),
            "d": t.get("d"), "re": t.get("re"),
            "so": sum(1 for r in so if r[0] == side) / len(so) if len(so) >= 20 else None,
            "svp": sum(1 for r in sv if r[0] == side) / len(sv) if len(sv) >= 20 else None,
        }
    def top(side, j, n=1):
        ps = [p for p in P if p[1] == side]
        return sorted(ps, key=lambda p: -p[j])[:n]
    # runs and comebacks from rallies
    best_run = (0, None, None)
    comeback = None
    for si, s in enumerate(detail["sets"]):
        cur, ln = None, 0
        for r in s["r"]:
            ln = ln + 1 if r[0] == cur else 1
            cur = r[0]
            if ln > best_run[0]:
                best_run = (ln, cur, si)
        if s["r"] and si < len(setsc):
            a, b = setsc[si]
            sw = 0 if a > b else 1
            deficit = 0
            for r in s["r"]:
                my, op = (r[5], r[6]) if sw == 0 else (r[6], r[5])
                deficit = max(deficit, op - my)
            if deficit >= 4 and (comeback is None or deficit > comeback[0]):
                comeback = (deficit, sw, si)
    # summary
    sc = ", ".join(f"{b}-{a}" if W == 1 else f"{a}-{b}" for a, b in setsc)
    out = [f"{names[W]} beat {names[L]} {max(hw, aw)}-{min(hw, aw)} ({sc})."]
    sw_, sl_ = st[W], st[L]
    bits = []
    if sw_["hit"] is not None and sl_["hit"] is not None:
        bits.append(f"hit {fmt_hp(sw_['hit'])} to {fmt_hp(sl_['hit'])}")
    if sw_["tb"] is not None and sl_["tb"] is not None and sw_["tb"] != sl_["tb"]:
        bits.append(f"out-blocked them {sw_['tb']:g}-{sl_['tb']:g}" if sw_['tb'] > sl_['tb'] else f"was out-blocked {sl_['tb']:g}-{sw_['tb']:g}")
    if sw_["sa"] is not None and sl_["sa"] is not None and sw_["sa"] != sl_["sa"]:
        bits.append(f"{'won' if sw_['sa'] > sl_['sa'] else 'lost'} the ace battle {sw_['sa']}-{sl_['sa']}")
    if bits:
        out.append(f"{names[W]} " + (", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else bits[0]) + ".")
    allp = sorted(P, key=lambda p: -p[5])
    if allp and allp[0][5] >= 8:
        p = allp[0]
        hp_ = f" on {fmt_hp((p[5]-p[6])/p[7])} hitting" if p[7] >= 10 else ""
        out.append(f"{p[0]} ({names[p[1]]}) led all players with {p[5]} kills{hp_}.")
    if comeback:
        d_, s_, si = comeback
        out.append(f"{names[s_]} came back from {d_} points down to win set {si + 1}.")
    elif best_run[0] >= 5:
        out.append(f"The biggest swing was a {best_run[0]}-0 {names[best_run[1]]} run in set {best_run[2] + 1}.")
    # strengths / weaknesses
    metrics = [
        ("hit", 0.05, 1, lambda m, o: f"Efficient attack: hit {fmt_hp(m)} vs {fmt_hp(o)}",
         lambda m, o: f"Inefficient attack: hit {fmt_hp(m)} vs {fmt_hp(o)}"),
        ("k", 5, 1, lambda m, o: f"Out-killed the opponent {m}-{o}", lambda m, o: f"Fewer kills: {m} to {o}"),
        ("tb", 3, 1, lambda m, o: f"Controlled the net: {m:g} blocks to {o:g}", lambda m, o: f"Beaten at the net: {m:g} blocks to {o:g}"),
        ("sa", 3, 1, lambda m, o: f"Aggressive serving: {m} aces to {o}", lambda m, o: f"Little serving pressure: {m} aces to {o}"),
        ("se", 4, -1, lambda m, o: f"Clean serving: {m} service errors to {o}", lambda m, o: f"Gave away {m} points on service errors (opponent {o})"),
        ("e", 6, -1, lambda m, o: f"Few attack errors: {m} to {o}", lambda m, o: f"Too many attack errors: {m} to {o}"),
        ("d", 10, 1, lambda m, o: f"Strong floor defense: {m} digs to {o}", lambda m, o: f"Fewer digs: {m} to {o}"),
        ("so", 0.08, 1, lambda m, o: f"Sided out well: won {m*100:.0f}% of points on the other team's serve",
         lambda m, o: f"Struggled to side out: won only {m*100:.0f}% of points on the other team's serve"),
        ("svp", 0.08, 1, lambda m, o: f"Scored on serve: won {m*100:.0f}% of their own serving points",
         lambda m, o: f"Rarely scored on serve: won {m*100:.0f}% of their own serving points"),
    ]
    teams = []
    for side in (0, 1):
        m, o = st[side], st[1 - side]
        sc_ = []
        for key, scale, sign, good, bad in metrics:
            if m.get(key) is None or o.get(key) is None:
                continue
            z = (m[key] - o[key]) / scale * sign
            sc_.append((z, key, good(m[key], o[key]), bad(m[key], o[key])))
        sc_.sort(key=lambda x: -x[0])
        strengths = [g for z, k, g, b in sc_ if z >= 1][:3] or [g for z, k, g, b in sc_[:1] if z > 0]
        weak = [b for z, k, g, b in sorted(sc_, key=lambda x: x[0]) if z <= -1][:3] or [b for z, k, g, b in sorted(sc_, key=lambda x: x[0])[:1] if z < 0]
        # opponent aces / reception errors as passing problems
        if o.get("sa") is not None and m.get("re") is not None and max(o["sa"], m["re"]) >= 6 and len(weak) < 3:
            weak.append(f"Serve receive under pressure: aced {o['sa']} times")
        tk = top(side, 5)
        if tk and m.get("k"):
            p = tk[0]
            share = p[5] / m["k"] if m["k"] else 0
            if share >= 0.4 and m["k"] >= 20:
                weak.append(f"Leaned on {p[0]} for {p[5]} of {m['k']} kills")
            many = sum(1 for p in P if p[1] == side and p[5] >= 8)
            if many >= 3:
                strengths.append(f"Balanced offense: {many} players with 8+ kills")
        star = [f"{p[0]} {p[5]} kills" for p in top(side, 5) if p[5] >= 5][:1]
        star += [f"{p[0]} {p[8]} assists" for p in top(side, 8) if p[8] >= 15][:1]
        star += [f"{p[0]} {p[11]} digs" for p in top(side, 11) if p[11] >= 10][:1]
        teams.append({"s": strengths[:4], "w": weak[:4], "p": star})
    return {"sum": " ".join(out), "t": teams, "win": W}


def main():
    data, out = sys.argv[1], sys.argv[2]
    for season in sys.argv[3:]:
        sdir = os.path.join(data, season)
        odir = os.path.join(out, season)
        os.makedirs(os.path.join(odir, "m"), exist_ok=True)
        contests = json.load(open(os.path.join(sdir, "contests.json")))
        gcmap = {}
        gcp = os.path.join(sdir, "gc.jsonl")
        if os.path.exists(gcp):
            for line in open(gcp):
                try:
                    r_ = json.loads(line)
                    gcmap[str(r_["id"])] = r_
                except Exception:
                    pass
        bracket = []
        for c in contests:
            if not (c.get("isChampionship") and c.get("bracketId")):
                continue
            bracket.append({"b": c["bracketId"], "id": c["contestId"], "st": c.get("gameState"),
                            "t": c.get("startTimeEpoch") if c.get("hasStartTime") else None, "d": c.get("startDate"),
                            "tv": c.get("broadcasterName") or "", "rd": c.get("roundDescription") or "",
                            "tm": [{"id": tm.get("seoname"), "n": tm.get("nameShort"), "seed": tm.get("seed"),
                                    "home": bool(tm.get("isHome")), "w": bool(tm.get("isWinner"))} for tm in c.get("teams") or []]})
        # keep one entry per bracket slot (the final one, else the latest)
        bslot = {}
        for e in sorted(bracket, key=lambda e: (e["st"] == "F", e["t"] or 0)):
            bslot[e["b"]] = e
        with open(os.path.join(odir, "bracket.json"), "w") as f:
            json.dump(sorted(bslot.values(), key=lambda e: e["b"]), f, separators=(",", ":"))
        contests = [c for c in contests if c.get("gameState") == "F"]
        contests.sort(key=lambda c: (c.get("startTimeEpoch") or 0, c["contestId"]))
        teams = {}
        players = {}
        matches = []
        pgames = []
        shards = collections.defaultdict(dict)
        stats = collections.Counter()
        for c in contests:
            cid = c["contestId"]
            path = os.path.join(sdir, "games", f"{cid}.json.gz")
            if not os.path.exists(path):
                stats["missing"] += 1
                continue
            g = json.load(gzip.open(path))
            # linescores from box/pbp? use gamecenter not fetched; derive from pbp final scores per set
            lines = []
            for per in ((g.get("pbp") or {}).get("periods") or []):
                sc = [(pl["homeScore"], pl["visitorScore"]) for s in per["playbyplayStats"] for pl in s["plays"]
                      if pl.get("homeScore") is not None]
                lines.append(max(sc, key=lambda x: x[0] + x[1]) if sc else None)
            g["_ls"] = lines
            if not g.get("gc") and str(cid) in gcmap:
                g["gc"] = gcmap[str(cid)]
            try:
                res = parse_game(g, c)
            except Exception as ex:  # noqa
                stats["error"] += 1
                print("ERR", cid, repr(ex)[:200], file=sys.stderr)
                continue
            if not res:
                stats["empty"] += 1
                continue
            home, away, roster, detail = res
            ct = {t["seoname"]: t for t in c["teams"]}
            hc, ac = ct.get(home["seoname"], {}), ct.get(away["seoname"], {})
            for t, cc in ((home, hc), (away, ac)):
                tid = t["seoname"]
                if tid not in teams:
                    teams[tid] = {"id": tid, "n": fix(t.get("nameShort")), "full": fix(t.get("nameFull")),
                                  "nick": fix(t.get("teamName") or ""), "col": t.get("color") or "#555",
                                  "conf": cc.get("conferenceSeo") or "", "d1": t.get("divisionName") == "d1"
                                  if t.get("divisionName") else True, "ranks": []}
            mi = len(matches)
            truth = detail.pop("truth", None)
            detail.pop("swap", None)
            if truth:
                setsc = [list(x) for x in truth]
            else:
                setsc = [[s["r"][-1][5], s["r"][-1][6]] if s["r"] else [0, 0] for s in detail["sets"]]
            hs = sum(1 for a, b in setsc if a > b)
            as_ = sum(1 for a, b in setsc if b > a)
            if not truth or not setsc:
                hs = int(hc["score"]) if hc.get("score") is not None else hs
                as_ = int(ac["score"]) if ac.get("score") is not None else as_
            if hs == as_:  # no usable result (missing score and play-by-play)
                print("NORES", cid, file=sys.stderr)
                continue
            date = c.get("startDate") or ""
            try:
                detail["ins"] = insight(detail, fix(home.get("nameShort")), fix(away.get("nameShort")), setsc)
            except Exception as ex:  # noqa
                print("INS", cid, repr(ex)[:150], file=sys.stderr)
            m = {"id": cid, "d": date, "h": home["seoname"], "a": away["seoname"], "hs": hs, "as": as_,
                 "hr": hc.get("teamRank"), "ar": ac.get("teamRank"), "sc": setsc,
                 "q": min((s["q"] for s in detail["sets"]), default="none", key=["ok", "rebuilt", "partial", "none"].index),
                 "ch": bool(c.get("isChampionship")), "rd": c.get("roundDescription") or "",
                 "t": [[tb["k"], tb["e"], tb["ta"], tb["sa"], tb["tb"], tb["d"]] if tb else None for tb in detail["tb"]]}
            matches.append(m)
            stats[m["q"]] += 1
            for side, t, rk in ((0, home, hc.get("teamRank")), (1, away, ac.get("teamRank"))):
                teams[t["seoname"]]["last"] = [mi, rk]
                if rk:
                    teams[t["seoname"]]["ranks"].append([mi, rk])
            # players
            for p in detail["p"]:
                side = p[1]
                tseo = home["seoname"] if side == 0 else away["seoname"]
                key = tseo + "|" + norm(p[0])
                if key not in players:
                    players[key] = {"t": tseo, "n": p[0], "no": p[2], "pos": p[3]}
                pl = players[key]
                if p[2] is not None:
                    pl["no"] = p[2]
                if p[3]:
                    pl["pos"] = p[3]
                if p[4] or p[7] or p[11] or p[8]:
                    pgames.append([key, mi] + p[4:20])
            shards[cid % NSHARD][str(cid)] = detail
        # aggregate players; drop PBP-only ghosts (no box line) and stray entries from
        # feeds that list one team's players under both teams
        gpk = collections.Counter(r[0] for r in pgames)
        byname = collections.defaultdict(list)
        for k in players:
            byname[k.split("|", 1)[1]].append(k)
        drop = set(k for k in players if not gpk[k])
        for nm, ks in byname.items():
            if len(ks) > 1:
                mx = max(gpk[k] for k in ks)
                drop.update(k for k in ks if gpk[k] <= 2 and mx >= 5)
        if drop:
            pgames = [r for r in pgames if r[0] not in drop]
            for k in drop:
                players.pop(k, None)
        keys = list(players)
        kidx = {k: i for i, k in enumerate(keys)}
        agg = collections.defaultdict(lambda: [0] * 16)
        pg_out = collections.defaultdict(list)
        for row in pgames:
            k, mi = row[0], row[1]
            vals = row[2:]
            a = agg[k]
            for j, v in enumerate(vals):
                a[j] += v
            pg_out[kidx[k]].append([mi] + vals)
        plist = []
        for k in keys:
            p = players[k]
            a = agg[k]
            gp = len(pg_out[kidx[k]])
            # fields: sp k e ta a sa se d bs ba re pts sv ra be bhe
            plist.append([p["t"], p["n"], p["no"], p["pos"], gp] + [round(x, 1) if isinstance(x, float) else x for x in a])
        # team aggregates
        tagg = collections.defaultdict(lambda: collections.Counter())
        rots = {}
        for mi, m in enumerate(matches):
            det = shards[m["id"] % NSHARD][str(m["id"])]
            for side, tid, oid in ((0, m["h"], m["a"]), (1, m["a"], m["h"])):
                ta = tagg[tid]
                won = (m["hs"] > m["as"]) == (side == 0)
                ta["w" if won else "l"] += 1
                my, op = (m["hs"], m["as"]) if side == 0 else (m["as"], m["hs"])
                ta["sw"] += my
                ta["sl"] += op
                tb, ob = det["tb"][side], det["tb"][1 - side]
                if tb:
                    for f in ("k", "e", "ta", "a", "sa", "se", "d", "bs", "ba", "re"):
                        ta[f] += tb[f]
                    ta["tb"] += tb["tb"]
                    ta["bx"] += 1
                if ob:
                    ta["ok"] += ob["k"]
                    ta["oe"] += ob["e"]
                    ta["ota"] += ob["ta"]
                rt = rots.setdefault(tid, [[0, 0, 0, 0] for _ in range(6)])
                for s in det["sets"]:
                    for r in s["r"]:
                        if r[0] == side:
                            ta["pw"] += 1
                        else:
                            ta["pl"] += 1
                        if r[7] is None:
                            continue
                        j = r[8 + side] % 6
                        k = (0 if r[0] == side else 1) + (0 if r[7] == side else 2)
                        rt[j][k] += 1
        tlist = []
        appear = collections.Counter()
        for m in matches:
            appear[m["h"]] += 1
            appear[m["a"]] += 1
        for tid, t in teams.items():
            t["d1"] = appear[tid] >= 10
            ta = tagg[tid]
            t.pop("last", None)
            t["rk"] = None
            t["best"] = min((r[1] for r in t["ranks"]), default=None)
            t["s"] = dict(ta)
            t["rot"] = rots.get(tid)
            tlist.append(t)
        import datetime as _dt
        def _d(mi):
            m_ = matches[mi]["d"]
            try:
                return _dt.datetime.strptime(m_, "%m/%d/%Y").date()
            except Exception:
                return _dt.date(2000, 1, 1)
        alld = [_d(r[0]) for t in tlist for r in t["ranks"]]
        if alld:
            dlast = max(alld)
            for t in tlist:
                inwin = [r for r in t["ranks"] if (dlast - _d(r[0])).days <= 13]
                t["rk"] = inwin[-1][1] if inwin else None
            idx_poll = dlast.isoformat()
        else:
            idx_poll = None
        # one team per rank number: keep the most recent
        byrk = {}
        for t in tlist:
            if t["rk"]:
                lastmi = t["ranks"][-1][0]
                if t["rk"] not in byrk or byrk[t["rk"]][0] < lastmi:
                    byrk[t["rk"]] = (lastmi, t["id"])
        keep = {v[1] for v in byrk.values()}
        for t in tlist:
            if t["rk"] and t["id"] not in keep:
                t["rk"] = None
        have = {t["rk"] for t in tlist if t["rk"]}
        for n in range(1, 26):
            if n in have:
                continue
            c = [t for t in tlist if not t["rk"] and t["ranks"] and t["ranks"][-1][1] == n]
            if c:
                c.sort(key=lambda t: t["ranks"][-1][0])
                c[-1]["rk"] = n
        idx = {"season": int(season), "poll": idx_poll, "teams": tlist, "matches": matches,
               "pf": ["team", "name", "no", "pos", "gp", "sp", "k", "e", "ta", "a", "sa", "se", "d", "bs", "ba", "re", "pts", "sv", "ra", "be", "bhe"],
               "players": plist}
        # gzip-compressed (about 4x smaller); the site unzips them in the browser
        def dump(obj, path):
            # mtime=0 keeps the file byte-identical when the data hasn't changed
            data = json.dumps(obj, separators=(",", ":")).encode()
            with open(path, "wb") as raw:
                with gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=raw, mtime=0) as f:
                    f.write(data)
        dump(idx, os.path.join(odir, "index.json.gz"))
        dump({str(k): v for k, v in pg_out.items()}, os.path.join(odir, "pgames.json.gz"))
        for sh, dd in shards.items():
            dump(dd, os.path.join(odir, "m", f"{sh}.json.gz"))
        print(season, dict(stats), "teams", len(teams), "players", len(plist))


if __name__ == "__main__":
    main()
