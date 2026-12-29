from django.urls import path

from . import views

urlpatterns = [
    path("", views.store_catalog, name="store_catalog"),
    path("cart/add/<int:product_id>/", views.store_cart_add, name="store_cart_add"),
    path("cart/update/<int:product_id>/", views.store_cart_update, name="store_cart_update"),
    path("cart/clear/", views.store_cart_clear, name="store_cart_clear"),
    path("checkout/", views.store_checkout, name="store_checkout"),
    path("orders/<int:order_id>/cancel/", views.store_order_cancel, name="store_order_cancel"),
]