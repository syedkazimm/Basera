"""The bell in the seller header: unread count and the latest low stock alerts."""

from .models import Notification

BELL_SIZE = 5


def bell(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not getattr(user, "is_seller", False):
        return {}
    mine = Notification.objects.filter(user=user)
    return {
        "bell_unread": mine.filter(read_at__isnull=True).count(),
        "bell_items": list(mine[:BELL_SIZE]),
    }
