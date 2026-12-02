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
    path("seller/plants/<int:pk>/restore/", seller_views.restore_listing, name="listing_restore"),
    # US-15: stock - / + and the For sale switch on My plants.
    path("seller/plants/<int:pk>/stock/", seller_views.change_stock, name="listing_stock"),
    path("seller/plants/<int:pk>/for-sale/", seller_views.set_for_sale, name="listing_for_sale"),
]
