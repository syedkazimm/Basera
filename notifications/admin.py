from django.contrib import admin

from .models import Notification, NotificationSettings


@admin.register(NotificationSettings)
class NotificationSettingsAdmin(admin.ModelAdmin):
    list_display = ("user", "low_stock_enabled", "by_email", "in_app", "low_stock_threshold", "updated_at")
    list_select_related = ("user",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "species_name", "stock_qty", "threshold", "created_at", "read_at")
    list_filter = ("kind",)
    list_select_related = ("user",)
