from django import forms

from .models import MAX_THRESHOLD, MIN_THRESHOLD, NotificationSettings

THRESHOLD_ERROR = f"Please enter a whole number from {MIN_THRESHOLD} to {MAX_THRESHOLD}."


class NotificationSettingsForm(forms.ModelForm):
    """The seller's low stock alert settings (Figma "Notification settings")."""

    low_stock_threshold = forms.IntegerField(
        min_value=MIN_THRESHOLD, max_value=MAX_THRESHOLD,
        error_messages={key: THRESHOLD_ERROR for key in ("required", "invalid", "min_value", "max_value")},
    )

    class Meta:
        model = NotificationSettings
        fields = ["low_stock_enabled", "by_email", "in_app", "low_stock_threshold"]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("low_stock_enabled") and not (cleaned.get("by_email") or cleaned.get("in_app")):
            self.add_error("in_app", "Choose email, in-app or both, or turn low stock alerts off.")
        return cleaned
