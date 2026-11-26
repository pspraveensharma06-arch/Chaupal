from celery import shared_task
from django.core.cache import cache

from .gamification import award_trending


@shared_task
def send_push(user_id, title, body, url):
    """Web push for important chitthiyan (replies, inaam), if the user subscribed."""
    import json
    import logging

    from django.conf import settings

    if not settings.VAPID_PRIVATE_KEY:
        return 0
    from pywebpush import WebPushException, webpush

    from .models import PushSubscription

    sent = 0
    for sub in PushSubscription.objects.filter(user_id=user_id):
        try:
            webpush(subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=json.dumps({"title": title, "body": body, "url": url}),
                    vapid_private_key=settings.VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": f"mailto:{settings.VAPID_CLAIM_EMAIL}"})
            sent += 1
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):
                sub.delete()
            else:
                logging.getLogger(__name__).warning("push failed: %s", e)
    return sent


@shared_task
def award_trending_rewards():
    """23:55 IST: give today's top 3 trending questions their points."""
    rewards = award_trending()
    for r in rewards:
        cache.delete(f"pts:{r.user_id}")
    cache.delete("sidebar")
    return [r.id for r in rewards]
