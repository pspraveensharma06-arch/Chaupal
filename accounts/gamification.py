"""Raay Points, levels, badges and the daily Trending inaam.
Points are computed from activity; only trending rewards are stored (Reward)."""
from datetime import datetime, time, timedelta

from django.db.models import Count, Sum
from django.utils import timezone

from .models import RURAL, Reward, User

POINTS = {"vote": 1, "comment": 2, "poll": 5, "streak_day": 3, "chai": 2}

LEVELS = [
    (0, "Rookie", "🐣"),
    (25, "Raaybaaz", "🗣️"),
    (100, "Charcha Champion", "🎤"),
    (300, "Opinion Guru", "🧠"),
    (1000, "Desh ka Influencer", "👑"),
]


def level_for(points):
    idx = max(i for i, (cut, _, _) in enumerate(LEVELS) if points >= cut)
    cut, name, emoji = LEVELS[idx]
    nxt = LEVELS[idx + 1] if idx + 1 < len(LEVELS) else None
    progress = 100 if not nxt else round((points - cut) * 100 / (nxt[0] - cut))
    return {
        "name": name, "emoji": emoji, "number": idx + 1, "progress": progress,
        "next_name": nxt[1] if nxt else None, "to_next": (nxt[0] - points) if nxt else 0,
    }


def activity(user):
    from comments.models import Comment
    from polls.models import Option, Poll, Vote

    votes = Vote.objects.filter(user=user).count()
    comments = Comment.objects.filter(author=user, status="active").count()
    polls = Poll.objects.visible().filter(author=user).count()
    best_poll = (Option.objects.filter(poll__author=user, poll__status="active")
                 .values("poll").annotate(n=Sum("vote_count")).order_by("-n").first())
    rewards = Reward.objects.filter(user=user).aggregate(n=Count("id"), pts=Sum("points"))
    from chaupal.models import Chai

    return {"votes": votes, "comments": comments, "polls": polls,
            "chai": Chai.objects.filter(receiver=user).count(),
            "best_poll_votes": best_poll["n"] if best_poll else 0,
            "rewards": rewards["n"], "reward_points": rewards["pts"] or 0}


def points_for(user, act=None):
    act = act or activity(user)
    return (act["votes"] * POINTS["vote"] + act["comments"] * POINTS["comment"]
            + act["polls"] * POINTS["poll"] + user.longest_streak * POINTS["streak_day"]
            + act["chai"] * POINTS["chai"] + act["reward_points"])


# ---------- Trending inaam ----------

PRIZES = {1: 100, 2: 50, 3: 25}
PRIZE_MIN_VOTES = 5     # a question needs at least this many votes that day to win
AWARD_HOUR, AWARD_MINUTE = 23, 55


def _day_bounds(day):
    tz = timezone.get_current_timezone()
    start = datetime.combine(day, time.min, tzinfo=tz)
    return start, start + timedelta(days=1)


def trending_race(day=None, limit=3):
    """Questions with the most new votes on `day` (IST). Aaj Ka Sawaal is not in the race."""
    from polls.models import Poll, Vote

    day = day or timezone.localdate()
    start, end = _day_bounds(day)
    rows = (Vote.objects.filter(created_at__gte=start, created_at__lt=end, poll__status=Poll.ACTIVE,
                                poll__is_daily=False, poll__author__is_active=True)
            .values("poll").annotate(n=Count("id")).order_by("-n", "poll")[:limit])
    polls = Poll.objects.select_related("author", "topic").in_bulk([r["poll"] for r in rows])
    race = []
    for i, r in enumerate(rows, start=1):
        race.append({"rank": i, "poll": polls[r["poll"]], "votes": r["n"], "prize": PRIZES.get(i, 0),
                     "eligible": r["n"] >= PRIZE_MIN_VOTES})
    return race


def award_trending(day=None):
    """Give the day's prizes. Safe to run more than once for the same day."""
    day = day or timezone.localdate()
    created = []
    for r in trending_race(day):
        if not r["eligible"] or not r["prize"]:
            continue
        reward, new = Reward.objects.get_or_create(day=day, rank=r["rank"], defaults={
            "user": r["poll"].author, "poll": r["poll"], "votes": r["votes"], "points": r["prize"]})
        if new:
            created.append(reward)
            from .chitthi import on_reward

            on_reward(reward)
    return created


def award_time(day=None):
    day = day or timezone.localdate()
    return datetime.combine(day, time(AWARD_HOUR, AWARD_MINUTE), tzinfo=timezone.get_current_timezone())


def badges(user, act, personality):
    pct = personality.get("pct")
    counted = personality.get("counted", 0)
    rows = [
        ("🗳️", "Pehli raay", "Pehli baar raay di", act["votes"] >= 1),
        ("🔥", "7 din streak", "Lagataar 7 din Aaj Ka Sawaal", user.longest_streak >= 7),
        ("💬", "Charchebaaz", "10 comments kiye", act["comments"] >= 10),
        ("❓", "Sawaali", "5 sawaal poochhe", act["polls"] >= 5),
        ("🚀", "Trend setter", "Ek sawaal pe 50+ raay", act["best_poll_votes"] >= 50),
        ("📣", "Janta ki awaaz", "70%+ baar majority ke saath", pct is not None and pct >= 70 and counted >= 5),
        ("🦄", "Alag soch", "Aksar bheed se alag raay", pct is not None and pct < 40 and counted >= 5),
        ("🌾", "Gaon ka sher", "Gaon/kasba se 20+ raay", user.area in RURAL and act["votes"] >= 20),
        ("💯", "Century", "100 raay de di", act["votes"] >= 100),
        ("⭐", "Trending Star", "Sawaal din ke top 3 trending mein", act["rewards"] >= 1),
        ("☕", "Chaupal ki shaan", "Chaupal mein 10 chai mili", act["chai"] >= 10),
    ]
    return [{"emoji": e, "name": n, "desc": d, "earned": ok} for e, n, d, ok in rows]


def profile_game(user, personality):
    act = activity(user)
    pts = points_for(user, act)
    return {"points": pts, "level": level_for(pts), "badges": badges(user, act, personality), "activity": act,
            "rewards": list(Reward.objects.filter(user=user).select_related("poll")[:10])}


def weekly_leaders(limit=5):
    """Top raaybaaz this week: votes + 2 x comments in the last 7 days."""
    from comments.models import Comment
    from polls.models import Vote

    since = timezone.now() - timedelta(days=7)
    score = {}
    for row in Vote.objects.filter(created_at__gte=since).values("user").annotate(n=Count("id")):
        score[row["user"]] = score.get(row["user"], 0) + row["n"] * POINTS["vote"]
    for row in Comment.objects.filter(created_at__gte=since, status="active").values("author").annotate(n=Count("id")):
        score[row["author"]] = score.get(row["author"], 0) + row["n"] * POINTS["comment"]
    top = sorted(score.items(), key=lambda kv: -kv[1])[:limit]
    users = User.objects.in_bulk([uid for uid, _ in top])
    return [{"user": users[uid], "points": pts} for uid, pts in top if uid in users and users[uid].is_active]
