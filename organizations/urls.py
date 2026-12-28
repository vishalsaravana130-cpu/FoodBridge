
from django.urls import path
from . import views

urlpatterns = [
    path(
        "create-donation/",
        views.create_food_donation,
        name="create_food_donation"
    ),
    path(
        "available-food/",
        views.available_food,
        name="available_food"
    ),
    path(
        "request-food/<int:donation_id>/",
        views.request_food,
        name="request_food"
    ),
    path(
        "update-request/<int:request_id>/",
        views.update_food_request,
        name="update_food_request"
    ),
    path(
        "confirm-delivery/<int:request_id>/",
        views.confirm_delivery,
        name="confirm_delivery"
    ),
    path(
        "my-donations/",
        views.my_donations,
        name="my_donations"
    ),
    path(
        "donation-history/",
        views.donation_history,
        name="donation_history"
    ),
    path('donate/', views.donate_food_public, name='donate_food_public'),
    path(
    "accept-donor-offer/<int:offer_id>/",
    views.accept_donor_offer,
    name="accept_donor_offer",
    ),
    path(
    "confirm-donor-pickup/<int:offer_id>/",
    views.confirm_donor_pickup,
    name="confirm_donor_pickup",
    ),



]
