from polls.models import Vote

from .models import Comment
from .reactions import summarize


def thread_for(poll, user):
    """Top-level comments (most reacted first) each with .children (oldest first), emoji
    reactions, and .stance: which option the commenter voted for (Paksh-Vipaksh badge)."""
    comments = list(
        Comment.objects.filter(poll=poll, status=Comment.ACTIVE).select_related("author", "reply_to__author")
    )
    summarize(comments, "comment", user)

    options = {o.id: (i, o.text) for i, o in enumerate(poll.options.all())}
    stances = dict(
        Vote.objects.filter(poll=poll, user__in={c.author_id for c in comments}).values_list("user_id", "option_id")
    )

    by_id = {c.id: c for c in comments}
    roots = []
    for c in comments:
        c.children = []
        opt = options.get(stances.get(c.author_id))
        c.stance = {"n": opt[0], "text": opt[1], "option_id": stances[c.author_id]} if opt else None
    for c in comments:
        if c.parent_id and c.parent_id in by_id:
            by_id[c.parent_id].children.append(c)
        elif not c.parent_id:
            roots.append(c)
    roots.sort(key=lambda c: (-c.likes, c.created_at))
    return roots


def stance_counts(roots, poll):
    """[(n, text, option_id, count)] of top-level comments per side, for the filter tabs."""
    counts = {}
    for c in roots:
        if c.stance:
            counts[c.stance["option_id"]] = counts.get(c.stance["option_id"], 0) + 1
    return [(i, o.text, o.id, counts.get(o.id, 0)) for i, o in enumerate(poll.options.all())]
