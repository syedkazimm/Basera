"""Turn a species' free-text needs into the codes a grow profile uses.

Species are stored with plain text ("Full sun", "Low", "Loam, Sandy"), because a
seller can type them. Matching compares codes, so the text is read here once.
Anything unrecognised reads as "unknown" and scores 0 for that criterion instead
of failing.

The species table has no "purposes" column, so what a plant is good for is read
from its ecological role and description by keyword (PURPOSE_PATTERNS below).
Phrases that say what the plant needs, not what it gives (NOT_A_PURPOSE), are
taken out first. If the team later adds a purposes column to PlantSpecies, only
purposes() changes.
"""

import re

# Regular expressions, matched against lower-case text. \b marks the edge of a
# word, so "eat" is not found in "heat" and "cooling" is not found in "cool".
PURPOSE_PATTERNS = {
    "SHADE_COOLING": (r"shade", r"\bcools\b", r"\bcooling\b", r"canopy"),
    "FOOD": (r"fruit", r"edible", r"nuts?\b", r"vegetable", r"herbal tea", r"tea herb", r"\bfood\b",
             r"\beat(?:s|en|ing)?\b"),
    "POLLINATOR": (r"\bbees?\b", r"pollinat", r"butterfl", r"hoverfl"),
    # holding or binding counts only when it is soil, a slope or a bank that is held (not water)
    "EROSION_CONTROL": (r"erosion",
                        r"\b(?:holds?|binds?|stabili[sz]\w*)\b(?:(?!water|moisture)[^.;])*?(?:soil|slope|bank)"),
    "ORNAMENTAL": (r"ornament", r"showy", r"fragrant", r"hedge", r"cheerful", r"colourful", r"orchid-like"),
    "MEDICINAL": (r"medicin",),
}

NOT_A_PURPOSE = (
    # shade the plant likes to grow in: "likes damp soil and light shade", "does well in partial shade"
    r"\b(?:likes?|prefers?|needs?|tolerates?|loves?|enjoys?|wants?|suited to|(?:grows?|does|thrives?)(?: well| best)?"
    r" (?:in|under))\b(?:(?!\b(?:gives?|casts?|provides?|offers?)\b)[^.;])*?\bshade\b",
    r"\bin (?:(?:the|light|partial|full|deep|dappled) )*shade\b",
    r"\bshade[- ](?:loving|tolerant)\b",
    # food for animals only, not something a grower can eat
    r"\bfood (?:plant )?for (?:the )?(?:birds?|wildlife|animals|bees|butterflies|pollinators)\b",
)


def _text(value):
    return (value or "").strip().lower()


def sun_level(text):
    """2 full sun, 1 partial shade, 0 shade, None if unclear."""
    t = _text(text)
    if "full" in t:
        return 2
    if "partial" in t:
        return 1
    if "shade" in t:
        return 0
    return None


def water_level(text):
    """0 low, 1 medium, 2 high, None if unclear."""
    t = _text(text)
    for word, level in (("low", 0), ("medium", 1), ("moderate", 1), ("high", 2)):
        if word in t:
            return level
    return None


def soil_codes(text):
    """The soils a species suits, as profile codes; the text may list several."""
    t = _text(text)
    return {code for word, code in (("sand", "SANDY"), ("loam", "LOAM"), ("clay", "CLAY"), ("rock", "ROCKY")) if word in t}


def purposes(species):
    """The purpose codes a species suits, read from its role and description."""
    # The full stop keeps a phrase from running from one field into the other.
    t = f"{_text(species.ecological_role)}. {_text(species.description)}"
    for phrase in NOT_A_PURPOSE:
        t = re.sub(phrase, " ", t)
    return {code for code, patterns in PURPOSE_PATTERNS.items() if any(re.search(p, t) for p in patterns)}
