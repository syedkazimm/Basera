"""Intentionally empty.

An early US-13 branch seeded regions here. On the team's code the regions come
from `manage.py seed_catalog` (catalog/seed_data.py) instead, so this migration
does nothing. It is kept so databases that already applied it stay consistent.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_listing_choices_price_gt_0"),
    ]

    operations = []
