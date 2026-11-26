from django.conf import settings
from django.db import models

from accounts.models import LANGUAGES

# Desi reactions for polls and comments: (key, emoji, label)
REACTIONS = [
    ("sahi", "🎯", "Ekdum sahi"),
    ("wah", "👏", "Wah!"),
    ("haha", "😂", "Haha"),
    ("soch", "🤔", "Soch mein pad gaya"),
    ("gussa", "😤", "Gussa"),
    ("dil", "❤️", "Dil se"),
]
REACTION_MAP = {k: (e, label) for k, e, label in REACTIONS}

# Animated stickers for comments: (key, emoji, caption, animation)
STICKERS = [
    ("sahi_pakde", "💯", "Sahi pakde hain!", "pop"),
    ("chai", "☕", "Chai pe charcha?", "steam"),
    ("namaste", "🙏", "Haath jod ke vinti", "nod"),
    ("tadka", "🌶️", "Masaledaar baat!", "shake"),
    ("dimag", "🤯", "Dimag hil gaya", "shake"),
    ("taali", "👏", "Taaliyan!", "pop"),
    ("hasi", "🤣", "Hans hans ke bura haal", "wobble"),
    ("nazar", "🧿", "Nazar na lage", "spin"),
    ("pakka", "🤝", "Pakki baat", "nod"),
    ("bhai", "😎", "Bhai ne bol diya", "pop"),
    ("khet", "🌾", "Gaon ki awaaz", "sway"),
    ("chhakka", "🏏", "Chhakka!", "swing"),
]
STICKER_MAP = {k: {"emoji": e, "caption": c, "anim": a} for k, e, c, a in STICKERS}

QUICK_REPLIES = ["Bilkul sahi", "Main sehmat nahi", "Thoda aur samjhaiye", "Kya baat hai!", "Ye toh hona hi tha"]


class Comment(models.Model):
    ACTIVE, HIDDEN = "active", "hidden"

    poll = models.ForeignKey("polls.Poll", on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="replies")
    # the exact comment being answered (threads stay 2 levels deep, so parent is the top comment)
    reply_to = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    text = models.TextField(max_length=500, blank=True)
    audio = models.FileField(upload_to="comments/audio/%Y/%m/", blank=True)
    audio_seconds = models.PositiveSmallIntegerField(default=0)
    sticker = models.CharField(max_length=20, blank=True, choices=[(k, c) for k, _, c, _ in STICKERS])
    lang = models.CharField(max_length=10, choices=LANGUAGES, default="hinglish")
    # total reactions; used to rank comments
    likes = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=[(ACTIVE, "Active"), (HIDDEN, "Hidden")], default=ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["poll", "status", "created_at"])]

    def __str__(self):
        return self.text[:60] or f"[sticker: {self.sticker}]"

    @property
    def sticker_info(self):
        return STICKER_MAP.get(self.sticker)


class Reaction(models.Model):
    """One emoji reaction per user per poll or comment (tap another emoji to switch)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reactions")
    poll = models.ForeignKey("polls.Poll", null=True, blank=True, on_delete=models.CASCADE, related_name="reactions")
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.CASCADE, related_name="reactions")
    kind = models.CharField(max_length=10, choices=[(k, label) for k, _, label in REACTIONS])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "poll"], condition=models.Q(poll__isnull=False),
                                    name="one_reaction_per_poll"),
            models.UniqueConstraint(fields=["user", "comment"], condition=models.Q(comment__isnull=False),
                                    name="one_reaction_per_comment"),
            models.CheckConstraint(
                condition=(models.Q(poll__isnull=False, comment__isnull=True)
                           | models.Q(poll__isnull=True, comment__isnull=False)),
                name="reaction_has_one_target"),
        ]
