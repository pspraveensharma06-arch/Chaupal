from django.conf import settings
from django.db import models
from django.urls import reverse


class Room(models.Model):
    """A chaupal: a city's adda, a famous place / mohalla / gaon inside a city,
    a topic's adda, or one question's baithak."""

    CITY, PLACE, TOPIC, POLL = "city", "place", "topic", "poll"
    KINDS = [(CITY, "Shehar ki chaupal"), (PLACE, "Jagah ki chaupal"), (TOPIC, "Topic ki chaupal"),
             (POLL, "Sawaal ki baithak")]

    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, choices=KINDS)
    city = models.CharField(max_length=60, blank=True, db_index=True)
    place = models.CharField("Jagah", max_length=60, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+", help_text="Kisi user ne jodi ho to")
    topic = models.ForeignKey("polls.Topic", null=True, blank=True, on_delete=models.CASCADE, related_name="rooms")
    poll = models.OneToOneField("polls.Poll", null=True, blank=True, on_delete=models.CASCADE, related_name="room")
    mudda = models.CharField("Aaj ka mudda", max_length=200, blank=True,
                             help_text="Upar pinned rehta hai. Khaali ho to Aaj Ka Sawaal dikhega.")
    mudda_poll = models.ForeignKey("polls.Poll", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    last_active = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-last_active"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("chaupal_room", args=[self.slug])

    @property
    def emoji(self):
        return {"city": "☕", "place": "📍", "topic": "🗣️", "poll": "🔥"}[self.kind]


class Member(models.Model):
    """User ne is chaupal ko 'joda' hai: shows up in 'Meri chaupalein'."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chaupal_memberships")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="members")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-joined_at"]
        constraints = [models.UniqueConstraint(fields=["user", "room"], name="join_room_once")]


class Message(models.Model):
    TEXT, VOICE, HAATH = "text", "voice", "haath"
    ACTIVE, HIDDEN = "active", "hidden"

    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chaupal_messages")
    kind = models.CharField(max_length=10, choices=[(TEXT, "Text"), (VOICE, "Voice"), (HAATH, "Haath uthao")],
                            default=TEXT)
    text = models.CharField(max_length=300, blank=True)
    voice = models.FileField(upload_to="chaupal/voice/%Y/%m/", blank=True)
    voice_seconds = models.PositiveSmallIntegerField(default=0)
    options = models.JSONField(default=list, blank=True)  # haath uthao: ["Haan", "Nahi"]
    chai_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=[(ACTIVE, "Active"), (HIDDEN, "Hidden")], default=ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["room", "status", "created_at"])]

    def __str__(self):
        return self.text[:60] or f"[{self.kind}]"


class HaathVote(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="haath_votes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    choice = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["message", "user"], name="one_haath_per_user")]


class Chai(models.Model):
    """'Chai pila do' — appreciation for a good point. One per person per message."""

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="chais")
    giver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chai_given")
    receiver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chai_received")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["message", "giver"], name="one_chai_per_message")]
