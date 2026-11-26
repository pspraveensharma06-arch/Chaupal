from django.contrib import admin

from .models import Chai, HaathVote, Message, Room


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "city", "mudda", "last_active")
    list_filter = ("kind",)
    search_fields = ("name", "city", "mudda")
    raw_id_fields = ("poll", "mudda_poll", "topic")
    fields = ("name", "slug", "kind", "city", "topic", "poll", "mudda", "mudda_poll")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("__str__", "room", "author", "kind", "chai_count", "status", "created_at")
    list_filter = ("kind", "status")
    search_fields = ("text", "author__username")
    raw_id_fields = ("room", "author")
    actions = ["hide", "unhide"]

    @admin.action(description="Chhupao (hide)")
    def hide(self, request, qs):
        qs.update(status=Message.HIDDEN)

    @admin.action(description="Wapas dikhao")
    def unhide(self, request, qs):
        qs.update(status=Message.ACTIVE)


admin.site.register(HaathVote)
admin.site.register(Chai)
