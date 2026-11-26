from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.gamification import award_trending


class Command(BaseCommand):
    help = "Give Trending inaam for a day (default: yesterday). Celery Beat does this at 23:55 IST."

    def add_arguments(self, parser):
        parser.add_argument("--day", help="YYYY-MM-DD, 'today' or 'yesterday' (default)")

    def handle(self, *args, day=None, **opts):
        today = timezone.localdate()
        if day in (None, "yesterday"):
            d = today - timedelta(days=1)
        elif day == "today":
            d = today
        else:
            d = date.fromisoformat(day)
        rewards = award_trending(d)
        for r in rewards:
            self.stdout.write(f"{r.medal} #{r.rank} {r.user.display_name}: +{r.points} ({r.poll})")
        self.stdout.write(self.style.SUCCESS(f"{d}: {len(rewards)} naye inaam"))
