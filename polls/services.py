from datetime import datetime, time, timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone

from accounts.models import RURAL

from . import counters
from .models import Option, Poll, Vote


class VoteError(Exception):
    pass


def change_window():
    return timedelta(minutes=settings.RAAY_VOTE_CHANGE_MINUTES)


# ---------- results ----------

LETTERS = "ABCD"
BADGE_MIN_VOTES = 10
CLOSE_GAP = 6        # top two within 6 points -> "Kaante ki takkar"
ONE_SIDED = 75       # leader at 75%+ -> "Ek-tarfa"
CITY_MIN_VOTES = 3   # need this many votes from your city to compare
AREA_MIN_VOTES = 2   # per side, for Gaon vs Shehar


def results(poll, options=None):
    """rows: [{option, count, pct, n (colour index), letter}], total"""
    options = list(options if options is not None else poll.options.all())
    counts = counters.counts_for(options)
    total = sum(counts.values())
    rows = []
    for i, o in enumerate(options):
        c = counts[o.id]
        rows.append({"option": o, "count": c, "pct": round(c * 100 / total) if total else 0,
                     "n": i, "letter": LETTERS[i] if i < len(LETTERS) else str(i + 1)})
    return rows, total


def result_badge(rows, total):
    if total < BADGE_MIN_VOTES or len(rows) < 2:
        return None
    pcts = sorted((r["pct"] for r in rows), reverse=True)
    if pcts[0] - pcts[1] <= CLOSE_GAP:
        return "close"
    if pcts[0] >= ONE_SIDED:
        return "onesided"
    return None


def results_payload(poll):
    rows, total = results(poll)
    return {"poll": poll.id, "total": total,
            "options": [{"id": r["option"].id, "count": r["count"], "pct": r["pct"]} for r in rows]}


def decorate_polls(polls, user):
    """Attach per-viewer state to Poll objects for templates:
    rows, total, badge, recent (votes in last hour), my_vote, can_change, show_results,
    and after voting: my_row, with_majority, city_view (your city vs the whole country)."""
    ids = [p.id for p in polls]
    if not ids:
        return polls
    now = timezone.now()
    recent = dict(
        Vote.objects.filter(poll__in=ids, updated_at__gte=now - timedelta(hours=1))
        .values_list("poll_id").annotate(n=Count("id"))
    )
    mine, city = {}, {}
    if user.is_authenticated:
        mine = {v.poll_id: v for v in Vote.objects.filter(user=user, poll__in=ids)}
        if mine and user.city:
            per_city = (Vote.objects.filter(poll__in=list(mine), user__city__iexact=user.city)
                        .values("poll_id", "option_id").annotate(n=Count("id")))
            for d in per_city:
                city.setdefault(d["poll_id"], {})[d["option_id"]] = d["n"]
    area = {}
    if mine:
        per_area = (Vote.objects.filter(poll__in=list(mine)).exclude(user__area="")
                    .values("poll_id", "option_id", "user__area").annotate(n=Count("id")))
        for d in per_area:
            side = "rural" if d["user__area"] in RURAL else "urban"
            bucket = area.setdefault(d["poll_id"], {}).setdefault(side, {})
            bucket[d["option_id"]] = bucket.get(d["option_id"], 0) + d["n"]

    from accounts.models import Reward
    from comments.reactions import summarize

    summarize(polls, "poll", user)
    won = {}
    for r in Reward.objects.filter(poll__in=ids).order_by("rank", "-day"):
        won.setdefault(r.poll_id, r)
    from .models import SavedPoll

    saved = set(SavedPoll.objects.filter(user=user, poll__in=ids).values_list("poll_id", flat=True)) \
        if user.is_authenticated else set()

    for p in polls:
        p.rows, p.total = results(p, p.options.all())
        p.badge = result_badge(p.rows, p.total)
        p.recent = recent.get(p.id, 0)
        p.reward = won.get(p.id)
        p.saved = p.id in saved
        p.my_vote = mine.get(p.id)
        p.show_results = p.my_vote is not None
        p.can_change = bool(p.my_vote and now - p.my_vote.created_at <= change_window())
        p.my_row = p.with_majority = p.city_view = p.area_view = None
        if not p.my_vote:
            continue
        top = max(r["pct"] for r in p.rows)
        for r in p.rows:
            r["mine"] = r["option"].id == p.my_vote.option_id
            if r["mine"]:
                p.my_row = r
        p.with_majority = p.my_row is not None and p.my_row["pct"] == top
        per = city.get(p.id, {})
        ct = sum(per.values())
        if ct >= CITY_MIN_VOTES:
            lead = max(p.rows, key=lambda r: per.get(r["option"].id, 0))
            p.city_view = {
                "city": user.city,
                "total": ct,
                "my_pct": round(per.get(p.my_vote.option_id, 0) * 100 / ct),
                "lead_text": lead["option"].text,
                "lead_pct": round(per.get(lead["option"].id, 0) * 100 / ct),
                "lead_n": lead["n"],
            }
        sides = {}
        for side, per in area.get(p.id, {}).items():
            st = sum(per.values())
            if st >= AREA_MIN_VOTES:
                lead = max(p.rows, key=lambda r: per.get(r["option"].id, 0))
                sides[side] = {"text": lead["option"].text, "pct": round(per.get(lead["option"].id, 0) * 100 / st),
                               "n": lead["n"], "total": st}
        if len(sides) == 2:
            p.area_view = sides

    from . import masala

    masala.decorate(polls, user)
    return polls


PERSONALITIES = [
    (70, "Janta ki awaaz", "Aap zyaadatar wahi sochte hain jo desh sochta hai."),
    (40, "Santulit soch", "Kabhi bheed ke saath, kabhi apni alag raah."),
    (0, "Alag soch wale", "Aap aksar wo kehte hain jo baaki nahi kehte."),
]


def raay_personality(user, limit=100):
    """Mainstream meter: how often the user's vote matches the leading option."""
    from collections import Counter

    votes = list(Vote.objects.filter(user=user).select_related("poll__topic")
                 .prefetch_related("poll__options").order_by("-created_at")[:limit])
    topics = Counter(v.poll.topic.name for v in votes)
    counted = majority = 0
    for v in votes:
        rows, total = results(v.poll, v.poll.options.all())
        if total < 5:
            continue
        counted += 1
        top = max(r["count"] for r in rows)
        if any(r["option"].id == v.option_id and r["count"] == top for r in rows):
            majority += 1
    if not counted:
        return {"pct": None, "topics": topics.most_common(3)}
    pct = round(majority * 100 / counted)
    label, blurb = next((lbl, b) for cut, lbl, b in PERSONALITIES if pct >= cut)
    return {"pct": pct, "label": label, "blurb": blurb, "counted": counted, "topics": topics.most_common(3)}


def close_fights(limit=3, days=7):
    """Recent polls where the top two options are nearly tied."""
    polls = list(Poll.objects.visible().filter(created_at__gte=timezone.now() - timedelta(days=days))
                 .prefetch_related("options").order_by("-created_at")[:60])
    scored = []
    for p in polls:
        rows, total = results(p, p.options.all())
        if total < BADGE_MIN_VOTES or len(rows) < 2:
            continue
        top2 = sorted(rows, key=lambda r: -r["pct"])[:2]
        scored.append((top2[0]["pct"] - top2[1]["pct"], -total, p, top2, total))
    scored.sort(key=lambda s: (s[0], s[1]))
    return [{"poll": s[2], "a": s[3][0], "b": s[3][1], "total": s[4]} for s in scored[:limit]]


def mood_today():
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    today_votes = Vote.objects.filter(created_at__gte=start)
    city_rows = list(today_votes.exclude(user__city="").values("user__city").annotate(n=Count("id")).order_by("-n"))
    top_n = city_rows[0]["n"] if city_rows else 0
    areas = dict(today_votes.exclude(user__area="").values_list("user__area").annotate(n=Count("id")))
    rural = sum(areas.get(a, 0) for a in RURAL)
    with_area = sum(areas.values())
    return {
        "votes": today_votes.count(),
        "polls": Poll.objects.visible().filter(created_at__gte=start).count(),
        "cities": len(city_rows),
        # Shehron ki ladai: most active cities today
        "city_board": [{"city": r["user__city"], "n": r["n"], "pct": round(r["n"] * 100 / top_n)} for r in city_rows[:5]],
        "rural_pct": round(rural * 100 / with_area) if with_area else None,
        "urban_pct": 100 - round(rural * 100 / with_area) if with_area else None,
    }


# ---------- voting ----------

def cast_vote(user, poll, option):
    """One vote per user per poll (DB unique constraint). Change allowed within the window."""
    if poll.status != Poll.ACTIVE:
        raise VoteError("Ye sawaal abhi voting ke liye khula nahi hai.")
    if poll.is_closed:
        raise VoteError("Is sawaal ki voting khatam ho chuki hai.")
    if option.poll_id != poll.id:
        raise VoteError("Galat option.")

    first_vote = False
    with transaction.atomic():
        vote = Vote.objects.select_for_update().filter(user=user, poll=poll).first()
        if vote is None:
            try:
                with transaction.atomic():
                    vote = Vote.objects.create(user=user, poll=poll, option=option)
            except IntegrityError:
                raise VoteError("Aap is sawaal pe pehle hi raay de chuke hain.")
            counters.incr(option.id, 1)
            first_vote = True
        elif vote.option_id != option.id:
            if timezone.now() - vote.created_at > change_window():
                raise VoteError(f"Raay sirf {settings.RAAY_VOTE_CHANGE_MINUTES} minute tak badal sakte hain.")
            old = vote.option_id
            vote.option = option
            vote.save(update_fields=["option", "updated_at"])
            counters.incr(old, -1)
            counters.incr(option.id, 1)
        else:
            return vote

        if first_vote and poll.is_daily:
            update_streak(user, poll)
        transaction.on_commit(lambda: broadcast_results(poll.id))
    if first_vote:
        from accounts import chitthi

        # with Redis the counter INCR lands on commit, so count the new vote ourselves if needed
        total = results(poll)[1]
        if counters.use_redis() and transaction.get_connection().in_atomic_block:
            total += 1
        chitthi.on_vote(poll, user, total)
    return vote


def broadcast_results(poll_id):
    layer = get_channel_layer()
    if layer is None:
        return
    poll = Poll.objects.get(pk=poll_id)
    async_to_sync(layer.group_send)(f"poll_{poll_id}", {"type": "poll.results", "data": results_payload(poll)})


# ---------- Aaj Ka Sawaal ----------

def update_streak(user, poll):
    day = poll.daily_date or timezone.localdate()
    if user.last_daily_vote == day:
        return
    if user.last_daily_vote == day - timedelta(days=1):
        user.streak += 1
    else:
        user.streak = 1
    user.longest_streak = max(user.longest_streak, user.streak)
    user.last_daily_vote = day
    user.save(update_fields=["streak", "longest_streak", "last_daily_vote"])


def daily_go_live(day):
    tz = timezone.get_current_timezone()
    return datetime.combine(day, time(settings.RAAY_DAILY_HOUR_IST), tzinfo=tz)


def next_daily_date():
    """Date of the next 8 PM IST slot."""
    now = timezone.localtime()
    today = now.date()
    return today if now < daily_go_live(today) else today + timedelta(days=1)


def publish_due_daily():
    """Activate any scheduled Aaj Ka Sawaal whose 8 PM has passed. Called by Celery Beat
    at 20:00 IST, and also on page views as a safety net. Returns newly published polls."""
    now = timezone.localtime()
    due = []
    for p in Poll.objects.filter(status=Poll.SCHEDULED, is_daily=True, daily_date__lte=now.date()):
        if now >= daily_go_live(p.daily_date):
            due.append(p)
    for p in due:
        Poll.objects.filter(pk=p.pk).update(status=Poll.ACTIVE)
        p.status = Poll.ACTIVE
    return due


def current_daily():
    publish_due_daily()
    return (Poll.objects.feed().filter(is_daily=True).order_by("-daily_date").first())


def daily_insight(poll, user):
    """'X% log aapke saath hain' + how many people you follow picked the same."""
    vote = Vote.objects.filter(user=user, poll=poll).first()
    if not vote:
        return None
    rows, total = results(poll)
    pct = next((r["pct"] for r in rows if r["option"].id == vote.option_id), 0)
    friends_same = Vote.objects.filter(
        poll=poll, option_id=vote.option_id, user__follower_set__follower=user
    ).count()
    return {"pct": pct, "friends_same": friends_same, "total": total}


# ---------- breakdown ----------

def breakdown(poll, field, limit=6):
    """Per-city or per-age-group percentages: [{label, total, rows:[{option, pct}]}]."""
    key = f"user__{field}"
    data = (Vote.objects.filter(poll=poll).exclude(**{key: ""})
            .values(key, "option_id").annotate(n=Count("id")))
    groups = {}
    for d in data:
        groups.setdefault(d[key], {})[d["option_id"]] = d["n"]
    options = list(poll.options.all())
    out = []
    for label, per in groups.items():
        total = sum(per.values())
        out.append({"label": label, "total": total, "rows": [
            {"option": o, "pct": round(per.get(o.id, 0) * 100 / total)} for o in options]})
    out.sort(key=lambda g: (-g["total"], g["label"]))
    return out[:limit] if field == "city" else sorted(out, key=lambda g: g["label"])


def questions_today(user):
    return Poll.objects.filter(author=user, created_at__gte=timezone.now() - timedelta(days=1)).count()
