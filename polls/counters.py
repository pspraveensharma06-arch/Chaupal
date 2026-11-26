"""Vote counters.

redis backend: each vote does an atomic INCR on `vc:<option_id>` (a delta). Celery folds the
deltas into Option.vote_count every minute, so a viral poll never hammers one Postgres row.
Displayed count = Option.vote_count + pending delta.

db backend (local dev without Redis): updates Option.vote_count directly with F().
"""
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import F


def _key(option_id):
    return f"vc:{option_id}"


def use_redis():
    return settings.VOTE_COUNTER_BACKEND == "redis"


def incr(option_id, delta):
    from .models import Option

    if not use_redis():
        Option.objects.filter(pk=option_id).update(vote_count=F("vote_count") + delta)
        return

    def _do():
        cache.add(_key(option_id), 0, timeout=None)
        cache.incr(_key(option_id), delta)

    transaction.on_commit(_do)


def pending(option_ids):
    if not use_redis() or not option_ids:
        return {}
    raw = cache.get_many([_key(i) for i in option_ids])
    return {int(k.split(":")[1]): int(v) for k, v in raw.items()}


def counts_for(options):
    """{option_id: count} including deltas not yet synced."""
    deltas = pending([o.id for o in options])
    return {o.id: max(0, o.vote_count + deltas.get(o.id, 0)) for o in options}


def flush(option_ids):
    """Move pending deltas into the database. Safe against concurrent INCRs:
    we only subtract what we wrote."""
    from .models import Option

    moved = 0
    for oid, delta in pending(option_ids).items():
        if not delta:
            continue
        Option.objects.filter(pk=oid).update(vote_count=F("vote_count") + delta)
        cache.decr(_key(oid), delta)
        moved += 1
    return moved
