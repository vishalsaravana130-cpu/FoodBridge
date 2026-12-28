from django.shortcuts import render
from organizations.models import OrganizationMembership, Notification


def home(request):
    unread_count = 0
    dashboard_url = "/accounts/pending/"

    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.is_staff:
            dashboard_url = "/accounts/admin-dashboard/"
        else:
            membership = OrganizationMembership.objects.filter(
                user=request.user
            ).select_related("organization").first()

            if membership and membership.organization.verification_status == "APPROVED":
                org = membership.organization
                unread_count = Notification.objects.filter(
                    organization=org,
                    is_read=False
                ).count()

                if org.organization_type == "NGO":
                    dashboard_url = "/accounts/ngo-dashboard/"
                elif org.organization_type == "RECIPIENT":
                    dashboard_url = "/accounts/recipient-dashboard/"

    return render(
        request,
        "core/home.html",
        {
            "unread_count": unread_count,
            "dashboard_url": dashboard_url,
        }
    )
def about(request):
    return render(request, "core/about.html")
def how_it_works(request):
    return render(request, "core/how_it_works.html")


