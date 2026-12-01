from django.urls import path

from . import seller_views, views

urlpatterns = [
    path("catalogue/", views.catalogue, name="catalogue"),
    path("species/<int:pk>/", views.species_detail, name="species_detail"),
    # Seller listing pages (US-16 My plants, US-13 add, US-14 edit and remove).
    path("seller/listings/", seller_views.my_listings, name="seller_listings"),
    path("seller/plants/add/", seller_views.add_listing, name="listing_add"),
    path("seller/plants/<int:pk>/edit/", seller_views.edit_listing, name="listing_edit"),
    path("seller/plants/<int:pk>/remove/", seller_views.remove_listing, name="listing_remove"),
]
