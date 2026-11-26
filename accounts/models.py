from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

AGE_GROUPS = [
    ("13-17", "13-17"),
    ("18-24", "18-24"),
    ("25-34", "25-34"),
    ("35-44", "35-44"),
    ("45-59", "45-59"),
    ("60+", "60+"),
]

# Display/content languages. "hinglish" = Hindi in Latin script (default).
LANGUAGES = [
    ("hinglish", "Hinglish"),
    ("hi", "हिन्दी"),
    ("en", "English"),
    ("ta", "தமிழ்"),
    ("te", "తెలుగు"),
    ("bn", "বাংলা"),
    ("mr", "मराठी"),
]

AREAS = [
    ("gaon", "🌾 Gaon"),
    ("kasba", "🏘️ Kasba / chhota shehar"),
    ("shehar", "🏙️ Shehar"),
    ("metro", "🌆 Metro"),
]
RURAL = ("gaon", "kasba")
URBAN = ("shehar", "metro")

# Shared account behind the "Demo login" button (settings.DEMO_LOGIN)
DEMO_USER = {"username": "demo", "first_name": "Demo", "last_name": "User",
             "city": "Lucknow", "area": "shehar", "age_group": "25-34"}

CITIES = [
    "Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune", "Ahmedabad",
    "Jaipur", "Lucknow", "Patna", "Indore", "Bhopal", "Chandigarh", "Kochi", "Nagpur",
    "Surat", "Kanpur", "Varanasi", "Guwahati", "Bhubaneswar", "Dehradun", "Ranchi", "Raipur",
]


def today_ist():
    return timezone.localdate()  # TIME_ZONE is Asia/Kolkata


class User(AbstractUser):
    phone = models.CharField(max_length=16, unique=True, null=True, blank=True)
    photo = models.ImageField(upload_to="avatars/", blank=True)
    city = models.CharField(max_length=60, blank=True)
    area = models.CharField("Gaon ya shehar", max_length=10, choices=AREAS, blank=True)
    age_group = models.CharField(max_length=8, choices=AGE_GROUPS, blank=True)
    lang = models.CharField(max_length=10, choices=LANGUAGES, default="hinglish")
    streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_daily_vote = models.DateField(null=True, blank=True)

    @property
    def display_name(self):
        return self.get_full_name() or self.first_name or self.username

    @property
    def initials(self):
        parts = self.display_name.split()
        return "".join(p[0] for p in parts[:2]).upper() or "R"

    @property
    def is_onboarded(self):
        return bool(self.first_name and self.city and self.age_group)

    @property
    def current_streak(self):
        """Streak counts only if the last Aaj Ka Sawaal vote was today or yesterday."""
        if not self.last_daily_vote:
            return 0
        if today_ist() - self.last_daily_vote > timedelta(days=1):
            return 0
        return self.streak


class Follow(models.Model):
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name="following_set")
    following = models.ForeignKey(User, on_delete=models.CASCADE, related_name="follower_set")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["follower", "following"], name="unique_follow"),
            models.CheckConstraint(condition=~models.Q(follower=models.F("following")), name="no_self_follow"),
        ]


class Reward(models.Model):
    """Trending inaam: the top 3 trending questions of each day earn their authors points."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="rewards")
    poll = models.ForeignKey("polls.Poll", on_delete=models.CASCADE, related_name="rewards")
    day = models.DateField()
    rank = models.PositiveSmallIntegerField()
    votes = models.PositiveIntegerField(help_text="Us din mili raay")
    points = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-day", "rank"]
        constraints = [models.UniqueConstraint(fields=["day", "rank"], name="one_reward_per_rank_per_day")]

    def __str__(self):
        return f"#{self.rank} {self.day}: {self.poll}"

    @property
    def medal(self):
        return {1: "🥇", 2: "🥈", 3: "🥉"}.get(self.rank, "🏆")


class Chitthi(models.Model):
    """In-app notification ("Chitthi aayi hai"). Repeated events on the same thing
    (votes, reactions) are folded into one unread chitthi with a count."""

    VOTE, COMMENT, REPLY, REACTION, CHAI, FOLLOW, REWARD, MILESTONE = (
        "vote", "comment", "reply", "reaction", "chai", "follow", "reward", "milestone")
    KINDS = [(VOTE, "Raay"), (COMMENT, "Charcha"), (REPLY, "Jawab"), (REACTION, "Reaction"),
             (CHAI, "Chai"), (FOLLOW, "Follow"), (REWARD, "Inaam"), (MILESTONE, "Milestone")]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chitthiyan")
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10, choices=KINDS)
    emoji = models.CharField(max_length=8, default="📮")
    text = models.CharField(max_length=240)
    snippet = models.CharField(max_length=140, blank=True)
    url = models.CharField(max_length=200, default="/")
    group_key = models.CharField(max_length=60, blank=True, db_index=True)
    count = models.PositiveIntegerField(default=1)
    is_audio = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name_plural = "Chitthiyan"

    def __str__(self):
        return f"{self.user}: {self.text}"


class PushSubscription(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=500, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
