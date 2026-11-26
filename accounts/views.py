import json
import secrets

from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from polls.models import Poll, Vote
from polls import masala
from polls.services import decorate_polls, raay_personality

from . import chitthi, otp
from .gamification import profile_game
from .forms import ProfileForm
from .models import CITIES, DEMO_USER, Chitthi, Follow, PushSubscription, User
from .sms import SMSError, get_sms_provider


def _safe_next(request, default="/"):
    nxt = request.POST.get("next") or request.GET.get("next") or default
    if url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return default


def login_page(request):
    if request.user.is_authenticated:
        return redirect(_safe_next(request))
    return render(request, "accounts/login.html", {
        "next": _safe_next(request),
        "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
        "demo_enabled": settings.DEMO_LOGIN,
        # without a real SMS provider OTPs only reach the server log, so hide the form in production
        "phone_enabled": settings.DEBUG or settings.SMS_PROVIDER != "console",
    })


@require_POST
def demo_login(request):
    """One tap login as a shared demo account (only when DEMO_LOGIN is on)."""
    if not settings.DEMO_LOGIN:
        raise Http404
    user, created = User.objects.get_or_create(username=DEMO_USER["username"], defaults=DEMO_USER)
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    if not user.is_active:
        raise Http404
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(_safe_next(request))


@require_POST
@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def otp_send(request):
    phone = otp.normalize_phone(request.POST.get("phone"))
    ctx = {"next": _safe_next(request)}
    if not phone:
        ctx["error"] = "Sahi 10 digit mobile number daalein."
        return render(request, "accounts/_otp_phone.html", ctx)
    code = otp.issue(phone)
    if code is None:
        ctx.update(phone=phone, info="OTP bhej diya hai. 30 second baad dobara maang sakte hain.")
        return render(request, "accounts/_otp_verify.html", ctx)
    try:
        get_sms_provider().send_otp(phone, code)
    except SMSError:
        ctx["error"] = "SMS nahi gaya. Thodi der baad koshish karein."
        return render(request, "accounts/_otp_phone.html", ctx)
    ctx["phone"] = phone
    return render(request, "accounts/_otp_verify.html", ctx)


@require_POST
@ratelimit(key="ip", rate="20/h", method="POST", block=True)
def otp_verify(request):
    phone = otp.normalize_phone(request.POST.get("phone"))
    nxt = _safe_next(request)
    if not phone or not otp.verify(phone, request.POST.get("code")):
        return render(request, "accounts/_otp_verify.html",
                      {"phone": phone, "next": nxt, "error": "OTP galat hai ya expire ho gaya."})
    user = User.objects.filter(phone=phone).first()
    if user is None:
        user = User.objects.create(username=f"u{secrets.token_hex(5)}", phone=phone)
        user.set_unusable_password()
        user.save(update_fields=["password"])
    if not user.is_active:
        return render(request, "accounts/_otp_verify.html",
                      {"phone": phone, "next": nxt, "error": "Ye account band kar diya gaya hai."})
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    resp = HttpResponse()
    resp["HX-Redirect"] = nxt if user.is_onboarded else f"/onboarding/?next={nxt}"
    return resp


@require_POST
def logout_view(request):
    logout(request)
    return redirect("/")


@login_required
def onboarding(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect(_safe_next(request))
    return render(request, "accounts/onboarding.html", {
        "form": form, "cities": CITIES, "next": _safe_next(request),
        "first_time": not request.user.is_onboarded,
    })


def profile(request, username):
    person = get_object_or_404(User, username=username, is_active=True)
    polls = list(Poll.objects.feed().filter(author=person)[:30])
    decorate_polls(polls, request.user)
    is_following = (
        request.user.is_authenticated
        and Follow.objects.filter(follower=request.user, following=person).exists()
    )
    personality = raay_personality(person)
    soch = {}
    if request.user.is_authenticated and request.user != person:
        soch["between"] = masala.soch_between(request.user, person)
    elif request.user == person:
        matches = masala.soch_matches(person)
        soch["jodidaar"] = masala.with_users(matches[:4])
        soch["ulti"] = masala.with_users([m for m in reversed(matches) if m["pct"] < 50][:2])
    return render(request, "accounts/profile.html", {
        "soch": soch,
        "saved": decorate_polls(list(Poll.objects.feed().filter(saves__user=person)[:10]), request.user)
        if request.user == person else [],
        "person": person,
        "polls": polls,
        "votes_count": Vote.objects.filter(user=person).count(),
        "followers": person.follower_set.count(),
        "following": person.following_set.count(),
        "is_following": is_following,
        "personality": personality,
        "game": profile_game(person, personality),
        "polls_count": Poll.objects.visible().filter(author=person).count(),
    })


@login_required
@require_POST
def follow_toggle(request, username):
    person = get_object_or_404(User, username=username, is_active=True)
    if person != request.user:
        rel = Follow.objects.filter(follower=request.user, following=person)
        if rel.exists():
            rel.delete()
        else:
            Follow.objects.create(follower=request.user, following=person)
            chitthi.on_follow(request.user, person)
    return render(request, "accounts/_follow_btn.html", {
        "person": person,
        "is_following": Follow.objects.filter(follower=request.user, following=person).exists(),
        "followers": person.follower_set.count(),
    })


@login_required
def chitthi_list(request):
    """📮 Chitthiyan: grouped by Aaj / Kal / Pehle. Opening the page marks them read."""
    items = list(Chitthi.objects.filter(user=request.user).select_related("actor")[:60])
    today = timezone.localdate()
    groups = {"Aaj": [], "Kal": [], "Pehle": []}
    for c in items:
        d = timezone.localtime(c.updated_at).date()
        groups["Aaj" if d == today else "Kal" if (today - d).days == 1 else "Pehle"].append(c)
    response = render(request, "accounts/chitthi.html", {
        "groups": [(k, v) for k, v in groups.items() if v],
        "unread_ids": {c.id for c in items if not c.is_read},
    })
    Chitthi.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return response


@login_required
def chitthi_badge(request):
    return render(request, "accounts/_bell.html", {
        "chitthi_unread": Chitthi.objects.filter(user=request.user, is_read=False).count()})


@login_required
@require_POST
def push_subscribe(request):
    try:
        data = json.loads(request.body)
        keys = data["keys"]
        PushSubscription.objects.update_or_create(
            endpoint=data["endpoint"],
            defaults={"user": request.user, "p256dh": keys["p256dh"], "auth": keys["auth"]},
        )
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"ok": False}, status=400)
    return JsonResponse({"ok": True})


def service_worker(request):
    path = settings.BASE_DIR / "static" / "js" / "sw.js"
    resp = HttpResponse(path.read_text(encoding="utf-8"), content_type="application/javascript")
    resp["Service-Worker-Allowed"] = "/"
    return resp
