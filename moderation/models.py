from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

REASONS = [
    ("abuse", "Gaali / apshabd"),
    ("hate", "Nafrat failane wala"),
    ("fake", "Jhoothi khabar"),
    ("spam", "Spam"),
    ("other", "Kuch aur"),
]


class Report(models.Model):
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports")
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("content_type", "object_id")
    reason = models.CharField(max_length=10, choices=REASONS, default="other")
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["reporter", "content_type", "object_id"], name="one_report_per_user")
        ]

    def __str__(self):
        return f"{self.get_reason_display()}: {self.target}"


class SiteConfig(models.Model):
    """Singleton for admin switches."""

    election_polls_disabled = models.BooleanField(
        "Election period: Rajneeti mein naye sawaal band",
        default=False,
    )

    class Meta:
        verbose_name = "Site settings"
        verbose_name_plural = "Site settings"

    def __str__(self):
        return "Site settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
