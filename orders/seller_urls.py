from django.urls import path

from . import seller_views

urlpatterns = [
    path("seller/earnings/", seller_views.earnings, name="seller_earnings"),
    path("seller/guide/", seller_views.packing_guide, name="seller_guide"),
    path("seller/orders/", seller_views.seller_orders, name="seller_orders"),
    path("seller/orders/<int:pk>/advance/", seller_views.advance_order, name="advance_order"),
]
