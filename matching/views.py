"""US-08: the ranked shortlist for one grow profile, with US-11 filters and sorting."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accounts.ui import page_band
from growprofiles.models import GrowProfile
from growprofiles.views import customer_required, describe

from . import filters, services

SHORTLIST = 5  # the page opens on the top five; "Show all" lists the rest


@customer_required
def match_latest(request):
    """The "Match Results" header link: the newest profile's matches, or the list."""
    profile = GrowProfile.objects.filter(user=request.user).first()
    if profile is None:
        messages.info(request, "Create a grow profile first, then Basera can match plants to it.")
        return redirect("grow_profiles")
    return redirect("match_profile", pk=profile.pk)


@customer_required
def match_profile(request, pk):
    # Filtering by user makes someone else's profile a 404 (never a hint it exists).
    profile = get_object_or_404(GrowProfile.objects.select_related("region", "city__region"), pk=pk, user=request.user)
    matches = services.rank(profile)
    selection = filters.Selection(request.GET)
    found = selection.apply(matches)
    show_all = request.GET.get("all") == "1" or selection.changed
    has_fit = any(m.score >= services.LOW_FIT for m in matches)
    context = {
        "profile": profile,
        "summary": describe(profile),
        "total": len(matches),
        "found": len(found),
        "matches": found if show_all else found[:SHORTLIST],
        "selection": selection,
        "show_all": show_all,
        "has_fit": has_fit,
        # US-10: when nothing fits well, say which answer to relax and where else plants grow.
        "hints": [] if has_fit else services.relaxing_hints(matches),
        "other_regions": [] if has_fit else services.other_regions(profile),
        "viewer": "customer",
        **page_band(request, "Your matches", f"Native plants ranked for your {profile.name} profile.",
                    ("My grow profiles", reverse("grow_profiles")), (profile.name, None), ("Matches", None)),
    }
    if not request.headers.get("HX-Request"):
        return render(request, "matching/match_results.html", context)
    # US-11: the filter and sort controls swap only the shortlist.
    response = render(request, "matching/_shortlist.html", context)
    query = selection.query() or ("?all=1" if request.GET.get("all") == "1" else "")
    response["HX-Push-Url"] = request.path + query
    return response
