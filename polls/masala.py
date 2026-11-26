"""Masala: the features that make a poll feel alive.

- Heat meter   : how hot a question is (close split + vote speed + debate)
- Aamne-saamne : the strongest comment from each of the two leading sides
- Jung alert   : when two groups (Gen Z vs 45+, gaon vs shehar) pick opposite answers
- Soch milao   : how often two people vote the same way
"""
from collections import defaultdict

from django.core.cache import cache
from django.db.models import Count

from accounts.models import RURAL, URBAN, User

from .models import Vote

# ---------- Heat meter ----------

HEAT_LEVELS = [  # (min score, key, emoji, label)
    (80, "aag", "🔥", "Aag lagi hai"),
    (60, "tez", "🌶️", "Tez garam"),
    (35, "garam", "☀️", "Garam"),
    (0, "thanda", "🧊", "Thanda"),
]
HEAT_MIN_VOTES = 3


def heat_score(p):
    """0-100. 40% how evenly split, 35% votes in the last hour, 25% comments + reactions."""
    if p.total < HEAT_MIN_VOTES:
        return 0
    pcts = sorted((r["pct"] for r in p.rows), reverse=True)
    gap = pcts[0] - (pcts[1] if len(pcts) > 1 else 0)
    closeness = max(0, 100 - gap * 2)                      # 50/50 -> 100, 75/25 -> 0
    velocity = min(100, getattr(p, "recent", 0) * 4)       # 25+ votes in the last hour -> max
    debate = min(100, (getattr(p, "comment_count", 0) or 0) * 5 + getattr(p, "reaction_total", 0) * 2)
    return round(0.4 * closeness + 0.35 * velocity + 0.25 * debate)


def heat_level(score):
    for cut, key, emoji, label in HEAT_LEVELS:
        if score >= cut:
            return {"score": score, "key": key, "emoji": emoji, "label": label}


# ---------- Aamne-saamne ----------

def attach_face_off(polls):
    """p.face_off = [side, side] where side = {n, text, pct, comment} for the two leading options
    that each have a top-level text comment from someone who voted for them; else None."""
    from comments.models import Comment

    ids = [p.id for p in polls]
    comments = list(
        Comment.objects.filter(poll__in=ids, status=Comment.ACTIVE, parent__isnull=True)
        .exclude(text="").select_related("author").order_by("-likes", "created_at")
    )
    stance = {(pid, uid): oid for pid, uid, oid in Vote.objects.filter(
        poll__in=ids, user__in={c.author_id for c in comments}).values_list("poll_id", "user_id", "option_id")}
    best = defaultdict(dict)
    for c in comments:
        oid = stance.get((c.poll_id, c.author_id))
        if oid and oid not in best[c.poll_id]:
            best[c.poll_id][oid] = c
    for p in polls:
        sides = [
            {"n": r["n"], "text": r["option"].text, "pct": r["pct"], "comment": best[p.id][r["option"].id]}
            for r in sorted(p.rows, key=lambda r: -r["count"]) if r["option"].id in best[p.id]
        ]
        p.face_off = sides[:2] if len(sides) >= 2 else None


# ---------- Jung alert ----------

JUNG_MIN = 3  # votes needed in each group
JUNG_GROUPS = [
    ("user__age_group", ("Gen Z", ("13-17", "18-24")), ("45+ wale", ("45-59", "60+"))),
    ("user__area", ("Gaon", RURAL), ("Shehar", URBAN)),
]


def attach_jung(polls):
    """p.jung = strongest clash where two groups' leading options differ, else None."""
    ids = [p.id for p in polls]
    data = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    rows = (Vote.objects.filter(poll__in=ids)
            .values("poll_id", "option_id", "user__age_group", "user__area").annotate(n=Count("id")))
    for r in rows:
        for field, (la, va), (lb, vb) in JUNG_GROUPS:
            if r[field] in va:
                data[r["poll_id"]][la][r["option_id"]] += r["n"]
            elif r[field] in vb:
                data[r["poll_id"]][lb][r["option_id"]] += r["n"]
    for p in polls:
        by_opt = {r["option"].id: r for r in p.rows}
        best = None
        for _, (la, _), (lb, _) in JUNG_GROUPS:
            a, b = data[p.id][la], data[p.id][lb]
            ta, tb = sum(a.values()), sum(b.values())
            if ta < JUNG_MIN or tb < JUNG_MIN:
                continue
            oa, ob = max(a, key=a.get), max(b, key=b.get)
            if oa == ob:
                continue
            pa, pb = round(a[oa] * 100 / ta), round(b[ob] * 100 / tb)
            clash = {"a_label": la, "a_pct": pa, "a_text": by_opt[oa]["option"].text, "a_n": by_opt[oa]["n"],
                     "b_label": lb, "b_pct": pb, "b_text": by_opt[ob]["option"].text, "b_n": by_opt[ob]["n"],
                     "strength": pa + pb}
            if not best or clash["strength"] > best["strength"]:
                best = clash
        p.jung = best


# ---------- Soch milao ----------

MATCH_MIN_COMMON = 3


def _my_votes(user, limit=300):
    return dict(Vote.objects.filter(user=user).order_by("-created_at").values_list("poll_id", "option_id")[:limit])


def soch_matches(user):
    """All users who share 3+ polls with `user`: [{user_id, pct, common, same}], best match first."""
    key = f"soch:{user.pk}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    mine = _my_votes(user)
    stats = defaultdict(lambda: [0, 0])  # user_id -> [common, same]
    for uid, pid, oid in Vote.objects.filter(poll_id__in=list(mine)).exclude(user=user).values_list(
            "user_id", "poll_id", "option_id"):
        stats[uid][0] += 1
        stats[uid][1] += mine[pid] == oid
    out = [{"user_id": uid, "common": c, "same": s, "pct": round(s * 100 / c)}
           for uid, (c, s) in stats.items() if c >= MATCH_MIN_COMMON]
    out.sort(key=lambda m: (-m["pct"], -m["common"]))
    cache.set(key, out, 300)
    return out


def with_users(matches):
    users = User.objects.filter(is_active=True).in_bulk([m["user_id"] for m in matches])
    return [{**m, "user": users[m["user_id"]]} for m in matches if m["user_id"] in users]


def soch_between(a, b):
    """Match between two people + up to 3 questions where they disagree."""
    mine, theirs = _my_votes(a), _my_votes(b)
    common = [pid for pid in mine if pid in theirs]
    if len(common) < MATCH_MIN_COMMON:
        return {"common": len(common), "pct": None, "fights": []}
    same = sum(mine[pid] == theirs[pid] for pid in common)
    from .models import Option, Poll

    diff = [pid for pid in common if mine[pid] != theirs[pid]][:3]
    polls = Poll.objects.in_bulk(diff)
    opts = Option.objects.in_bulk([mine[pid] for pid in diff] + [theirs[pid] for pid in diff])
    fights = [{"poll": polls[pid], "mine": opts[mine[pid]].text, "theirs": opts[theirs[pid]].text}
              for pid in diff if pid in polls]
    return {"common": len(common), "pct": round(same * 100 / len(common)), "fights": fights}


def attach_soch(polls, user):
    """For polls the user voted on: did their best soch-match pick the same thing here?"""
    voted = {p.id: p.my_vote.option_id for p in polls if getattr(p, "my_vote", None)}
    for p in polls:
        p.soch = None
    if not user.is_authenticated or not voted:
        return
    top = [m for m in soch_matches(user) if m["pct"] >= 60][:8]
    if not top:
        return
    rank = {m["user_id"]: i for i, m in enumerate(top)}
    pct = {m["user_id"]: m["pct"] for m in top}
    picks = defaultdict(list)
    for pid, uid, oid in Vote.objects.filter(poll__in=list(voted), user__in=list(rank)).values_list(
            "poll_id", "user_id", "option_id"):
        picks[pid].append((rank[uid], uid, oid))
    users = User.objects.in_bulk(list(rank))
    for p in polls:
        if p.id not in picks:
            continue
        _, uid, oid = min(picks[p.id])
        their = next((r for r in p.rows if r["option"].id == oid), None)
        p.soch = {"user": users[uid], "pct": pct[uid], "same": oid == voted[p.id],
                  "their_text": their["option"].text if their else "", "their_n": their["n"] if their else 0}


def decorate(polls, user):
    for p in polls:
        p.heat = heat_level(heat_score(p))
    attach_face_off(polls)
    attach_jung(polls)
    attach_soch(polls, user)
