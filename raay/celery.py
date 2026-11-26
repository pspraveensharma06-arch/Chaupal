import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "raay.settings")

app = Celery("raay")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    # Redis vote counters -> PostgreSQL
    "sync-vote-counts": {"task": "polls.tasks.sync_vote_counts", "schedule": 60.0},
    # Aaj Ka Sawaal goes live at 8 PM IST (CELERY_TIMEZONE is Asia/Kolkata)
    "publish-daily-poll": {"task": "polls.tasks.publish_daily_poll", "schedule": crontab(hour=20, minute=0)},
    # Trending inaam: top 3 questions of the day get points
    "award-trending": {"task": "accounts.tasks.award_trending_rewards", "schedule": crontab(hour=23, minute=55)},
    # Nightly safety net: recompute counts from the Vote table
    "reconcile-vote-counts": {"task": "polls.tasks.reconcile_vote_counts", "schedule": crontab(hour=4, minute=0)},
}
