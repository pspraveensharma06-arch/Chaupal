from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Count, Q
from django.urls import reverse

from accounts.models import LANGUAGES


class Topic(models.Model):
    name = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=40, unique=True)
    is_election = models.BooleanField(
        default=False, help_text="Rajneeti/election topic: band ho sakta hai jab election switch on ho.")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("topic", args=[self.slug])


class PollQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(status=Poll.ACTIVE)

    def feed(self):
        return (
            self.visible()
            .select_related("author", "topic")
            .prefetch_related("options")
            .annotate(comment_count=Count("comments", filter=Q(comments__status="active"), distinct=True))
            .order_by("-created_at")
        )


class Poll(models.Model):
    ACTIVE, HIDDEN, SCHEDULED = "active", "hidden", "scheduled"
    STATUS = [(ACTIVE, "Active"), (HIDDEN, "Hidden"), (SCHEDULED, "Scheduled (Aaj Ka Sawaal)")]

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="polls")
    question = models.CharField(max_length=150)
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, related_name="polls")
    city = models.CharField(max_length=60, blank=True)
    lang = models.CharField(max_length=10, choices=LANGUAGES, default="hinglish")
    status = models.CharField(max_length=10, choices=STATUS, default=ACTIVE, db_index=True)
    is_pinned = models.BooleanField(default=False)
    is_daily = models.BooleanField(default=False)
    daily_date = models.DateField(null=True, blank=True, unique=True,
                                  help_text="Is din raat 8 baje (IST) Aaj Ka Sawaal live hoga.")
    image = models.ImageField(upload_to="polls/%Y/%m/", blank=True)
    ends_at = models.DateTimeField(null=True, blank=True, help_text="Khaali = hamesha khula")
    allow_comments = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = PollQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "-created_at"]), models.Index(fields=["city"])]

    def __str__(self):
        return self.question

    def get_absolute_url(self):
        return reverse("poll_detail", args=[self.pk])

    @property
    def is_closed(self):
        from django.utils import timezone

        return bool(self.ends_at and self.ends_at <= timezone.now())


class SavedPoll(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_polls")
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE, related_name="saves")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "poll"], name="save_once")]


class Option(models.Model):
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE, related_name="options")
    text = models.CharField(max_length=80)
    order = models.PositiveSmallIntegerField(default=0)
    # Persisted count. With Redis, live deltas sit in Redis and Celery folds them in every minute.
    vote_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.text


class Vote(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="votes")
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE, related_name="votes")
    option = models.ForeignKey(Option, on_delete=models.CASCADE, related_name="votes")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "poll"], name="one_vote_per_user_per_poll")]


class Translation(models.Model):
    """Cached machine translation/transliteration of any text field (phase 2)."""

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    obj = GenericForeignKey("content_type", "object_id")
    field = models.CharField(max_length=30)
    lang = models.CharField(max_length=10, choices=LANGUAGES)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["content_type", "object_id", "field", "lang"], name="unique_translation")
        ]
