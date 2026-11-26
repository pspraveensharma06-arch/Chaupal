from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from accounts.models import CITIES
from moderation.profanity import contains_profanity
from polls.models import Poll, Topic

from . import services
from .models import Message, Room

MAX_VOICE_BYTES = 2 * 1024 * 1024
MAX_VOICE_SECONDS = 60
QUICK = ["Sahi baat hai bhai", "Arey nahi yaar", "Ek chai aur ho jaye ☕", "Mudde ki baat karo", "Wah, kya point hai!"]


def home(request):
    my_room = services.city_room(request.user.city) if request.user.is_authenticated and request.user.city else None
    topics = [services.topic_room(t) for t in Topic.objects.all()]
    for r in topics:
        r.present = len(services.present_ids(r.id))
    return render(request, "chaupal/home.html", {
        "my_room": my_room,
        "my_present": len(services.present_ids(my_room.id)) if my_room else 0,
        "live": services.live_rooms(),
        "topic_rooms": topics,
        "cities": CITIES,
    })


def go_city(request, city):
    return redirect(services.city_room(city.strip().title()))


def go_poll(request, pk):
    return redirect(services.poll_room(get_object_or_404(Poll.objects.visible(), pk=pk)))


def room(request, slug):
    r = get_object_or_404(Room.objects.select_related("poll", "mudda_poll"), slug=slug)
    before = request.GET.get("before")
    msgs = services.recent_messages(r, before_id=before)
    if request.headers.get("HX-Request") and before:
        return render(request, "chaupal/_older.html", {"room": r, "messages": msgs})
    mudda_text, mudda_poll = services.mudda_for(r)
    return render(request, "chaupal/room.html", {
        "room": r,
        "messages": msgs,
        "presence": services.presence(r.id),
        "mudda_text": mudda_text,
        "mudda_poll": mudda_poll,
        "sarpanch": services.sarpanch(r),
        "quick": QUICK,
    })


def _clean(text, limit=300):
    return " ".join((text or "").split())[:limit]


@login_required
@require_POST
@ratelimit(key="user", rate="20/m", method="POST", block=True)
def say(request, slug):
    r = get_object_or_404(Room, slug=slug)
    if request.POST.get("kind") == "haath":
        question = _clean(request.POST.get("text"), 150)
        options = [_clean(request.POST.get(f"opt{i}"), 40) for i in range(1, 5)]
        options = [o for o in options if o]
        if len(question) < 5 or len(options) < 2:
            return HttpResponseBadRequest("Sawaal aur kam se kam 2 option likhein.")
        if contains_profanity(question) or any(contains_profanity(o) for o in options):
            return HttpResponseBadRequest("Bhasha saaf rakhein.")
        m = services.post(r, request.user, Message.HAATH, question, options=options)
    else:
        text = _clean(request.POST.get("text"))
        if len(text) < 1:
            return HttpResponseBadRequest("Kuch toh boliye.")
        if contains_profanity(text):
            return HttpResponseBadRequest("Chaupal ki maryada rakhein, apshabd nahi.")
        m = services.post(r, request.user, Message.TEXT, text)
    return HttpResponse(services.render_message(m))


@login_required
@require_POST
@ratelimit(key="user", rate="6/m", method="POST", block=True)
def voice(request, slug):
    r = get_object_or_404(Room, slug=slug)
    f = request.FILES.get("audio")
    if not f or not (f.content_type or "").startswith("audio/") or f.size > MAX_VOICE_BYTES:
        return HttpResponseBadRequest("Awaaz record nahi hui ya bahut lambi hai (1 minute tak).")
    try:
        seconds = max(1, min(MAX_VOICE_SECONDS, int(float(request.POST.get("seconds", 1)))))
    except ValueError:
        seconds = 1
    m = services.post(r, request.user, Message.VOICE, voice=f, seconds=seconds)
    return HttpResponse(services.render_message(m))


@login_required
@require_POST
def haath(request, pk):
    m = get_object_or_404(Message, pk=pk, status=Message.ACTIVE)
    try:
        services.raise_hand(m, request.user, int(request.POST.get("choice", -1)))
    except (services.ChaupalError, ValueError):
        pass
    return HttpResponse(services.render_message(m))


@login_required
@require_POST
@ratelimit(key="user", rate="60/m", method="POST", block=True)
def chai(request, pk):
    m = get_object_or_404(Message, pk=pk, status=Message.ACTIVE)
    try:
        services.give_chai(m, request.user)
    except services.ChaupalError:
        pass
    m.refresh_from_db()
    return HttpResponse(services.render_message(m))
