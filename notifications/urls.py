from django.urls import path

from . import views

urlpatterns = [
    path("seller/notifications/", views.notification_settings, name="notification_settings"),
    path("notifications/<int:pk>/", views.open_notification, name="notification_open"),
    path("notifications/read-all/", views.mark_all_read, name="notifications_read_all"),
]
