from django.contrib import admin

from .models import Comment


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("text", "author", "poll", "likes", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("text", "author__username")
    raw_id_fields = ("poll", "author", "parent")
    actions = ["hide", "unhide"]

    @admin.action(description="Chhupao (hide)")
    def hide(self, request, qs):
        qs.update(status=Comment.HIDDEN)

    @admin.action(description="Wapas dikhao")
    def unhide(self, request, qs):
        qs.update(status=Comment.ACTIVE)
