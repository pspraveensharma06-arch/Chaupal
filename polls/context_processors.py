from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone

from accounts.gamification import PRIZE_MIN_VOTES, PRIZES, award_time, level_for, points_for, trending_race, weekly_leaders
from accounts.models import Chitthi, Reward
from chaupal.services import city_chaupals
from comments.models import QUICK_REPLIES, REACTIONS, STICKERS
from moderation.models import REASONS

from . import services
from .models import Poll, Topic


def sidebar(request):
    """Right sidebar + nav data, cached for a minute."""
    data = cache.get("sidebar")
    if data is None:
        since = timezone.now() - timedelta(days=7)
        topics = list(
            Topic.objects.annotate(n=Count("polls", filter=Q(polls__status=Poll.ACTIVE, polls__created_at__gte=since)))
            .order_by("-n", "name")[:8]
        )
        daily = Poll.objects.visible().filter(is_daily=True).order_by("-daily_date").first()
        data = {
            "side_topics": topics,
            "side_daily": daily,
            "side_fights": services.close_fights(),
            "mood": services.mood_today(),
            "side_leaders": weekly_leaders(),
            "race": trending_race(),
            "race_ends": award_time(),
            "side_chaupals": city_chaupals(),
        }
        cache.set("sidebar", data, 60)
    ctx = {**data, "report_reasons": REASONS, "reaction_choices": REACTIONS,
           "stickers": STICKERS, "quick_replies": QUICK_REPLIES,
           "prizes": PRIZES, "prize_min_votes": PRIZE_MIN_VOTES}
    user = request.user
    if user.is_authenticated and not request.headers.get("HX-Request"):
        key = f"pts:{user.pk}"
        me = cache.get(key)
        if me is None:
            pts = points_for(user)
            me = {"points": pts, "level": level_for(pts)}
            cache.set(key, me, 60)
        ctx["me_game"] = me
        ctx["chitthi_unread"] = Chitthi.objects.filter(user=user, is_read=False).count()
        # Badhai banner for a prize won in the last two days
        ctx["my_new_reward"] = (Reward.objects.filter(user=user, day__gte=timezone.localdate() - timedelta(days=1))
                                .select_related("poll").first())
    return ctx
