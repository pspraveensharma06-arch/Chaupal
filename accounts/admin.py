from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin

from .models import Follow, PushSubscription, Reward, User


@admin.register(User)
class RaayUserAdmin(UserAdmin):
    list_display = ("username", "display_name", "phone", "email", "city", "age_group", "streak", "is_active")
    list_filter = ("is_active", "is_staff", "age_group", "lang")
    search_fields = ("username", "first_name", "last_name", "phone", "email", "city")
    actions = ["ban_users", "unban_users"]
    fieldsets = UserAdmin.fieldsets + (
        ("Raay", {"fields": ("phone", "photo", "city", "age_group", "lang", "streak", "longest_streak", "last_daily_vote")}),
    )

    @admin.action(description="Ban karo (account band, login nahi hoga)")
    def ban_users(self, request, queryset):
        n = queryset.exclude(is_superuser=True).update(is_active=False)
        self.message_user(request, f"{n} user ban kiye gaye.", messages.WARNING)

    @admin.action(description="Ban hatao")
    def unban_users(self, request, queryset):
        n = queryset.update(is_active=True)
        self.message_user(request, f"{n} user wapas active.")


@admin.register(Reward)
class RewardAdmin(admin.ModelAdmin):
    list_display = ("day", "rank", "user", "poll", "votes", "points")
    list_filter = ("day", "rank")
    raw_id_fields = ("user", "poll")


admin.site.register(Follow)
admin.site.register(PushSubscription)
