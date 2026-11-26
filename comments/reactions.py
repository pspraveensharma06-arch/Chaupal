from collections import Counter, defaultdict

from django.db import IntegrityError, transaction
from django.db.models import Count, F

from .models import REACTIONS, Comment, Reaction


def summarize(targets, field, user):
    """Attach .rx [{key, emoji, label, count}] (most used first), .reaction_total
    and .my_reaction to each Poll (field="poll") or Comment (field="comment")."""
    ids = [t.id for t in targets]
    if not ids:
        return targets
    counts = defaultdict(Counter)
    rows = Reaction.objects.filter(**{f"{field}__in": ids}).values(f"{field}_id", "kind").annotate(n=Count("id"))
    for row in rows:
        counts[row[f"{field}_id"]][row["kind"]] = row["n"]
    mine = {}
    if user.is_authenticated:
        mine = dict(Reaction.objects.filter(user=user, **{f"{field}__in": ids}).values_list(f"{field}_id", "kind"))
    for t in targets:
        c = counts.get(t.id, Counter())
        t.rx = sorted(
            ({"key": k, "emoji": e, "label": label, "count": c[k]} for k, e, label in REACTIONS if c[k]),
            key=lambda r: -r["count"],
        )
        t.reaction_total = sum(c.values())
        t.my_reaction = mine.get(t.id)
    return targets


def toggle(user, target, field, kind):
    """Same emoji again removes it; a different emoji switches."""
    delta = 0
    with transaction.atomic():
        existing = Reaction.objects.select_for_update().filter(user=user, **{field: target}).first()
        if existing and existing.kind == kind:
            existing.delete()
            delta = -1
        elif existing:
            existing.kind = kind
            existing.save(update_fields=["kind"])
        else:
            try:
                with transaction.atomic():
                    Reaction.objects.create(user=user, kind=kind, **{field: target})
                delta = 1
            except IntegrityError:
                pass
        if field == "comment" and delta:
            Comment.objects.filter(pk=target.pk).update(likes=F("likes") + delta)
    if delta == 1:
        from accounts.chitthi import on_reaction

        on_reaction(target, field, user, next(e for k, e, _ in REACTIONS if k == kind))
