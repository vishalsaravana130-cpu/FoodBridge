
from django.urls import path
from . import views

urlpatterns = [
    path("register/", views.register_organization, name="register_organization"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("pending/", views.pending_approval, name="pending_approval"),
    path("ngo-dashboard/", views.ngo_dashboard, name="ngo_dashboard"),
    path("recipient-dashboard/", views.recipient_dashboard, name="recipient_dashboard"),
    path("my-requests/", views.my_requests, name="my_requests"),
    path(
        "notifications/<int:notification_id>/read/",
        views.mark_notification_read,
        name="mark_notification_read",
    ),
    path(
        "delivery-tracking/",
        views.recipient_delivery_tracking,
        name="recipient_delivery_tracking",
    ),
    path(
        "donation-history/",
        views.recipient_donation_history,
        name="recipient_donation_history",
    ),    path(
        "donation-history/",
        views.recipient_donation_history,
        name="recipient_donation_history",
    ),
    path("admin-dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("admin-dashboard/<int:org_id>/<str:action>/", views.update_org_status, name="update_org_status"),
    path(
    "notifications/read-all/",
    views.mark_all_notifications_read,
    name="mark_all_notifications_read",
),

]


