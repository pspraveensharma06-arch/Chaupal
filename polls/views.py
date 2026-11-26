from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from accounts.models import AREAS, CITIES
from comments.services import stance_counts, thread_for

from . import services
from .forms import DURATION_DELTA, AskForm, shrink_image
from .models import Option, Poll, SavedPoll, Topic
from .og import render_og_image, render_story_image

PAGE_SIZE = 10
AREA_LABELS = dict(AREAS)
TABS = [("trending", "Trending"), ("garam", "🔥 Garam"), ("new", "Naye sawaal"), ("city", "Mera Shehar"),
        ("friends", "Dost")]
GARAM_POOL = 120  # recent questions considered for the Garam tab (sorted by heat in Python)


def ratelimited(request, exception):
    return render(request, "429.html", status=429)


def trending_qs():
    since = timezone.now() - timedelta(hours=24)
    return Poll.objects.feed().annotate(
        recent_votes=Count("votes", filter=Q(votes__updated_at__gte=since), distinct=True)
    ).order_by("-is_pinned", "-recent_votes", "-created_at")


def _feed_queryset(request, tab):
    user = request.user
    if tab == "new":
        return Poll.objects.feed()
    if tab == "city":
        if not user.is_authenticated or not user.city:
            return Poll.objects.none()
        return Poll.objects.feed().filter(Q(city__iexact=user.city) | Q(author__city__iexact=user.city))
    if tab == "friends":
        if not user.is_authenticated:
            return Poll.objects.none()
        return Poll.objects.feed().filter(author__follower_set__follower=user)
    return trending_qs()


def _paged(request, qs, extra=None):
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page") or 1)
    polls = services.decorate_polls(list(page.object_list), request.user)
    ctx = {"polls": polls, "page": page}
    ctx.update(extra or {})
    return ctx


def home(request):
    tab = request.GET.get("tab", "trending")
    if tab not in dict(TABS):
        tab = "trending"
    if tab == "garam":
        pool = services.decorate_polls(list(Poll.objects.feed()[:GARAM_POOL]), request.user)
        pool = [p for p in pool if p.heat["score"] > 0]
        pool.sort(key=lambda p: (-p.heat["score"], -p.created_at.timestamp()))
        page = Paginator(pool, PAGE_SIZE).get_page(request.GET.get("page") or 1)
        ctx = {"polls": page.object_list, "page": page, "tab": tab, "tabs": TABS}
    else:
        ctx = _paged(request, _feed_queryset(request, tab), {"tab": tab, "tabs": TABS})
    if request.headers.get("HX-Request"):
        return render(request, "polls/_feed_page.html", ctx)
    from chaupal.services import live_rooms

    ctx["chaupal_live"] = live_rooms(6)
    return render(request, "polls/home.html", ctx)


def trending(request):
    ctx = _paged(request, trending_qs(), {"tab": "trending", "show_rank": True})
    if request.headers.get("HX-Request"):
        return render(request, "polls/_feed_page.html", ctx)
    return render(request, "polls/trending.html", ctx)


def topic(request, slug):
    t = get_object_or_404(Topic, slug=slug)
    ctx = _paged(request, Poll.objects.feed().filter(topic=t), {"topic": t})
    if request.headers.get("HX-Request"):
        return render(request, "polls/_feed_page.html", ctx)
    return render(request, "polls/topic.html", ctx)


def poll_detail(request, pk):
    poll = get_object_or_404(Poll.objects.feed(), pk=pk)
    services.decorate_polls([poll], request.user)
    similar = list(Poll.objects.feed().filter(topic=poll.topic).exclude(pk=poll.pk)[:5])
    comments = thread_for(poll, request.user)
    ctx = {
        "poll": poll,
        "detail": True,
        "similar": similar,
        "comments": comments,
        "sides": stance_counts(comments, poll),
        "share_url": f"{settings.SITE_URL}{poll.get_absolute_url()}",
        "og_image": f"{settings.SITE_URL}{poll.get_absolute_url()}og.png",
    }
    if poll.show_results:
        ctx["by_city"] = services.breakdown(poll, "city")
        ctx["by_age"] = services.breakdown(poll, "age_group")
        by_area = services.breakdown(poll, "area")
        for g in by_area:
            g["label"] = AREA_LABELS.get(g["label"], g["label"])
        ctx["by_area"] = by_area
    if poll.is_daily and request.user.is_authenticated:
        ctx["insight"] = services.daily_insight(poll, request.user)
    return render(request, "polls/detail.html", ctx)


@login_required
@require_POST
@ratelimit(key="user", rate="60/m", method="POST", block=True)
def vote(request, pk):
    poll = get_object_or_404(Poll, pk=pk)
    option = get_object_or_404(Option, pk=request.POST.get("option"), poll=poll)
    error = None
    try:
        services.cast_vote(request.user, poll, option)
    except services.VoteError as e:
        error = str(e)
    poll = Poll.objects.feed().get(pk=pk)
    services.decorate_polls([poll], request.user)
    jhatpat = request.POST.get("mode") == "jhatpat"
    ctx = {"poll": poll, "vote_error": error, "is_htmx": True, "jhatpat": jhatpat}
    if jhatpat and not error:
        request.session["jp_combo"] = request.session.get("jp_combo", 0) + 1
        ctx["combo"] = request.session["jp_combo"]
    if poll.is_daily:
        ctx["insight"] = services.daily_insight(poll, request.user)
    cache.delete(f"pts:{request.user.pk}")
    return render(request, "polls/_poll_body.html", ctx)


@login_required
@require_POST
def save_toggle(request, pk):
    poll = get_object_or_404(Poll.objects.visible(), pk=pk)
    deleted, _ = SavedPoll.objects.filter(user=request.user, poll=poll).delete()
    if not deleted:
        SavedPoll.objects.get_or_create(user=request.user, poll=poll)
    poll.saved = not deleted
    return render(request, "polls/_save_btn.html", {"poll": poll})


def _next_jhatpat(request):
    skipped = request.session.get("jp_skip", [])
    return (Poll.objects.feed().exclude(votes__user=request.user).exclude(pk__in=skipped)
            .order_by("-is_pinned", "-created_at").first())


@login_required
def jhatpat(request):
    """Gen-Z rapid mode: one question at a time, vote, see result, next."""
    if not request.headers.get("HX-Request"):
        request.session["jp_combo"] = 0
        request.session["jp_skip"] = []
    elif request.GET.get("skip"):
        try:
            request.session["jp_skip"] = request.session.get("jp_skip", [])[-50:] + [int(request.GET["skip"])]
        except ValueError:
            pass
        request.session["jp_combo"] = 0
    poll = _next_jhatpat(request)
    if poll:
        services.decorate_polls([poll], request.user)
    ctx = {"poll": poll, "combo": request.session.get("jp_combo", 0),
           "left": Poll.objects.visible().exclude(votes__user=request.user).count()}
    if request.headers.get("HX-Request"):
        return render(request, "polls/_jhatpat_card.html", ctx)
    return render(request, "polls/jhatpat.html", ctx)


@login_required
# django-ratelimit is the abuse guard (counts every POST); the exact 10/day rule is the DB check.
@ratelimit(key="user", rate=f"{settings.RAAY_QUESTIONS_PER_DAY * 3}/d", method="POST", block=False)
def ask(request):
    limit = settings.RAAY_QUESTIONS_PER_DAY
    form = AskForm(request.POST or None, request.FILES or None, initial={"lang": request.user.lang})
    over_limit = getattr(request, "limited", False) or services.questions_today(request.user) >= limit
    if request.method == "POST" and over_limit:
        form.add_error(None, f"Aaj ke {limit} sawaal ho gaye. Kal phir poochiye.")
    elif request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            delta = DURATION_DELTA.get(d["duration"])
            poll = Poll.objects.create(
                author=request.user, question=d["question"], topic=d["topic"], city=d["city"].strip().title(),
                lang=d["lang"], allow_comments=d["allow_comments"],
                ends_at=timezone.now() + delta if delta else None,
                image=shrink_image(d["image"]) if d.get("image") else "")
            Option.objects.bulk_create(
                [Option(poll=poll, text=t, order=i) for i, t in enumerate(d["options"])])
        return redirect(poll)
    return render(request, "polls/ask.html", {
        "form": form, "cities": CITIES, "left_today": max(0, limit - services.questions_today(request.user)),
    })


def daily(request):
    poll = services.current_daily()
    ctx = {"poll": poll, "next_live": services.daily_go_live(services.next_daily_date())}
    if poll:
        services.decorate_polls([poll], request.user)
        if request.user.is_authenticated:
            ctx["insight"] = services.daily_insight(poll, request.user)
    ctx["vapid_public_key"] = settings.VAPID_PUBLIC_KEY
    return render(request, "polls/daily.html", ctx)


def og_image(request, pk):
    poll = get_object_or_404(Poll.objects.visible().prefetch_related("options"), pk=pk)
    rows, total = services.results(poll)
    # Re-render when the vote total changes noticeably; cache for 10 minutes.
    key = f"og:{poll.pk}:{total // 25}"
    png = cache.get(key)
    if png is None:
        png = render_og_image(poll, rows, total)
        cache.set(key, png, 600)
    resp = HttpResponse(png, content_type="image/png")
    resp["Cache-Control"] = "public, max-age=600"
    return resp


def story_image(request, pk):
    """1080x1920 image for Instagram / WhatsApp status."""
    poll = get_object_or_404(Poll.objects.visible().select_related("topic").prefetch_related("options"), pk=pk)
    rows, total = services.results(poll)
    key = f"story:{poll.pk}:{total // 25}"
    png = cache.get(key)
    if png is None:
        png = render_story_image(poll, rows, total)
        cache.set(key, png, 600)
    resp = HttpResponse(png, content_type="image/png")
    resp["Cache-Control"] = "public, max-age=600"
    resp["Content-Disposition"] = f'inline; filename="raay-{poll.pk}.png"'
    return resp


def legal(request, page):
    return render(request, f"pages/{page}.html", {"officer": settings.GRIEVANCE_OFFICER})
