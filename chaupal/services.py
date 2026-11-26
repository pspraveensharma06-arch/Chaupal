import time
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import CITIES, User

from .models import Chai, HaathVote, Member, Message, Room
from .places import famous_for

PRESENCE_TTL = 90  # seconds without a heartbeat before someone "uth gaya"


class ChaupalError(Exception):
    pass


# ---------- rooms ----------

def city_room(city):
    city = clean_city(city)
    slug = f"shehar-{slugify(city)}"
    room, _ = Room.objects.get_or_create(slug=slug, defaults={
        "name": f"{city} ki Chaupal", "kind": Room.CITY, "city": city})
    return room


def clean_city(city):
    """Match a known city's spelling, else Title Case."""
    city = " ".join((city or "").split())[:60]
    for known in CITIES:
        if known.lower() == city.lower():
            return known
    return city.title()


def place_room(city, place, created_by=None):
    """Chaupal for a famous spot / mohalla / gaon inside a city."""
    city, place = clean_city(city), " ".join((place or "").split())[:60]
    slug = f"jagah-{slugify(city)}-{slugify(place)}"[:120]
    room, _ = Room.objects.get_or_create(slug=slug, defaults={
        "name": f"{place} ki Chaupal", "kind": Room.PLACE, "city": city, "place": place,
        "created_by": created_by})
    return room


def city_panel(city):
    """Everything to pick from in one city: its main chaupal, the famous places (created on
    first view) and places people added. Each room gets .present and .member_count."""
    city = clean_city(city)
    main = city_room(city)
    for p in famous_for(city):
        place_room(city, p)
    places = list(Room.objects.filter(kind=Room.PLACE, city__iexact=city)
                  .annotate(member_count=Count("members")).order_by("-last_active", "name"))
    famous = {p.lower() for p in famous_for(city)}
    for r in places:
        r.present = len(present_ids(r.id))
        r.is_famous = r.place.lower() in famous
    places.sort(key=lambda r: (-r.present, not r.is_famous, -(r.last_active.timestamp() if r.last_active else 0)))
    main.present = len(present_ids(main.id))
    main.member_count = main.members.count()
    return {"city": city, "main": main, "places": places}


# ---------- joining ("Meri chaupalein") ----------

def join_room(user, room):
    Member.objects.get_or_create(user=user, room=room)


def leave_room(user, room):
    Member.objects.filter(user=user, room=room).delete()


def is_member(user, room):
    return user.is_authenticated and Member.objects.filter(user=user, room=room).exists()


def my_rooms(user):
    """Joined chaupals, plus the user's own city chaupal at the top."""
    if not user.is_authenticated:
        return []
    rooms = [m.room for m in Member.objects.filter(user=user).select_related("room")]
    if user.city:
        home = city_room(user.city)
        rooms = [home] + [r for r in rooms if r.pk != home.pk]
    for r in rooms:
        r.present = len(present_ids(r.id))
    return rooms


def city_chaupals(limit=5):
    """Sidebar 'Shehar ki chaupal': city rooms with the most people right now / recently."""
    rooms = list(Room.objects.filter(kind__in=[Room.CITY, Room.PLACE])
                 .annotate(member_count=Count("members")).order_by("-last_active")[:30])
    for r in rooms:
        r.present = len(present_ids(r.id))
    rooms.sort(key=lambda r: (-r.present, -(r.last_active.timestamp() if r.last_active else 0), -r.member_count))
    return rooms[:limit]


def topic_room(topic):
    room, _ = Room.objects.get_or_create(slug=f"topic-{topic.slug}", defaults={
        "name": f"{topic.name} ka Adda", "kind": Room.TOPIC, "topic": topic})
    return room


def poll_room(poll):
    room, _ = Room.objects.get_or_create(poll=poll, defaults={
        "slug": f"sawaal-{poll.pk}", "name": f"Baithak: {poll.question[:90]}", "kind": Room.POLL,
        "mudda": poll.question, "mudda_poll": poll})
    return room


def mudda_for(room):
    """(text, poll) pinned on top: the room's own mudda, else today's Aaj Ka Sawaal."""
    if room.mudda or room.mudda_poll:
        return room.mudda or room.mudda_poll.question, room.mudda_poll
    from polls.services import current_daily

    daily = current_daily()
    return (daily.question, daily) if daily else ("", None)


# ---------- presence (who is sitting in the chaupal right now) ----------

def _pkey(room_id):
    return f"chp:pres:{room_id}"


def _alive(data):
    now = time.time()
    return {uid: ts for uid, ts in data.items() if now - ts < PRESENCE_TTL}


def join(room_id, user_id):
    data = _alive(cache.get(_pkey(room_id), {}))
    data[user_id] = time.time()
    cache.set(_pkey(room_id), data, PRESENCE_TTL * 2)


def leave(room_id, user_id):
    data = _alive(cache.get(_pkey(room_id), {}))
    data.pop(user_id, None)
    cache.set(_pkey(room_id), data, PRESENCE_TTL * 2)


def present_ids(room_id):
    return list(_alive(cache.get(_pkey(room_id), {})))


def presence(room_id, limit=8):
    ids = present_ids(room_id)
    users = list(User.objects.filter(pk__in=ids, is_active=True)[:limit])
    return {"count": len(ids), "users": users}


# ---------- messages ----------

def prepare(messages):
    """Attach haath tallies: m.tally = [{text, count, pct}], m.haath_total."""
    haath = [m for m in messages if m.kind == Message.HAATH]
    counts = {}
    if haath:
        for row in HaathVote.objects.filter(message__in=haath).values("message_id", "choice").annotate(n=Count("id")):
            counts.setdefault(row["message_id"], {})[row["choice"]] = row["n"]
    for m in messages:
        if m.kind != Message.HAATH:
            continue
        per = counts.get(m.id, {})
        total = sum(per.values())
        m.haath_total = total
        m.tally = [{"i": i, "text": t, "count": per.get(i, 0),
                    "pct": round(per.get(i, 0) * 100 / total) if total else 0} for i, t in enumerate(m.options)]
    return messages


def recent_messages(room, before_id=None, limit=50):
    qs = room.messages.filter(status=Message.ACTIVE).select_related("author")
    if before_id:
        qs = qs.filter(pk__lt=before_id)
    msgs = list(qs.order_by("-created_at")[:limit])[::-1]
    return prepare(msgs)


def render_message(m):
    prepare([m])
    return render_to_string("chaupal/_message.html", {"m": m})


def _broadcast(room_id, payload):
    layer = get_channel_layer()
    if layer is not None:
        async_to_sync(layer.group_send)(f"chaupal_{room_id}", {"type": "chaupal.event", "data": payload})


def broadcast_message(m, event="msg"):
    transaction.on_commit(lambda: _broadcast(m.room_id, {"type": event, "id": m.id, "html": render_message(m)}))


def broadcast_presence(room_id):
    p = presence(room_id)
    html = render_to_string("chaupal/_presence.html", {"p": p})
    _broadcast(room_id, {"type": "presence", "count": p["count"], "html": html})


def post(room, user, kind=Message.TEXT, text="", options=None, voice=None, seconds=0):
    m = Message.objects.create(room=room, author=user, kind=kind, text=text, options=options or [],
                               voice=voice or "", voice_seconds=seconds)
    Room.objects.filter(pk=room.pk).update(last_active=timezone.now())
    join_room(user, room)  # speaking in a chaupal means you're part of it
    broadcast_message(m)
    return m


def raise_hand(message, user, choice):
    if message.kind != Message.HAATH or not 0 <= choice < len(message.options):
        raise ChaupalError("Galat option")
    try:
        with transaction.atomic():
            HaathVote.objects.create(message=message, user=user, choice=choice)
    except IntegrityError:
        raise ChaupalError("Aap pehle hi haath utha chuke hain")
    broadcast_message(message, "update")


def give_chai(message, user):
    if message.author_id == user.id:
        raise ChaupalError("Apne aap ko chai nahi pila sakte")
    try:
        with transaction.atomic():
            Chai.objects.create(message=message, giver=user, receiver_id=message.author_id)
            Message.objects.filter(pk=message.pk).update(chai_count=F("chai_count") + 1)
    except IntegrityError:
        raise ChaupalError("Aap pehle hi chai pila chuke hain")
    message.refresh_from_db(fields=["chai_count"])
    broadcast_message(message, "update")
    from accounts.chitthi import on_chai

    on_chai(message, user)


def sarpanch(room, days=7):
    """Whoever got the most chai in this chaupal this week."""
    row = (Chai.objects.filter(message__room=room, created_at__gte=timezone.now() - timedelta(days=days))
           .values("receiver").annotate(n=Count("id")).order_by("-n").first())
    if not row:
        return None
    return {"user": User.objects.get(pk=row["receiver"]), "chai": row["n"]}


def live_rooms(limit=8):
    """Rooms with recent activity, people present first."""
    since = timezone.now() - timedelta(days=3)
    rooms = list(Room.objects.filter(last_active__gte=since).select_related("poll")[:40])
    last = {r["room"]: r for r in Message.objects.filter(room__in=rooms, status=Message.ACTIVE)
            .values("room").annotate(last=Max("id"))}
    last_msgs = Message.objects.select_related("author").in_bulk([v["last"] for v in last.values()])
    for r in rooms:
        r.present = len(present_ids(r.id))
        lm = last.get(r.id)
        r.last_msg = last_msgs.get(lm["last"]) if lm else None
    rooms.sort(key=lambda r: (-r.present, -(r.last_active.timestamp() if r.last_active else 0)))
    return rooms[:limit]
