from django.contrib import admin, messages
from django.core.cache import cache

from . import services
from .models import Option, Poll, Topic, Translation, Vote


class OptionInline(admin.TabularInline):
    model = Option
    extra = 2
    max_num = 4
    fields = ("text", "order", "vote_count")
    readonly_fields = ("vote_count",)


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_election")
    list_editable = ("is_election",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Poll)
class PollAdmin(admin.ModelAdmin):
    list_display = ("question", "author", "topic", "city", "status", "is_pinned", "is_daily", "daily_date", "created_at")
    list_filter = ("status", "is_pinned", "is_daily", "topic", "lang")
    search_fields = ("question", "author__username", "author__first_name")
    raw_id_fields = ("author",)
    inlines = [OptionInline]
    actions = ["pin", "unpin", "hide", "unhide", "make_daily"]

    def save_model(self, request, obj, form, change):
        if not obj.author_id:
            obj.author = request.user
        super().save_model(request, obj, form, change)
        cache.delete("sidebar")

    @admin.action(description="Pin karo (feed mein sabse upar)")
    def pin(self, request, qs):
        qs.update(is_pinned=True)

    @admin.action(description="Unpin karo")
    def unpin(self, request, qs):
        qs.update(is_pinned=False)

    @admin.action(description="Chhupao (hide)")
    def hide(self, request, qs):
        qs.update(status=Poll.HIDDEN)

    @admin.action(description="Wapas dikhao (active)")
    def unhide(self, request, qs):
        qs.update(status=Poll.ACTIVE)

    @admin.action(description="Aaj Ka Sawaal banao (agle 8 PM IST pe live)")
    def make_daily(self, request, qs):
        if qs.count() != 1:
            self.message_user(request, "Sirf ek sawaal chunein.", messages.ERROR)
            return
        poll = qs.first()
        day = services.next_daily_date()
        if Poll.objects.filter(daily_date=day).exclude(pk=poll.pk).exists():
            self.message_user(request, f"{day} ke liye Aaj Ka Sawaal pehle se set hai.", messages.ERROR)
            return
        poll.is_daily, poll.daily_date, poll.status = True, day, Poll.SCHEDULED
        poll.save(update_fields=["is_daily", "daily_date", "status"])
        cache.delete("sidebar")
        self.message_user(request, f"'{poll}' {day} ko raat 8 baje live hoga.")


@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = ("poll", "user", "option", "created_at")
    raw_id_fields = ("poll", "user", "option")


admin.site.register(Translation)
