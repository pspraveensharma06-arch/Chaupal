"""Chitthi: in-app notifications in chaupal style.

send() never raises into the caller's flow; grouped kinds (votes, reactions) fold into
one unread chitthi: "Ramesh aur 11 log ne aapke sawaal pe raay di".
"""
import logging
from datetime import timedelta

from django.utils import timezone

from .models import Chitthi

log = logging.getLogger(__name__)
MILESTONES = (10, 50, 100, 500, 1000, 5000)


def name(u):
    return (u.first_name or u.display_name) if u else "Koi"


def _line(actor, count, rest):
    if count > 1:
        return f"{name(actor)} aur {count - 1} log ne {rest}"
    return f"{name(actor)} ne {rest}"


def send(user, kind, rest, *, actor=None, emoji="📮", url="/", snippet="", group_key="", is_audio=False,
         push=False, plain=False):
    """rest = text after the actor's name ("aapke sawaal pe raay di"). plain=True uses rest as-is."""
    if user is None or not user.is_active or (actor is not None and actor.pk == user.pk):
        return None
    try:
        if group_key:
            since = timezone.now() - timedelta(days=1)
            c = Chitthi.objects.filter(user=user, group_key=group_key, is_read=False, updated_at__gte=since).first()
            if c:
                c.count += 1
                c.actor = actor
                c.emoji = emoji
                c.text = rest if plain else _line(actor, c.count, rest)
                c.save(update_fields=["count", "actor", "emoji", "text", "updated_at"])
                return c
        c = Chitthi.objects.create(
            user=user, actor=actor, kind=kind, emoji=emoji, url=url, snippet=snippet[:140], group_key=group_key,
            is_audio=is_audio, text=(rest if plain else _line(actor, 1, rest))[:240])
        if push:
            from .tasks import send_push

            send_push.delay(user.pk, f"{emoji} Chitthi aayi hai", c.text, url)
        return c
    except Exception:  # a notification must never break voting/commenting
        log.exception("chitthi failed")
        return None


# ---------- hooks called from the app ----------

def on_vote(poll, voter, total):
    send(poll.author, Chitthi.VOTE, "aapke sawaal pe raay di", actor=voter, emoji="🗳️",
         url=poll.get_absolute_url(), snippet=poll.question, group_key=f"vote:{poll.pk}")
    if total in MILESTONES:
        send(poll.author, Chitthi.MILESTONE, f"Badhai! Aapke sawaal pe {total} raay ho gayi 🎉", emoji="🎉",
             url=poll.get_absolute_url(), snippet=poll.question, plain=True, push=True)


def _comment_snippet(c):
    if c.audio:
        return f"🎙️ Awaaz ({c.audio_seconds}s)"
    if c.sticker_info:
        return f"{c.sticker_info['emoji']} {c.sticker_info['caption']}"
    return c.text


def on_comment(c):
    poll = c.poll
    url = f"{poll.get_absolute_url()}#c-{c.pk}"
    target = c.reply_to or c.parent
    if target is not None:
        rest = "🎙️ awaaz mein aapki baat ka jawab diya" if c.audio else "aapki baat ka jawab diya"
        send(target.author, Chitthi.REPLY, rest, actor=c.author, emoji="↩️", url=url,
             snippet=_comment_snippet(c), is_audio=bool(c.audio), push=True)
    if target is None or target.author_id != poll.author_id:
        send(poll.author, Chitthi.COMMENT, "aapke sawaal pe charcha ki", actor=c.author, emoji="💬", url=url,
             snippet=_comment_snippet(c), is_audio=bool(c.audio))


def on_reaction(obj, field, actor, emoji):
    if field == "poll":
        send(obj.author, Chitthi.REACTION, f"aapke sawaal pe {emoji} react kiya", actor=actor, emoji=emoji,
             url=obj.get_absolute_url(), snippet=obj.question, group_key=f"rx:poll:{obj.pk}")
    else:
        send(obj.author, Chitthi.REACTION, f"aapki baat pe {emoji} react kiya", actor=actor, emoji=emoji,
             url=f"{obj.poll.get_absolute_url()}#c-{obj.pk}", snippet=obj.text or "",
             group_key=f"rx:comment:{obj.pk}")


def on_chai(message, giver):
    send(message.author, Chitthi.CHAI, "aapko ☕ chai pilayi", actor=giver, emoji="☕",
         url=f"{message.room.get_absolute_url()}#m-{message.pk}", snippet=message.text,
         group_key=f"chai:{message.pk}")


def on_follow(follower, person):
    send(person, Chitthi.FOLLOW, "ab aapko follow karte hain", actor=follower, emoji="🤝",
         url=f"/u/{follower.username}/")


def on_reward(reward):
    send(reward.user, Chitthi.REWARD,
         f"{reward.medal} Aapka sawaal {reward.day:%d %b} ko #{reward.rank} trending raha! +{reward.points} points",
         emoji=reward.medal, url=reward.poll.get_absolute_url(), snippet=reward.poll.question, plain=True, push=True)
