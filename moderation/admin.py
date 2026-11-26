from django.contrib import admin, messages
from django.db.models import Count
from django.utils.html import format_html

from .models import Report, SiteConfig


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("target_preview", "kind", "reason", "reporter", "open_count", "resolved", "created_at")
    list_filter = ("resolved", "reason", "content_type")
    actions = ["keep_content", "remove_content", "remove_and_ban"]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("content_type", "reporter")

    @admin.display(description="Content")
    def target_preview(self, obj):
        t = obj.target
        if t is None:
            return "(deleted)"
        text = getattr(t, "question", None) or getattr(t, "text", "")
        status = getattr(t, "status", "")
        return format_html("{} <small style='color:#999'>[{}]</small>", str(text)[:80], status)

    @admin.display(description="Type")
    def kind(self, obj):
        return obj.content_type.model

    @admin.display(description="Open reports")
    def open_count(self, obj):
        return Report.objects.filter(content_type=obj.content_type, object_id=obj.object_id, resolved=False).count()

    def _targets(self, qs):
        return [r.target for r in qs if r.target is not None]

    def _resolve(self, qs):
        for r in qs:
            Report.objects.filter(content_type=r.content_type, object_id=r.object_id).update(resolved=True)

    @admin.action(description="Theek hai: content wapas dikhao, reports band")
    def keep_content(self, request, qs):
        for t in self._targets(qs):
            type(t).objects.filter(pk=t.pk).update(status="active")
        self._resolve(qs)
        self.message_user(request, "Content restore kiya gaya.")

    @admin.action(description="Hatao: content chhupao, reports band")
    def remove_content(self, request, qs):
        for t in self._targets(qs):
            type(t).objects.filter(pk=t.pk).update(status="hidden")
        self._resolve(qs)
        self.message_user(request, "Content hata diya gaya.", messages.WARNING)

    @admin.action(description="Hatao + author ko ban karo")
    def remove_and_ban(self, request, qs):
        banned = 0
        for t in self._targets(qs):
            type(t).objects.filter(pk=t.pk).update(status="hidden")
            author = t.author
            if not author.is_superuser and author.is_active:
                author.is_active = False
                author.save(update_fields=["is_active"])
                banned += 1
        self._resolve(qs)
        self.message_user(request, f"Content hataya, {banned} user ban.", messages.WARNING)


@admin.register(SiteConfig)
class SiteConfigAdmin(admin.ModelAdmin):
    list_display = ("__str__", "election_polls_disabled")

    def has_add_permission(self, request):
        return not SiteConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
