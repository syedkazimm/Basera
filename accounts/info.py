"""The text pages anyone can read, logged in or not: About, Help, Privacy, Terms."""

from django.shortcuts import render

from .ui import page_band

PAGES = {
    "about": ("About", "Native plants, chosen for your patch."),
    "help": ("Help", "Answers to common questions."),
    "privacy": ("Privacy Policy", "What Basera stores about you, and why."),
    "terms": ("Terms of Service", "The rules for using Basera."),
}


def info_page(request, page):
    title, subtitle = PAGES[page]
    return render(request, f"accounts/{page}.html", page_band(request, title, subtitle, (title, None)))
