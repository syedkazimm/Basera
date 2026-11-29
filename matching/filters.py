"""US-11: filter and sort the ranked shortlist.

The query string (?purpose=&setting=&max_price=&sort=) says what to show. It works
on the list services.rank() has already scored, so a filter never changes a
plant's score or its rank; it only chooses which matches are listed, and in what
order.
"""

from decimal import Decimal
from urllib.parse import urlencode

from django import forms

from catalog.models import PlantSpecies
from growprofiles import choices

from . import vocabulary

SORTS = [("score", "Best match"), ("price_asc", "Price: low to high"), ("price_desc", "Price: high to low")]
SORT_SENTENCES = {
    "score": "Ranked from best fit to weakest fit.",
    "price_asc": "Sorted by price, low to high.",
    "price_desc": "Sorted by price, high to low.",
}
PURPOSE_CHOICES = [(code, label) for code, label, _ in choices.PURPOSES]
SETTING_CHOICES = [(code, label) for code, label, _ in choices.SPACE_TYPES]
FIELDS = ("purpose", "setting", "max_price")  # the ones that remove plants from the list


class MatchFilterForm(forms.Form):
    purpose = forms.ChoiceField(label="Purpose", required=False, choices=[("", "Any purpose"), *PURPOSE_CHOICES])
    setting = forms.ChoiceField(label="Indoor or outdoor", required=False,
                                choices=[("", "Either"), *SETTING_CHOICES])
    max_price = forms.DecimalField(
        label="Maximum price (Rs)", required=False, min_value=Decimal("1"), max_digits=10, decimal_places=2,
        error_messages={"invalid": "Enter a price as a number, such as 900.",
                        "min_value": "Enter a price of Rs 1 or more."},
        widget=forms.TextInput(attrs={"inputmode": "decimal", "placeholder": "No limit", "autocomplete": "off"}),
    )
    sort = forms.ChoiceField(label="Sort by", required=False, choices=SORTS)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "bt-input"


class Selection:
    """What the address asks for. A value that isn't valid is ignored (and says why)."""

    def __init__(self, params):
        self.form = MatchFilterForm(params)
        self.form.is_valid()  # cleaned_data keeps every field that passed
        self.values = {name: value for name, value in self.form.cleaned_data.items() if value not in ("", None)}
        if self.values.get("sort") == "score":
            del self.values["sort"]  # the default, so it stays out of the address
        for name in self.form.errors:
            if name in self.form.fields:
                self.form.fields[name].widget.attrs["aria-invalid"] = "true"

    @property
    def sort(self):
        return self.values.get("sort", "score")

    @property
    def sentence(self):
        return SORT_SENTENCES[self.sort]

    @property
    def filtered(self):
        return any(name in self.values for name in FIELDS)

    @property
    def changed(self):
        """Filtered or re-sorted: the whole result is listed, not only the top five."""
        return bool(self.values)

    def apply(self, matches):
        """The matches that pass every filter, in the chosen order."""
        purpose = self.values.get("purpose")
        setting = self.values.get("setting")
        max_price = self.values.get("max_price")
        kept = [
            m for m in matches
            if (not purpose or purpose in vocabulary.purposes(m.species))
            and (not setting or m.species.setting in (setting, PlantSpecies.Setting.BOTH))
            and (max_price is None or m.species.price <= max_price)
        ]
        # Python's sort keeps the score order among plants with the same price.
        if self.sort != "score":
            kept.sort(key=lambda m: m.species.price, reverse=self.sort == "price_desc")
        return kept

    def query(self, without=None):
        """The query string for the current choices, optionally dropping one."""
        kept = {name: self._text(value) for name, value in self.values.items() if name != without}
        return "?" + urlencode(kept) if kept else ""

    def chips(self):
        """One removable chip for each active filter."""
        labels = {
            "purpose": lambda v: choices.label_for(choices.PURPOSES, v),
            "setting": lambda v: choices.label_for(choices.SPACE_TYPES, v),
            "max_price": lambda v: f"Up to Rs {self._text(v)}",
        }
        return [{"label": labels[name](self.values[name]), "query": self.query(without=name)}
                for name in FIELDS if name in self.values]

    @staticmethod
    def _text(value):
        if isinstance(value, Decimal):
            return f"{value:f}".removesuffix(".00")
        return value
