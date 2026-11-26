import json
import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db.models import Count
from django.utils import timezone

from . import counters, services
from .models import Option, Poll, Translation

log = logging.getLogger(__name__)


@shared_task
def sync_vote_counts():
    """Fold Redis vote deltas into Option.vote_count (runs every minute)."""
    if not counters.use_redis():
        return 0
    since = timezone.now() - timedelta(minutes=15)
    poll_ids = Poll.objects.filter(votes__updated_at__gte=since).values_list("id", flat=True).distinct()
    option_ids = list(Option.objects.filter(poll_id__in=poll_ids).values_list("id", flat=True))
    return counters.flush(option_ids)


@shared_task
def reconcile_vote_counts():
    """Nightly: set vote_count from the Vote table, minus deltas still waiting in Redis."""
    fixed = 0
    opts = list(Option.objects.annotate(real=Count("votes")))
    deltas = counters.pending([o.id for o in opts])
    for o in opts:
        target = max(0, o.real - deltas.get(o.id, 0))
        if o.vote_count != target:
            Option.objects.filter(pk=o.pk).update(vote_count=target)
            fixed += 1
    return fixed


@shared_task
def publish_daily_poll():
    """8 PM IST: make today's Aaj Ka Sawaal live and remind subscribers."""
    published = services.publish_due_daily()
    for poll in published:
        send_daily_reminder.delay(poll.id)
    return [p.id for p in published]


@shared_task
def send_daily_reminder(poll_id):
    if not settings.VAPID_PRIVATE_KEY:
        log.info("VAPID keys not set; skipping web push")
        return 0
    from pywebpush import WebPushException, webpush

    from accounts.models import PushSubscription

    poll = Poll.objects.get(pk=poll_id)
    payload = json.dumps({
        "title": "Aaj Ka Sawaal live hai",
        "body": poll.question,
        "url": f"{settings.SITE_URL}/aaj/",
    })
    sent = 0
    for sub in PushSubscription.objects.all().iterator():
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": f"mailto:{settings.VAPID_CLAIM_EMAIL}"},
            )
            sent += 1
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):
                sub.delete()  # subscription expired
            else:
                log.warning("web push failed: %s", e)
    return sent


@shared_task
def translate_object(ct_id, object_id, field, target_lang):
    """Phase 2: translate/transliterate one field via Bhashini and cache it."""
    from .bhashini import BhashiniError, convert

    ct = ContentType.objects.get_for_id(ct_id)
    obj = ct.get_object_for_this_type(pk=object_id)
    if Translation.objects.filter(content_type=ct, object_id=object_id, field=field, lang=target_lang).exists():
        return
    try:
        text = convert(getattr(obj, field), obj.lang, target_lang)
    except BhashiniError as e:
        log.warning("bhashini failed: %s", e)
        return
    if text:
        Translation.objects.get_or_create(content_type=ct, object_id=object_id, field=field, lang=target_lang,
                                          defaults={"text": text})
